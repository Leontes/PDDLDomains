"""Generador genérico para colecciones jerárquicas (HDDL), por descomposición aleatoria.

La explicación está en :class:`HTNWalkGenerator` (es lo que muestra ``--params``). La
descomposición la hace :class:`pddldomains.htn.Decomposer`.
"""

import random
import re
from collections.abc import Callable
from itertools import count
from typing import Any

from pddldomains.analysis import Analyzer
from pddldomains.catalog import Catalog, Collection
from pddldomains.generators.base import GeneratedProblem, Generator, GeneratorError, Param
from pddldomains.htn import Decomposer, HTNPlan, Task
from pddldomains.i18n import _
from pddldomains.pddl import Domain, Problem, read_domain, read_problem, read_text
from pddldomains.simulator import SimulationError, State

#: Instancias al azar que se prueban para añadir cada tarea a la red.
TASK_TRIES = 25
#: Intentos de generar un problema (cada uno con su estado inicial).
ATTEMPTS = 10
_WORD = re.compile(r"[^\s();]+")


class HTNWalkGenerator(Generator):
    """Genérico, para cualquier colección jerárquica (HDDL) sin acciones durativas.

    Parte de un problema de la colección (``base``, por defecto el más pequeño): sus objetos,
    su estado inicial y su red de tareas. Con ``mode=tasks`` cambia la red: la forman
    ``tasks`` instancias al azar de las tareas de la red del problema base (``deliver`` en
    transport…), y cada una se añade solo si se puede descomponer desde el estado al que lleva
    la anterior. Con ``mode=state`` cambia el estado inicial: el problema base tras ``steps``
    acciones al azar, si su red (y su objetivo) se pueden descomponer desde él. Con
    ``mode=both``, las dos cosas. Los problemas nuevos no tienen objetivo, salvo con
    ``mode=state``, que conserva el del problema base.

    La descomposición encontrada es un plan jerárquico, así que el problema tiene solución;
    se guarda junto al problema, en el formato de las IPC, y ``generate`` lo valida (con
    pandaPIparser o, si no está compilado, con el verificador interno). La búsqueda
    descompone las tareas al azar con vuelta atrás (ver ``docs/es/generadores.md``) y prueba
    como mucho ``budget`` expansiones por tarea: en algunas colecciones casi ninguna instancia
    al azar se descompone a tiempo y el generador no encuentra problemas.
    """

    name = "htn-walk"
    collection = ""
    description = (
        "genérico para colecciones jerárquicas (HDDL): red de tareas (o estado inicial) al azar, "
        "con un plan jerárquico"
    )
    params = (
        Param("collection", str, None, "colección jerárquica del catálogo (obligatorio)"),
        Param("base", str, "", "problema de partida (por defecto, el más pequeño)"),
        Param("tasks", int, "1..4", "tareas de la red inicial (modos tasks y both)", minimum=1),
        Param(
            "steps",
            int,
            "5..20",
            "acciones del paseo que cambia el estado inicial (modos state y both)",
            minimum=0,
        ),
        Param(
            "mode",
            str,
            "tasks",
            "tasks: nueva red de tareas; state: nuevo estado inicial; both: las dos cosas",
            choices=("tasks", "state", "both"),
        ),
        Param(
            "budget",
            int,
            20000,
            "expansiones como mucho al descomponer cada tarea (o la red, con mode=state)",
            minimum=100,
        ),
    )

    def collection_of(self, catalog: Catalog, params: dict[str, Any]) -> Collection:
        if not params.get("collection"):
            raise GeneratorError(_("htn-walk necesita -p collection=<colección>"))
        collection = catalog.find(params["collection"])
        analysis = Analyzer(catalog).analyze(collection)
        if "hierarchical" not in analysis.tags or {"temporal", "pddlplus"} & set(analysis.tags):
            raise GeneratorError(
                _(
                    "htn-walk solo admite colecciones jerárquicas sin acciones durativas "
                    "('{collection}' es {tags})",
                    collection=collection.id,
                    tags=" ".join(analysis.tags),
                )
            )
        return collection

    def generate(
        self, params: dict[str, Any], seed: int, name: str, collection: Collection
    ) -> GeneratedProblem:
        if params["base"]:
            base = collection.task(params["base"])
        else:
            base = min(collection.tasks, key=lambda t: t.problem.stat().st_size)
        domain_text = read_text(base.domain)
        problem_text = read_text(base.problem)
        domain = read_domain(domain_text)
        problem = read_problem(problem_text)
        try:
            engine = Decomposer(domain, problem)
            found = self._search(engine, problem, params, random.Random(seed))
        except SimulationError as error:
            raise GeneratorError(str(error)) from error
        if found is None:
            raise GeneratorError(
                _(
                    "no se ha encontrado ninguna red de tareas que se pueda descomponer desde "
                    "{base} (pruebe otro modo o más budget)",
                    base=base.id,
                )
            )
        plan, tasks, state = found
        spell = _spelling(domain_text, problem_text)
        text = _write(name, domain, problem, problem_text, tasks, state, params["mode"], spell)
        notes = {"base": base.id, "plan-length": len(plan.actions), "tasks": len(plan.root)}
        return GeneratedProblem(text, plan.text(spell), notes, domain=base.domain)

    def _search(
        self, engine: Decomposer, problem: Problem, params: dict[str, Any], rng: random.Random
    ) -> tuple[HTNPlan, list[Task] | None, State] | None:
        """El plan, las tareas de la red nueva (``None`` si se conserva la del problema base)
        y el estado inicial; ``None`` si no se encuentra nada."""
        mode = params["mode"]
        network = problem.htn
        names = sorted(
            {s.name for s in network.subtasks if s.name in engine.tasks} if network else set()
        ) or sorted(engine.tasks)
        initial = engine.initial_state()
        for _attempt in range(ATTEMPTS):
            state = initial
            if mode in ("state", "both"):
                state = engine.random_walk(initial, params["steps"], rng)
            if mode == "state":
                if network is None:
                    return None
                plan = engine.solve_network(
                    network, state, rng, goal=problem.goal, budget=params["budget"]
                )
                if plan is not None:
                    return plan, None, state
                continue
            ids = count()
            found: HTNPlan | None = None
            tasks: list[Task] = []
            current = state
            for _task in range(params["tasks"]):
                for _try in range(TASK_TRIES):
                    task = engine.random_task(rng.choice(names), rng)
                    if task is None:
                        continue
                    piece = engine.solve([task], current, rng, ids=ids, budget=params["budget"])
                    if piece is None or not piece.actions:
                        continue  # sin acciones, la tarea ya estaba hecha: no aporta nada
                    found = piece if found is None else found.extend(piece)
                    tasks.append(task)
                    current = piece.final
                    break
            if found is not None:
                return found, tasks, state
        return None


