"""SIADEX, el planificador de HPDL: convertir sus planes al formato de las IPC y ejecutarlo.

Con ``-t``, SIADEX escribe el árbol de descomposición del plan que encuentra:

1. ``Root:0-1-``: los identificadores de las tareas de la red objetivo;
2. un bloque por tarea, en el orden en que se expandieron, separados por ``===``: ``Tarea:N``
   y, si es compuesta, el método aplicado (``(:method nombre``, su precondición y su red
   ``:tasks``, ya instanciadas). Las acciones y las inlines tienen el bloque vacío;
3. las sustituciones de variables (``?v <- x``), que no hacen falta;
4. ``Lista de tareas:``, una línea por nodo: ``[i] <i> :unexpanded (tarea args)`` para las
   tareas, ``[i] <i> :action (:inline)`` para las inlines y ``[i] :action (acción args)`` para
   la acción de una tarea primitiva (o de una inline);
5. ``###`` y el plan: ``:action (acción args)``.

:func:`siadex_plan` reproduce la numeración de SIADEX: un contador empieza en el número de
raíces y recorre los bloques en orden; un bloque con k subtareas (tareas e inlines, en el orden
escrito) da a sus hijos los k números siguientes, y uno vacío da el siguiente a su acción. Cada
número se comprueba contra la lista de tareas. El plan resultante usa el número de la tarea
primitiva para su acción, sin las inlines (las del traductor: la comprobación del ``:goal`` y
las de cierre), sin la tarea raíz auxiliar de los problemas con ``:htn :parameters`` (sus
subtareas pasan a ser las raíces) y con los nombres originales del mapa.
"""

import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pddldomains.catalog import ROOT
from pddldomains.hpdl import TranslationMap
from pddldomains.htn import Decomposition, HTNPlan
from pddldomains.i18n import _
from pddldomains.simulator import State

#: Variable de entorno con el ejecutable de SIADEX (por defecto, ``tools/bin/siadex``).
ENV_VAR = "SIADEX"
#: El envoltorio que deja ``scripts/build_siadex.sh``.
WRAPPER = ROOT / "tools" / "bin" / "siadex"
#: Límite de profundidad por defecto (SIADEX busca en profundidad y no detecta ciclos).
DEPTH_LIMIT = 2000

#: Una línea del plan: ``:action (a args)``, con ``start: s end: e`` si es temporal.
_PLAN_LINE = re.compile(r":action \(([^()]*)\)(?:\s+start:\s*(\S+)\s+end:\s*(\S+))?\s*$")
_LIST_LINE = re.compile(r"\[(\d+)\] (<i> )?:(unexpanded|action) \((.*)\)\s*$")
_TASK_TOKEN = re.compile(r"\(|\)|\[|\]|<|>|[^\s()\[\]<>]+")


#: La marca ``(bt)`` de los elementos de un bloque ``< >`` (o una tarea ``bt`` sin argumentos:
#: lo decide la lista de tareas).
_MARK: tuple[str, ...] = ("bt",)


class SiadexOutputError(ValueError):
    """Una salida de SIADEX que no se entiende o no casa consigo misma."""


@dataclass
class _Block:
    task: int
    method: str | None = None
    children: list[tuple[str, ...] | None] = field(default_factory=list)  # None: una inline


def _atom(text: str) -> tuple[str, ...]:
    return tuple(text.replace("(", " ").replace(")", " ").split())


def _network_entries(text: str) -> list[tuple[str, ...] | None]:
    """Las subtareas de la red de un bloque, en orden: las tareas con sus argumentos y
    ``None`` por cada inline. La red es un árbol de ``( )``, ``[ ]`` y ``< >``."""
    tokens = _TASK_TOKEN.findall(text)
    entries: list[tuple[str, ...] | None] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "(" and index + 1 < len(tokens):
            following = tokens[index + 1]
            if following.lower() in (":inline", ":!inline"):
                depth = 0  # se salta la inline entera
                while index < len(tokens):
                    depth += {"(": 1, ")": -1}.get(tokens[index], 0)
                    index += 1
                    if depth == 0:
                        break
                entries.append(None)
                continue
            if following not in ("(", "[", "<", ")"):
                end = tokens.index(")", index)
                atom = tuple(tokens[index + 1 : end])
                # Con < >, SIADEX marca cada elemento con (bt): ((bt) (tarea …)).
                group_start = index > 0 and tokens[index - 1] == "("
                entries.append(_MARK if group_start and atom == ("bt",) else atom)
                index = end + 1
                continue
        index += 1
    return entries


