"""Trazas de plan: los estados por los que pasa un plan, con degradación reproducible.

Se ejecuta el plan sobre el problema (con :mod:`pddldomains.simulator`, comprobando la
precondición de cada acción) y se escribe una traza en JSON: el estado inicial, cada acción
con sus argumentos y el estado que deja, con el paso y el instante de cada uno.

Cada estado da el valor de los átomos del universo (cierto, falso o desconocido) y de los
fluentes numéricos, incluidos los constantes. El universo (:func:`atom_universe`) son, por
defecto, todas las instancias de los predicados que cambian las acciones y los átomos
estáticos ciertos al principio; un átomo de fuera del universo es falso en todos los estados.
Con ``world = "closed"`` no se listan los falsos: un átomo que no está entre los ciertos ni
entre los desconocidos es falso. Con ``"open"`` se listan los tres.

Degradación (:class:`Degradation`), aplicada a las observaciones y anotada en la traza:

* ``missing``: porcentaje de átomos y de valores numéricos de cada estado que pasan a ser
  desconocidos;
* ``missing_states``: porcentaje de estados que faltan enteros;
* ``noise``: porcentaje de los átomos observados de cada estado cuyo valor se invierte, y de
  los valores numéricos observados que se alteran (hasta ``numeric_noise`` por ciento, al
  alza o a la baja).

Los porcentajes se aplican exactamente en cada estado (redondeando) y son reproducibles: cada
elección usa su propia semilla, derivada de ``seed``, de la ejecución (el problema y el plan),
del tipo de degradación y del estado. Por eso las degradaciones están anidadas: con la misma
semilla, los huecos de un 30 % incluyen los de un 20 %, y lo mismo con el ruido y los estados
que faltan. Y por eso, con la misma semilla, cada problema y cada plan tienen su propia
degradación: no se repite en las trazas de un conjunto.

Con ``noise_model`` distinto de ``"independent"``, el ruido es correlado en el tiempo: los
errores llegan en episodios que duran varios estados seguidos (``bursts``: la observación
invertida o alterada; ``stuck``: congelada en el valor del primer estado del episodio). Ver
:class:`_Episodes`. Entonces el ruido ya no es exacto en cada estado, sino en promedio.

Las acciones no se degradan.

Los planes jerárquicos (HTN), en el formato de las IPC de 2020 y 2023 (entre ``==>`` y
``<==``: las acciones con su identificador, ``root`` con las tareas de la red inicial y cada
tarea abstracta con su método y sus subtareas), se ejecutan igual, con sus acciones en orden.
La traza lleva además la descomposición (``hierarchy``), sin degradar.
"""

import hashlib
import json
import math
import random
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from typing import Any, TextIO

from pddldomains import __version__
from pddldomains.catalog import Catalog, CatalogError, is_domain_file
from pddldomains.i18n import _
from pddldomains.pddl import (
    Domain,
    PDDLStructureError,
    Problem,
    read_domain,
    read_problem,
    read_text,
    typed_list,
)
from pddldomains.sexpr import PDDLSyntaxError, to_text
from pddldomains.simulator import Atom, SimulationError, Simulator, State, Term, atom_text

#: Nombre y versión del formato de las trazas.
FORMAT = "pddldomains-trace"
FORMAT_VERSION = 1
#: Átomos como mucho en el universo de una traza (por defecto).
MAX_ATOMS = 250_000
#: Los universos de átomos posibles (ver :func:`atom_universe`).
UNIVERSES = ("dynamic", "typed")
#: Los modelos de ruido: independiente en cada estado, o en episodios que duran (ver
#: :class:`_Episodes`).
NOISE_MODELS = ("independent", "bursts", "stuck")

_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_PLAN_LINE = re.compile(
    rf"^(?:(?P<time>{_NUMBER})\s*:\s*)?\((?P<action>[^()]*)\)\s*(?:\[(?P<duration>{_NUMBER})\])?$"
)


class TraceError(Exception):
    """Un plan ilegible o que no se puede ejecutar, o parámetros no válidos."""


@dataclass(frozen=True)
class PlanStep:
    """Una acción del plan.

    Attributes:
        name: nombre de la acción.
        arguments: sus argumentos.
        time: instante, si el plan lo da (``0.000: (acción ...)``).
        duration: duración, si el plan la da (``[1.000]``).
        id: su identificador en un plan jerárquico.
    """

    name: str
    arguments: tuple[str, ...]
    time: float | None = None
    duration: float | None = None
    id: int | None = None

    @property
    def text(self) -> str:
        """La acción en PDDL: ``(unstack a b)``."""
        return atom_text((self.name, *self.arguments))