def _spelling(*texts: str) -> Callable[[str], str]:
    """Una función que devuelve a cada nombre sus mayúsculas (las del primer texto en que
    aparece): pandaPIparser distingue mayúsculas y el lector las quita."""
    spelled: dict[str, str] = {}
    for text in texts:
        for word in _WORD.findall(re.sub(r";[^\n]*", "", text)):
            spelled.setdefault(word.lower(), word)
    return lambda word: spelled.get(word, word)


def _original(text: str, offset: int) -> str:
    """El texto de la S-expresión que empieza en ``offset`` (hasta su paréntesis de cierre)."""
    depth = 0
    index = offset
    while index < len(text):
        char = text[index]
        if char == ";":
            index = text.find("\n", index)
            if index < 0:
                break
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[offset : index + 1]
        index += 1
    return text[offset:]


def _write(
    name: str,
    domain: Domain,
    problem: Problem,
    problem_text: str,
    tasks: list[Task] | None,
    state: State,
    mode: str,
    spell: Callable[[str], str],
) -> str:
    """El problema en HDDL: los objetos del problema base y la red y el estado nuevos."""

    def words(atom: tuple[str, ...]) -> str:
        return "(" + " ".join(spell(word) for word in atom) + ")"

    def section(key: str) -> str | None:
        offset = problem.section_offsets.get(key)
        return _original(problem_text, offset) if offset is not None else None

    comment = _(
        "Generado por descomposición aleatoria desde el problema '{name}'", name=problem.name
    )
    lines = [f"; {comment}", f"(define (problem {name})"]
    lines.append(f"  (:domain {spell(problem.domain_name or domain.name)})")
    objects = section(":objects")
    if objects:
        lines.append("  " + objects)
    if tasks is None:
        htn = section(":htn")
        if htn:
            lines.append("  " + htn)
    else:
        ordered = problem.htn is None or problem.htn.is_total_order()
        lines.append("  (:htn")
        lines.append("    :parameters ()")
        lines.append(f"    {':ordered-subtasks' if ordered else ':subtasks'} (and")
        lines.extend(f"      (task{i} {words(task)})" for i, task in enumerate(tasks))
        lines.append("    )")
        lines.append("  )")
    if mode == "tasks" and section(":init"):
        lines.append("  " + (section(":init") or ""))
    else:
        lines.append("  (:init")
        lines.extend(f"    {words(atom)}" for atom in sorted(state.atoms))
        for term, value in sorted(state.values.items()):
            number = int(value) if float(value).is_integer() else value
            lines.append(f"    (= {words(term)} {number})")
        lines.append("  )")
    if mode == "state" and problem.goal is not None:
        goal = section(":goal")
        if goal:
            lines.append("  " + goal)
    metric = section(":metric")
    if metric:
        lines.append("  " + metric)
    lines.append(")")
    return "\n".join(lines) + "\n"