type _PlanLine = tuple[tuple[str, ...], float | None, float | None]


def _parse(
    output: str,
) -> tuple[list[int], list[_Block], dict[int, tuple[str, tuple[str, ...]]], list[_PlanLine]]:
    lines = output.splitlines()
    root_line = next((i for i, line in enumerate(lines) if line.startswith("Root:")), None)
    if root_line is None:
        raise SiadexOutputError(_("no hay plan: falta la línea 'Root:' (¿se ejecutó con -t?)"))
    roots = [
        int(x) for x in re.findall(r"\d+", lines[root_line].split("Root:", 1)[1].split("E")[0])
    ]
    list_line = next(
        (i for i, line in enumerate(lines) if i > root_line and line.strip() == "Lista de tareas:"),
        None,
    )
    if list_line is None:
        raise SiadexOutputError(_("no hay plan: falta la lista de tareas"))
    plan_line = next((i for i, line in enumerate(lines) if line.strip() == "###"), None)
    if plan_line is None:
        raise SiadexOutputError(_("no hay plan: falta la línea '###'"))
    blocks: list[_Block] = []
    for chunk in "\n".join(lines[root_line + 1 : list_line]).split("\n===\n"):
        text = chunk.strip().removeprefix("===").strip()
        match = re.match(r"Tarea:(\d+)\s*", text)
        if not match:
            continue  # las sustituciones de variables
        block = _Block(int(match.group(1)))
        rest = text[match.end() :]
        method = re.search(r"\(:method\s+(\S+)", rest)
        if method:
            block.method = method.group(1)
            tasks = re.search(r"^:tasks\b", rest, re.MULTILINE)
            if tasks is None:
                raise SiadexOutputError(_("la tarea {id} no tiene red (:tasks)", id=block.task))
            body = rest[tasks.end() :].strip()
            body = body[1:] if body.startswith("(") else body  # el paréntesis de la red
            block.children = _network_entries(body)
        blocks.append(block)
    nodes: dict[int, tuple[str, tuple[str, ...]]] = {}
    for line in lines[list_line + 1 : plan_line]:
        match = _LIST_LINE.match(line.strip())
        if match:
            kind = "task" if match.group(3) == "unexpanded" else "action"
            if match.group(2) and match.group(3) == "action":
                kind = "inline"
            nodes[int(match.group(1))] = (kind, _atom(match.group(4)))
    # El plan va por stdout y el árbol por stderr: con los dos en un fichero, el plan sale
    # después de ###, pero se acepta en cualquier sitio (las líneas del árbol no empiezan así).
    plan: list[_PlanLine] = []
    for line in lines:
        match = _PLAN_LINE.match(line.strip())
        if match and not line.startswith("["):
            start, end = match.group(2), match.group(3)
            times = (
                (float(start), float(end))
                if start is not None and end is not None
                else (None, None)
            )
            plan.append((_atom(match.group(1)), *times))
    return roots, blocks, nodes, plan