@dataclass(frozen=True)
class Decomposition:
    """Una tarea abstracta de un plan jerárquico y cómo se descompuso.

    Attributes:
        id: su identificador en el plan.
        name: la tarea.
        arguments: sus argumentos.
        method: el método con el que se descompuso.
        subtasks: los identificadores de sus subtareas (acciones u otras tareas abstractas).
    """

    id: int
    name: str
    arguments: tuple[str, ...]
    method: str
    subtasks: tuple[int, ...]


@dataclass(frozen=True)
class Hierarchy:
    """La descomposición de un plan jerárquico: las tareas de la red inicial (``root``) y cada
    tarea abstracta con su método."""

    root: tuple[int, ...]
    tasks: tuple[Decomposition, ...]


def is_hierarchical_plan(text: str) -> bool:
    """Si un plan está en el formato jerárquico de las IPC (``==>`` … ``<==``)."""
    return any(line.split(";", 1)[0].strip() == "==>" for line in text.splitlines())


def _parse_hierarchical(text: str) -> tuple[list[PlanStep], Hierarchy]:
    from pddldomains.htn import PlanFormatError, read_plan

    try:
        plan = read_plan(text)
    except PlanFormatError as error:
        line, _colon, content = str(error).partition(": ")
        raise TraceError(
            _("línea {line} del plan no válida: '{content}'", line=line, content=content)
        ) from None
    steps = [PlanStep(task[0], tuple(task[1:]), id=i) for i, task in plan.actions]
    tasks = tuple(
        Decomposition(d.id, d.task[0], tuple(d.task[1:]), d.method, d.subtasks)
        for d in plan.decompositions
    )
    return steps, Hierarchy(tuple(plan.root), tasks)


def parse_hierarchy(text: str) -> Hierarchy | None:
    """La descomposición de un plan jerárquico; ``None`` si el plan no lo es."""
    return _parse_hierarchical(text)[1] if is_hierarchical_plan(text) else None


def parse_plan(text: str) -> list[PlanStep]:
    """Lee un plan: una acción por línea, ``(acción args)`` o ``t: (acción args) [d]``.

    Los comentarios (``;``) y las líneas vacías se ignoran. Un plan jerárquico (``==>`` …
    ``<==``) da sus acciones, en orden; su descomposición la da :func:`parse_hierarchy`.
    """
    if is_hierarchical_plan(text):
        return _parse_hierarchical(text)[0]
    steps = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        match = _PLAN_LINE.match(line)
        if match is None:
            raise TraceError(
                _("línea {line} del plan no válida: '{content}'", line=number, content=raw.strip())
            )
        words = match["action"].lower().split()
        if not words:
            raise TraceError(_("línea {line} del plan sin acción", line=number))
        steps.append(
            PlanStep(
                words[0],
                tuple(words[1:]),
                float(match["time"]) if match["time"] else None,
                float(match["duration"]) if match["duration"] else None,
            )
        )
    return steps


@dataclass
class Execution:
    """La ejecución de un plan: los estados (el inicial y uno por acción) y las acciones."""

    simulator: Simulator
    domain: Domain
    problem: Problem
    steps: list[PlanStep]
    states: list[State]
    goal_reached: bool


def execute(domain: Domain, problem: Problem, steps: Sequence[PlanStep]) -> Execution:
    """Ejecuta el plan desde el estado inicial, comprobando la precondición de cada acción.

    Si el plan da instantes, las acciones se ordenan por instante (es un plan secuencial).
    """
    timed = [step.time for step in steps if step.time is not None]
    if timed and len(timed) != len(steps):
        raise TraceError(_("el plan mezcla acciones con instante y sin él"))
    if timed:
        steps = sorted(steps, key=lambda step: step.time or 0.0)
    try:
        simulator = Simulator(domain, problem)
        state = simulator.initial_state()
        states = [state]
        for index, step in enumerate(steps, 1):
            operator, binding = simulator.action(step.name, list(step.arguments))
            if not simulator.applicable(operator, binding, state):
                failing = simulator.unsatisfied(operator, binding, state)
                raise TraceError(
                    _(
                        "la acción {index} del plan, {action}, no es aplicable: "
                        "no se cumple {condition}",
                        index=index,
                        action=step.text,
                        condition=to_text(failing) if failing is not None else "?",
                    )
                )
            state = simulator.successor(operator, binding, state)
            states.append(state)
        goal_reached = problem.goal is None or simulator.holds(problem.goal, {}, state)
    except SimulationError as error:
        raise TraceError(str(error)) from error
    return Execution(simulator, domain, problem, list(steps), states, goal_reached)


@dataclass(frozen=True)
class Degradation:
    """Cómo se degradan las observaciones (porcentajes de 0 a 100).

    Attributes:
        missing: átomos y valores numéricos de cada estado que pasan a ser desconocidos.
        missing_states: estados que faltan enteros.
        noise: átomos observados que se invierten y valores numéricos observados que se
            alteran.
        numeric_noise: cuánto se altera como mucho un valor numérico, en porcentaje de su
            valor.
        seed: semilla.
        noise_model: ``"independent"`` (cada estado tiene su propio ruido, exacto),
            ``"bursts"`` (los errores duran: episodios en que la observación está invertida o
            alterada) o ``"stuck"`` (episodios en que la observación se queda en el valor del
            primer estado del episodio). Con los dos últimos, ``noise`` es la probabilidad de
            que una observación esté en un episodio.
        noise_length: la longitud, en estados, de los bloques de los episodios (1 con
            ``"independent"``).
    """

    missing: float = 0.0
    missing_states: float = 0.0
    noise: float = 0.0
    numeric_noise: float = 10.0
    seed: int = 0
    noise_model: str = "independent"
    noise_length: int = 1

    def check(self) -> None:
        """Comprueba que los porcentajes están entre 0 y 100 y el modelo de ruido."""
        for name in ("missing", "missing_states", "noise"):
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise TraceError(
                    _("{name} tiene que estar entre 0 y 100 (es {value})", name=name, value=value)
                )
        if self.numeric_noise < 0:
            raise TraceError(_("numeric_noise no puede ser negativo"))
        if self.noise_model not in NOISE_MODELS:
            raise TraceError(
                _(
                    "noise_model tiene que ser uno de {models} (es '{model}')",
                    models=", ".join(NOISE_MODELS),
                    model=self.noise_model,
                )
            )
        length = self.noise_length
        if isinstance(length, bool) or not isinstance(length, int) or length < 1:
            raise TraceError(
                _(
                    "noise_length tiene que ser un entero mayor o igual que 1 (es {value})",
                    value=length,
                )
            )
        if self.noise_model == "independent" and length != 1:
            raise TraceError(
                _(
                    "con el modelo de ruido 'independent', noise_length tiene que ser 1 (es "
                    "{value}): use 'bursts' o 'stuck' para errores que duran",
                    value=length,
                )
            )

    @property
    def correlated(self) -> bool:
        """Si el ruido va en episodios que duran (``bursts`` o ``stuck``)."""
        return self.noise_model != "independent"


@dataclass
class Provenance:
    """De dónde sale una traza: el planificador que dio el plan (lo que se sepa)."""

    planner: str | None = None
    config: str | None = None
    seed: int | None = None


@dataclass
class _Counters:
    hidden_atoms: int = 0
    hidden_values: int = 0
    flipped_atoms: int = 0
    perturbed_values: int = 0
    noisy_atoms: int = 0
    noisy_values: int = 0
    missing_states: list[int] = field(default_factory=list)