def siadex_plan(output: str, mapping: TranslationMap | None = None) -> HTNPlan:
    """El plan jerárquico (en el formato de las IPC) de la salida de ``planner -t`` (stdout y
    stderr juntos), con los nombres originales del mapa de la traducción."""
    roots, blocks, nodes, plan = _parse(output)
    original = mapping.original_names() if mapping else {}

    def name(word: str) -> str:
        return original.get(word.lower(), word)

    def restore(atom: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(name(word) for word in atom)

    def check(identifier: int, expected: tuple[str, ...] | None, kinds: tuple[str, ...]) -> None:
        node = nodes.get(identifier)
        found = node[1] if node else None
        same = node is not None and node[0] in kinds
        if same and expected is not None:
            same = tuple(w.lower() for w in found or ()) == tuple(w.lower() for w in expected)
        if not same:
            raise SiadexOutputError(
                _(
                    "el nodo {id} de la lista de tareas no es el esperado ({expected}); la "
                    "numeración no casa con la salida",
                    id=identifier,
                    expected=" ".join(expected) if expected else ":inline",
                )
            )

    counter = len(roots)
    inline: set[int] = {r for r in roots if nodes.get(r, ("", ()))[0] == "inline"}
    decompositions: list[Decomposition] = []
    primitive: dict[int, int] = {}  # tarea primitiva → número de su acción
    for block in blocks:
        if block.task not in nodes:
            raise SiadexOutputError(_("la tarea {id} no está en la lista de tareas", id=block.task))
        if block.method is None:
            primitive[block.task] = counter
            kinds = ("action",) if nodes[block.task][0] != "inline" else ("action", "inline")
            check(counter, None if block.task in inline else nodes[block.task][1], kinds)
            counter += 1
            continue
        children = []
        for child in block.children:
            if child is _MARK and nodes.get(counter) != ("task", ("bt",)):
                continue
            if child is None:
                check(counter, None, ("inline",))
                inline.add(counter)
            else:
                check(counter, child, ("task",))
                children.append(counter)
            counter += 1
        decompositions.append(
            Decomposition(
                block.task, restore(nodes[block.task][1]), name(block.method), tuple(children)
            )
        )
    # La tarea raíz auxiliar (T9) desaparece: sus subtareas son las raíces del plan.
    auxiliary = {name.lower() for name in mapping.auxiliary_tasks} if mapping else set()
    spliced = {d.id: d for d in decompositions if nodes[d.id][1][0].lower() in auxiliary}
    if spliced:
        roots = [child for r in roots for child in (spliced[r].subtasks if r in spliced else (r,))]
        decompositions = [d for d in decompositions if d.id not in spliced]
    actions_by_number = sorted(
        (number, task) for task, number in primitive.items() if task not in inline
    )
    if len(actions_by_number) != len(plan):
        raise SiadexOutputError(
            _(
                "el plan tiene {count} acciones y el árbol {nodes}",
                count=len(plan),
                nodes=len(actions_by_number),
            )
        )
    actions = []
    for (number, task), (atom, _start, _end) in zip(actions_by_number, plan, strict=True):
        if tuple(w.lower() for w in nodes[number][1]) != tuple(w.lower() for w in atom):
            raise SiadexOutputError(
                _(
                    "la acción {number} del árbol no es la del plan ({action})",
                    number=number,
                    action=" ".join(atom),
                )
            )
        actions.append((task, restore(nodes[task][1])))
    return HTNPlan(
        actions,
        [r for r in roots if r not in inline],
        decompositions,
        State(frozenset(), frozenset(), {}),
    )


#: La separación entre dos sucesos que SIADEX pone en el mismo instante (PDDL 2.1 exige
#: separar los que dependen uno de otro, y SIADEX no lo hace).
EPSILON = 0.01


def siadex_schedule(
    output: str, mapping: TranslationMap | None = None, *, epsilon: float = EPSILON
) -> list[tuple[float, float, tuple[str, ...]]]:
    """Los tiempos del plan de un dominio temporal (fase 3): por acción, su inicio, su duración
    y la acción con los nombres originales, en el tiempo del HDDL (deshecha la escala del mapa,
    ``time_scale``). Los sucesos que SIADEX pone en el mismo instante se separan ``epsilon``
    (:func:`separated`). Da :class:`SiadexOutputError` si el plan no tiene tiempos."""
    _roots, _blocks, _nodes, plan = _parse(output)
    original = mapping.original_names() if mapping else {}
    scale = mapping.time_scale if mapping else 1
    result = []
    for atom, start, end in plan:
        if start is None or end is None:
            raise SiadexOutputError(_("el plan no tiene tiempos (¿el dominio no es temporal?)"))
        restored = tuple(original.get(word.lower(), word) for word in atom)
        result.append((start / scale, (end - start) / scale, restored))
    return separated(result, epsilon) if epsilon else result


def separated(
    schedule: Sequence[tuple[float, float, tuple[str, ...]]], epsilon: float = EPSILON
) -> list[tuple[float, float, tuple[str, ...]]]:
    """``schedule`` con los sucesos simultáneos separados ``epsilon``: SIADEX pone en el mismo
    instante, por ejemplo, el final de una acción y el comienzo de la que usa su efecto, y
    PDDL 2.1 (y VAL) exige separarlos. Los sucesos se recorren en orden (en el mismo instante,
    los finales antes que los comienzos, y los comienzos en el orden del plan) y cada comienzo
    va al menos ``epsilon`` después del suceso anterior. Las duraciones no cambian: un
    comienzo que se retrasa retrasa su final. Ningún comienzo se adelanta."""
    events = []
    for index, (start, duration, _action) in enumerate(schedule):
        events.append((round(start, 9), 1, index))
        events.append((round(start + duration, 9), 0, index))
    events.sort()
    starts: dict[int, float] = {}
    last: float | None = None
    for time, kind, index in events:
        if kind == 1:
            moment = time if last is None else max(time, last + epsilon)
            starts[index] = moment
        else:
            moment = starts[index] + schedule[index][1]
        last = moment if last is None else max(last, moment)
    return [(starts[i], duration, action) for i, (_s, duration, action) in enumerate(schedule)]


def schedule_text(schedule: Sequence[tuple[float, float, tuple[str, ...]]]) -> str:
    """Un plan temporal en el formato de PDDL 2.1 (``t: (acción args) [duración]``), el que
    lee VAL."""
    return "".join(
        f"{start:.3f}: ({' '.join(action)}) [{duration:.3f}]\n"
        for start, duration, action in schedule
    )


def siadex_plan_text(output: str, mapping: TranslationMap | None = None) -> str:
    """El plan de :func:`siadex_plan` escrito en el formato de las IPC."""
    return siadex_plan(output, mapping).text()


# --- Ejecutar SIADEX ------------------------------------------------------------------------


def find_siadex() -> Path | None:
    """El ejecutable de SIADEX: ``$SIADEX``, ``tools/bin/siadex`` o ``siadex`` en el PATH."""
    if ENV_VAR in os.environ:
        candidate = Path(os.environ[ENV_VAR])
        return candidate if candidate.is_file() else None
    if WRAPPER.is_file() and os.access(WRAPPER, os.X_OK):
        return WRAPPER
    found = shutil.which("siadex")
    return Path(found) if found else None


@dataclass
class SiadexRun:
    """Una ejecución de SIADEX.

    Attributes:
        outcome: ``plan``, ``no-plan`` (``Empty stack``), ``memory``, ``time``,
            ``parse-error`` o ``error``.
        output: stderr (el árbol, hasta ``###``) y después stdout (el plan).
        exit_code: el código de salida.
    """

    outcome: str
    output: str
    exit_code: int


def run_siadex(
    domain: Path,
    problem: Path,
    *,
    time: float = 60,
    memory_mb: int = 2048,
    depth_limit: int | None = DEPTH_LIMIT,
    options: Sequence[str] = (),
) -> SiadexRun:
    """Ejecuta SIADEX (con ``-t``) sobre un dominio y un problema HPDL."""
    executable = find_siadex()
    if executable is None:
        raise FileNotFoundError(_("SIADEX no está instalado (scripts/build_siadex.sh)"))
    command = [str(executable), "--time", str(time), "--memory", str(memory_mb)]
    if depth_limit is not None:
        command += ["--depth_limit", str(depth_limit)]
    command += [*options, "-d", str(domain), "-p", str(problem)]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=time + 60, check=False
        )
    except subprocess.TimeoutExpired:
        return SiadexRun("time", "", 124)
    # SIADEX escribe el árbol (hasta ###) por stderr y el plan por stdout.
    output = result.stderr + result.stdout
    return SiadexRun(classify(output, result.returncode), output, result.returncode)


def classify(output: str, exit_code: int) -> str:
    """El resultado de una ejecución de SIADEX a partir de su salida."""
    if re.search(r"^[1-9]\d* errors .*parsing", output, re.MULTILINE):
        return "parse-error"
    if re.search(r"^###$", output, re.MULTILINE):
        return "plan"
    if "bad_alloc" in output:
        return "memory"
    if exit_code in (124, 137):
        return "time"
    if "Empty stack" in output:
        return "no-plan"
    return "error"