def atom_universe(
    simulator: Simulator,
    states: Iterable[State] = (),
    kind: str = "dynamic",
    max_atoms: int = MAX_ATOMS,
) -> list[Atom]:
    """Los átomos de los que la traza da el valor en cada estado, ordenados.

    Con ``kind="typed"``, todos los que encajan con los tipos de los predicados. Con
    ``"dynamic"``, los de los predicados que cambian las acciones (y los derivados) y, de
    los estáticos, solo los ciertos en el estado inicial: los demás son falsos en todos los
    estados. Se añaden siempre los ciertos en ``states`` (un estado inicial que no respeta
    los tipos, por ejemplo), para no perderlos.
    """
    if kind not in UNIVERSES:
        raise TraceError(
            _(
                "universo desconocido '{kind}' (se esperaba {expected})",
                kind=kind,
                expected=", ".join(UNIVERSES),
            )
        )
    signatures = {p.name: [t.type for t in p.parameters] for p in simulator.domain.predicates}
    for head, _body in simulator.domain.derived:  # derivados que no se declaran en :predicates
        if head and isinstance(head[0], str) and head[0] not in signatures:
            signatures[head[0]] = [t.type for t in typed_list(list(head[1:]), [], 0)]
    if kind == "dynamic":
        changing = simulator.fluent_predicates | simulator.derived_predicates
        signatures = {name: types for name, types in signatures.items() if name in changing}
    size = sum(
        math.prod(len(simulator.objects_of(type_)) for type_ in types)
        for types in signatures.values()
    )
    if size > max_atoms:
        raise TraceError(
            _(
                "el problema tiene {size} átomos posibles, más que el máximo ({maximum})",
                size=size,
                maximum=max_atoms,
            )
        )
    atoms: set[Atom] = set()
    for name, types in signatures.items():
        for arguments in product(*(simulator.objects_of(type_) for type_ in types)):
            atoms.add((name, *arguments))
    for state in states:
        atoms |= state.facts
    return sorted(atoms)


def _identity(execution: Execution) -> str:
    """La huella de una ejecución: el dominio, el problema (sus objetos y su estado inicial) y el
    plan. Entra en la semilla de cada elección para que dos trazas con la misma semilla no
    tengan la misma degradación (con el mismo universo, serían los mismos átomos en cada paso).
    No depende de las rutas de los ficheros."""
    initial = execution.states[0]
    lines = [execution.domain.name, execution.problem.name]
    lines += sorted(f"{name} {kind!r}" for name, kind in execution.simulator.object_types.items())
    lines += sorted(atom_text(atom) for atom in initial.facts)
    lines += sorted(f"{atom_text(term)} {value!r}" for term, value in initial.values.items())
    lines += [f"{step.name} {step.arguments!r} {step.time!r}" for step in execution.steps]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _rng(seed: int, trace: str, purpose: str, state: int) -> random.Random:
    # Una semilla de texto se convierte en entero con SHA-512: la misma en cualquier ejecución.
    return random.Random(f"{seed}:{trace}:{purpose}:{state}")


def _keys(count: int, seed: int, trace: str, purpose: str, state: int) -> list[float]:
    """Una clave aleatoria por elemento; los de clave más baja son los elegidos.

    Se usa ``random()``, cuya secuencia Python garantiza entre versiones (``randbytes`` y
    ``getrandbits``, más rápidos, no).
    """
    uniform = _rng(seed, trace, purpose, state).random
    return [uniform() for _index in range(count)]


def _choose(
    pool: Sequence[int],
    size: int,
    percent: float,
    seed: int,
    trace: str,
    purpose: str,
    state: int,
) -> set[int]:
    """Los ``percent`` por ciento de ``pool`` (redondeando) de clave más baja.

    ``pool`` son índices de 0 a ``size``. Las claves dependen solo de la semilla, de la
    ejecución (``trace``, su :func:`_identity`), de ``purpose`` y del estado, no de ``pool`` ni
    de ``percent``: por eso las elecciones con más porcentaje incluyen las de menos.
    """
    count = math.floor(len(pool) * percent / 100 + 0.5)
    if count == 0:
        return set()
    keys = _keys(size, seed, trace, purpose, state)
    return set(sorted(pool, key=keys.__getitem__)[:count])


class _Episodes:
    """Los episodios de ruido correlado de los elementos de una lista (los átomos del universo o
    los fluentes numéricos), por separado e independientes entre sí.

    Cada elemento tiene una fase ``φ``, uniforme entre 0 y ``L - 1`` (``L`` es
    ``noise_length``), y el estado ``s`` (su posición en la ejecución, cuenten o no los
    estados que faltan) cae en su bloque ``(s + φ) // L``. El elemento está en un episodio en
    ``s`` si la clave de su bloque es menor que ``noise / 100``; un episodio es una racha de
    estados seguidos en uno. Así:

    * la probabilidad de estar en un episodio es exactamente ``noise / 100`` en cada estado,
      pero el número de elementos en un episodio varía de un estado a otro;
    * los episodios con menos ruido están dentro de los de más (las claves no dependen del
      porcentaje, y se comparan con un umbral);
    * los episodios duran un número entero de bloques (salvo al principio y al final de la
      traza), en media ``L / (1 - noise/100)`` estados, y no empiezan a la vez en todos los
      elementos (cada uno tiene su fase).

    Las claves salen de :func:`_keys`, como las de las demás elecciones: ``purpose`` distingue
    los átomos (``""``) de los valores (``"-values"``).
    """

    def __init__(self, size: int, degradation: Degradation, trace: str, purpose: str) -> None:
        self.size = size
        self.length = degradation.noise_length
        self.threshold = degradation.noise / 100
        self.seed, self.trace, self.purpose = degradation.seed, trace, purpose
        if self.length > 1:
            phases = _keys(size, self.seed, trace, f"noise-phase{purpose}", 0)
            self.phases = [int(key * self.length) for key in phases]
        else:
            self.phases = [0] * size
        self._low: dict[int, set[int]] = {}  # bloque → elementos con la clave baja
        #: Los elementos que están en un episodio, con el estado en que empezó.
        self.start: dict[int, int] = {}

    def _low_in(self, block: int) -> set[int]:
        if block not in self._low:
            keys = _keys(self.size, self.seed, self.trace, f"noise-episodes{self.purpose}", block)
            self._low[block] = {i for i, key in enumerate(keys) if key < self.threshold}
        return self._low[block]

    def block(self, index: int, state: int) -> int:
        """El bloque del elemento ``index`` que contiene el estado ``state``."""
        return (state + self.phases[index]) // self.length

    def advance(self, state: int) -> list[int]:
        """Pasa al estado ``state`` (hay que pasar por todos, en orden) y devuelve los elementos
        que están en un episodio, de menor a mayor; los que empiezan uno, en ``self.start``."""
        length = self.length
        base, offset = divmod(state, length)
        # Un elemento con fase φ está en el bloque base si φ + offset < L; si no, en el siguiente.
        current = {i for i in self._low_in(base) if self.phases[i] < length - offset}
        if offset:
            current |= {i for i in self._low_in(base + 1) if self.phases[i] >= length - offset}
        for block in [b for b in self._low if b < base]:
            del self._low[block]
        self.start = {i: self.start.get(i, state) for i in current}
        return sorted(current)


def _number(value: float) -> int | float:
    """Un valor para el JSON: entero si lo es y sin restos de coma flotante."""
    value = round(value, 10)
    return int(value) if value.is_integer() else value


def build_trace(
    execution: Execution,
    degradation: Degradation,
    *,
    world: str = "closed",
    universe: str = "dynamic",
    provenance: Provenance | None = None,
    files: Mapping[str, Path] | None = None,
    max_atoms: int = MAX_ATOMS,
    val: str | None = None,
    catalog: Catalog | None = None,
    hierarchy: Hierarchy | None = None,
) -> dict[str, Any]:
    """La traza de una ejecución, degradada, como diccionario listo para JSON.

    Args:
        execution: la ejecución del plan.
        degradation: cómo se degradan las observaciones.
        world: ``"closed"`` (no se listan los átomos falsos) u ``"open"``.
        universe: los átomos de los que se da el valor (ver :func:`atom_universe`).
        provenance: el planificador que dio el plan.
        files: los ficheros ``"domain"``, ``"problem"`` y ``"plan"``, para la procedencia.
        max_atoms: átomos como mucho en el universo.
        val: el veredicto de VAL sobre el plan, si se ha validado.
        catalog: el catálogo en el que buscar la colección (por defecto, el de siempre).
        hierarchy: la descomposición, si el plan es jerárquico.
    """
    degradation.check()
    if world not in ("closed", "open"):
        raise TraceError(_("world tiene que ser 'closed' u 'open' (es '{world}')", world=world))
    simulator = execution.simulator
    observer = _Observer(
        atom_universe(simulator, execution.states, universe, max_atoms),
        sorted({term for state in execution.states for term in state.values}),
        degradation,
        world,
        _identity(execution),
    )
    seed = degradation.seed
    count = len(execution.states)
    missing_states = _choose(
        range(count), count, degradation.missing_states, seed, observer.trace, "missing-states", 0
    )
    counters = observer.counters
    counters.missing_states = sorted(missing_states)
    times = _times(execution.steps)
    states = []
    for index, state in enumerate(execution.states):
        observer.advance(state, index)  # el ruido correlado corre también en los que faltan
        entry: dict[str, Any] = {"step": index, "time": _number(times[index])}
        if index in missing_states:
            entry["missing"] = True
        else:
            entry.update(observer.observe(state, index))
        states.append(entry)
    actions = [
        {
            "step": index,
            "time": _number(step.time if step.time is not None else float(index)),
            "name": step.name,
            "arguments": list(step.arguments),
            **({"id": step.id} if step.id is not None else {}),
        }
        for index, step in enumerate(execution.steps, 1)
    ]
    provenance = provenance or Provenance()
    collection, info = _file_info(files or {}, catalog)
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "generator": f"pddldomains {__version__}",
        "collection": collection,
        "domain": {"name": execution.domain.name, **info["domain"]},
        "problem": {"name": execution.problem.name, **info["problem"]},
        "plan": {
            **info["plan"],
            "length": len(execution.steps),
            "planner": provenance.planner,
            "config": provenance.config,
            "seed": provenance.seed,
        },
        "execution": {"goal_reached": execution.goal_reached, "val": val},
        "degradation": _degradation_json(degradation, counters),
        "world": world,
        "universe": {"kind": universe, "size": len(observer.atoms)},
        "objects": {
            name: (type_ if isinstance(type_, str) else ["either", *type_])
            for name, type_ in sorted(simulator.object_types.items())
        },
        "states": states,
        "actions": actions,
        **({"hierarchy": _hierarchy_json(hierarchy)} if hierarchy is not None else {}),
    }


def _degradation_json(degradation: Degradation, counters: _Counters) -> dict[str, Any]:
    """La anotación de la degradación. Los campos del ruido correlado solo están con él: con el
    ruido independiente, la traza es la de siempre."""
    correlated = degradation.correlated
    return {
        "seed": degradation.seed,
        "missing_percent": degradation.missing,
        "missing_states_percent": degradation.missing_states,
        "noise_percent": degradation.noise,
        "numeric_noise_percent": degradation.numeric_noise,
        **(
            {"noise_model": degradation.noise_model, "noise_length": degradation.noise_length}
            if correlated
            else {}
        ),
        "hidden_atoms": counters.hidden_atoms,
        "hidden_values": counters.hidden_values,
        "flipped_atoms": counters.flipped_atoms,
        "perturbed_values": counters.perturbed_values,
        **(
            {"noisy_atoms": counters.noisy_atoms, "noisy_values": counters.noisy_values}
            if correlated
            else {}
        ),
        "missing_states": counters.missing_states,
    }


def _hierarchy_json(hierarchy: Hierarchy) -> dict[str, Any]:
    return {
        "root": list(hierarchy.root),
        "tasks": [
            {
                "id": task.id,
                "name": task.name,
                "arguments": list(task.arguments),
                "method": task.method,
                "subtasks": list(task.subtasks),
            }
            for task in hierarchy.tasks
        ],
    }


def _times(steps: Sequence[PlanStep]) -> list[float]:
    """El instante de cada estado: 0 el inicial; el de su acción (más la duración) los demás."""
    times = [0.0]
    for index, step in enumerate(steps, 1):
        if step.time is None:
            times.append(float(index))
        else:
            times.append(step.time + (step.duration or 0.0))
    return times


class _Observer:
    """Lo que se observa de cada estado, con sus huecos y su ruido.

    Las elecciones se hacen sobre posiciones fijas del universo de átomos y de la lista de
    fluentes numéricos de toda la traza, para que estén anidadas (ver :func:`_choose`).
    """

    def __init__(
        self,
        atoms: list[Atom],
        terms: list[Term],
        degradation: Degradation,
        world: str,
        trace: str,
    ) -> None:
        self.atoms = atoms
        self.texts = [atom_text(atom) for atom in atoms]  # compartidos por todos los estados
        self.terms = terms
        self.term_texts = [atom_text(term) for term in terms]
        self.degradation = degradation
        self.world = world
        self.trace = trace  # la huella de la ejecución, para las semillas (ver _identity)
        self.counters = _Counters()
        # Ruido correlado (bursts, stuck): los episodios, que corren por todos los estados.
        self.atom_episodes = _Episodes(len(atoms), degradation, trace, "")
        self.value_episodes = _Episodes(len(terms), degradation, trace, "-values")
        self.in_atoms: list[int] = []  # los átomos en un episodio en el estado actual
        self.in_values: list[int] = []
        self.frozen_atoms: dict[int, bool] = {}  # stuck: el valor al empezar el episodio
        self.frozen_values: dict[int, int | float | None] = {}
        self.factors: dict[int, float] = {}  # bursts: el factor de cada episodio de un valor
        self._factor_keys: dict[int, list[float]] = {}

    def advance(self, state: State, index: int) -> None:
        """Pasa al estado ``index`` en el proceso de episodios del ruido correlado. Hay que
        llamarlo en todos los estados, en orden, también en los que faltan: un estado que no se
        ve no corta un episodio. Con ruido independiente no hace nada."""
        degradation = self.degradation
        if not degradation.correlated:
            return
        atoms, values = self.atom_episodes, self.value_episodes
        self.in_atoms = atoms.advance(index)
        self.in_values = values.advance(index)
        if degradation.noise_model == "stuck":
            self.frozen_atoms = {
                i: self.frozen_atoms[i] if atoms.start[i] < index else self.atoms[i] in state.facts
                for i in self.in_atoms
            }
            self.frozen_values = {
                i: self.frozen_values[i]
                if values.start[i] < index
                else state.values.get(self.terms[i])
                for i in self.in_values
            }
        else:  # bursts: un factor por episodio, el de su primer bloque
            factors = {}
            for i in self.in_values:
                if values.start[i] < index:
                    factors[i] = self.factors[i]
                else:
                    factors[i] = self._episode_factors(values.block(i, index))[i]
            self.factors = factors
            for block in [b for b in self._factor_keys if b < index // degradation.noise_length]:
                del self._factor_keys[block]

    def _episode_factors(self, block: int) -> list[float]:
        if block not in self._factor_keys:
            degradation = self.degradation
            self._factor_keys[block] = _keys(
                len(self.terms), degradation.seed, self.trace, "noise-factors-episodes", block
            )
        return self._factor_keys[block]

    def observe(self, state: State, index: int) -> dict[str, Any]:
        """La observación del estado ``index``."""
        degradation, seed, trace = self.degradation, self.degradation.seed, self.trace
        size = len(self.atoms)
        hidden = _choose(range(size), size, degradation.missing, seed, trace, "missing", index)
        observed = [i for i in range(size) if i not in hidden] if hidden else range(size)
        facts = state.facts
        if degradation.correlated:
            noisy = [i for i in self.in_atoms if i not in hidden]
            self.counters.noisy_atoms += len(noisy)
            if degradation.noise_model == "stuck":  # mal solo si ha cambiado en el episodio
                flipped = {i for i in noisy if (self.atoms[i] in facts) != self.frozen_atoms[i]}
            else:
                flipped = set(noisy)
        else:
            flipped = _choose(observed, size, degradation.noise, seed, trace, "noise", index)
        self.counters.hidden_atoms += len(hidden)
        self.counters.flipped_atoms += len(flipped)
        true, false, unknown = [], [], []
        for i, atom in enumerate(self.atoms):
            if i in hidden:
                unknown.append(self.texts[i])
            elif (atom in facts) != (i in flipped):
                true.append(self.texts[i])
            else:
                false.append(self.texts[i])
        size = len(self.terms)
        defined = [i for i, term in enumerate(self.terms) if term in state.values]
        hidden = _choose(defined, size, degradation.missing, seed, trace, "missing-values", index)
        observed = [i for i in defined if i not in hidden]
        if degradation.correlated:
            values = self._correlated_values(state, observed)
            self.counters.hidden_values += len(hidden)
        else:
            perturbed = _choose(
                observed, size, degradation.noise, seed, trace, "noise-values", index
            )
            factors = _keys(size, seed, trace, "noise-factors", index) if perturbed else []
            self.counters.hidden_values += len(hidden)
            self.counters.perturbed_values += len(perturbed)
            values = {}
            for i in observed:
                value = state.values[self.terms[i]]
                if i in perturbed:  # hasta numeric_noise % (de 1 si es 0), arriba o abajo
                    scale = abs(value) or 1.0
                    value += (2 * factors[i] - 1) * degradation.numeric_noise / 100 * scale
                values[self.term_texts[i]] = _number(value)
        observation: dict[str, Any] = {"true": true}
        if self.world == "open":
            observation["false"] = false
        observation["unknown"] = unknown
        observation["values"] = values
        observation["unknown_values"] = [self.term_texts[i] for i in sorted(hidden)]
        return observation

    def _correlated_values(self, state: State, observed: list[int]) -> dict[str, int | float]:
        """Los valores observados con ruido correlado: en un episodio, alterados con el factor
        del episodio (``bursts``) o congelados en el valor del primer estado del episodio
        (``stuck``; si entonces no tenía valor, el de ahora)."""
        degradation = self.degradation
        episode = set(self.in_values)
        values: dict[str, int | float] = {}
        for i in observed:
            value = state.values[self.terms[i]]
            if i in episode:
                self.counters.noisy_values += 1
                if degradation.noise_model == "stuck":
                    frozen = self.frozen_values[i]
                    if frozen is not None and frozen != value:
                        value = frozen
                        self.counters.perturbed_values += 1
                else:  # la alteración de siempre, con la escala del valor de este estado
                    scale = abs(value) or 1.0
                    value += (2 * self.factors[i] - 1) * degradation.numeric_noise / 100 * scale
                    self.counters.perturbed_values += 1
            values[self.term_texts[i]] = _number(value)
        return values


def write_trace(trace: Mapping[str, Any], stream: TextIO, *, compact: bool = False) -> None:
    """Escribe la traza en JSON: cada estado y cada acción en una línea, o todo en una con
    ``compact``.

    Se escribe por partes, sin construir el texto entero (una traza grande ocupa cientos de
    MB).
    """
    newline, pad = ("", "") if compact else ("\n", "  ")
    stream.write("{" + newline)
    for position, (key, value) in enumerate(trace.items()):
        if position:
            stream.write("," + newline)
        stream.write(f"{pad}{_dumps(key)}: ")
        if key in ("states", "actions") and value:
            stream.write("[" + newline)
            for index, element in enumerate(value):
                comma = "," if index < len(value) - 1 else ""
                stream.write(f"{pad}{pad}{_dumps(element)}{comma}{newline}")
            stream.write(pad + "]")
        else:
            text = _dumps(value, indent=None if compact else 2)
            stream.write(text.replace("\n", "\n" + pad))
    stream.write(newline + "}\n")


def _dumps(value: Any, indent: int | None = None) -> str:
    return json.dumps(value, ensure_ascii=False, indent=indent)


def _file_info(
    files: Mapping[str, Path], catalog: Catalog | None
) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """La colección del dominio y, de cada fichero, su ruta y su huella.

    Las rutas de los ficheros del catálogo son relativas a él; el problema de una colección
    lleva además su identificador (``p01``).
    """
    if catalog is None:
        try:
            catalog = Catalog()
        except CatalogError:
            catalog = None
    collection = None
    info: dict[str, dict[str, Any]] = {"domain": {}, "problem": {}, "plan": {}}
    for kind, path in files.items():
        entry: dict[str, Any] = {"file": str(path)}
        resolved = path.resolve()
        if catalog is not None and resolved.is_relative_to(catalog.root):
            entry["file"] = resolved.relative_to(catalog.root).as_posix()
            directory = resolved.parent.relative_to(catalog.root).as_posix()
            if directory in catalog.collections:
                if kind == "domain":
                    collection = directory
                elif kind == "problem" and not is_domain_file(resolved):
                    entry["id"] = resolved.stem
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        info[kind] = entry
    if collection is None:
        info["problem"].pop("id", None)
    return collection, info


def generate_trace(
    domain_path: Path,
    problem_path: Path,
    plan_path: Path,
    *,
    degradation: Degradation | None = None,
    world: str = "closed",
    universe: str = "dynamic",
    provenance: Provenance | None = None,
    max_atoms: int = MAX_ATOMS,
    validate_with_val: bool = False,
    catalog: Catalog | None = None,
) -> dict[str, Any]:
    """Lee el dominio, el problema y el plan, ejecuta el plan y devuelve su traza."""
    try:
        domain = read_domain(read_text(domain_path))
        problem = read_problem(read_text(problem_path))
        text = plan_path.read_text(encoding="utf-8", errors="replace")
    except (PDDLSyntaxError, PDDLStructureError, OSError) as error:
        raise TraceError(str(error)) from error
    steps = parse_plan(text)
    hierarchy = parse_hierarchy(text)
    execution = execute(domain, problem, steps)
    val = None
    if validate_with_val:
        from pddldomains.val import validate

        val = validate(domain_path, problem_path, plan_path).verdict
    return build_trace(
        execution,
        degradation or Degradation(),
        world=world,
        universe=universe,
        provenance=provenance,
        files={"domain": domain_path, "problem": problem_path, "plan": plan_path},
        max_atoms=max_atoms,
        val=val,
        catalog=catalog,
        hierarchy=hierarchy,
    )
