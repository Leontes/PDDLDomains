"""VAL (https://github.com/KCL-Planning/VAL): validar planes y comprobar la sintaxis.

``scripts/build_val.sh`` compila ``Validate`` y ``Parser`` en ``tools/bin/``; también se
buscan en la variable de entorno ``VAL_BIN`` (el directorio de los ejecutables) y en el
``PATH``.

**El código de salida de VAL no es fiable** (ver ``docs/es/val.md``): sale con 0 cuando no
puede leer el plan ("Bad plan file!", también si no existe) y con 1 cuando el plan no es
válido. Por eso el veredicto se lee del texto:

* ``valid``: VAL dice "Plan valid";
* ``invalid``: el plan se ha leído y no es válido (código 1);
* ``error``: VAL no ha dado veredicto (plan ilegible, fallo de segmentación, sin memoria,
  sin tiempo). Un error no dice nada del plan.

VAL puede necesitar mucha memoria con planes grandes (2,3 GB con storage p20 de la IPC
2006), así que se ejecuta con un límite duro de memoria virtual (``RLIMIT_AS``): por
defecto, el 80 % de la memoria disponible.

VAL no entiende HDDL. Los planes jerárquicos (HTN) se validan con el verificador de
pandaPIparser (``scripts/build_panda.sh``), el de las IPC de 2020 y 2023, que lee el plan en el
formato de esas competiciones (las acciones y la descomposición entre ``==>`` y ``<==``) y da
su veredicto en la última línea (``Plan verification result: true``). :func:`validate` y
:func:`parse_check` lo usan solos cuando el dominio es jerárquico. Si pandaPIparser no está
compilado, :func:`validate` usa el verificador de :mod:`pddldomains.htn`, y el resultado lo
dice (``tool = "internal"``).
"""

import os
import re
import resource
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from pddldomains.catalog import ROOT
from pddldomains.i18n import _

#: Directorio donde ``scripts/build_val.sh`` deja los ejecutables.
VAL_BIN_DIR = ROOT / "tools" / "bin"
#: Variable de entorno con otro directorio de ejecutables de VAL.
ENV_VAR = "VAL_BIN"
#: Tolerancia por defecto de VAL (``-t``): sucesos más cercanos cuentan como simultáneos.
DEFAULT_TOLERANCE = 0.01


def find_tool(name: str) -> Path | None:
    """Un ejecutable de VAL (``Validate`` o ``Parser``): ``$VAL_BIN``, ``tools/bin`` o ``PATH``."""
    directories = [Path(os.environ[ENV_VAR])] if ENV_VAR in os.environ else []
    directories.append(VAL_BIN_DIR)
    for directory in directories:
        candidate = directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which(name)
    return Path(found) if found else None


def available_memory_mb() -> int:
    """La memoria disponible en MB (``MemAvailable`` de ``/proc/meminfo``)."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 4096


def default_memory_mb() -> int:
    """El límite de memoria por defecto: el 80 % de la disponible."""
    return int(available_memory_mb() * 0.8)


@dataclass
class ValResult:
    """El resultado de validar un plan.

    Attributes:
        verdict: ``"valid"``, ``"invalid"`` o ``"error"``.
        message: resumen en una línea (el motivo, si no es válido).
        value: el valor del plan según la métrica ("Final value"), si VAL lo da.
        violated: preferencias violadas, si las hay.
        exit_code: código de salida de VAL.
        output: salida completa de VAL.
        tool: quién ha validado: ``"VAL"``, ``"pandaPIparser"`` o ``"internal"`` (el
            verificador de :mod:`pddldomains.htn`).
    """

    verdict: str
    message: str
    value: float | None = None
    violated: list[str] = field(default_factory=list)
    exit_code: int | None = None
    output: str = ""
    tool: str = "VAL"

    @property
    def valid(self) -> bool:
        """Si el plan es válido."""
        return self.verdict == "valid"


#: Motivos de un plan inválido, por orden de preferencia para el resumen.
_INVALID_REASONS = (
    "Goal not satisfied",
    "Plan failed to execute",
    "Mutex violation",
    "Unsatisfied precondition",
    "Invariant",
    "Failure to satisfy",
    "Plan invalid",
)


def parse_output(output: str, exit_code: int) -> ValResult:
    """Lee el veredicto de la salida de ``Validate``."""
    value_match = re.search(r"Final value: (\S+)", output)
    value = None
    if value_match:
        try:
            value = float(value_match.group(1))
        except ValueError:
            value = None
    violated = sorted(set(re.findall(r"Preference (\S+) violated", output, re.IGNORECASE)))
    if re.search(r"^Plan valid", output, re.MULTILINE):
        return ValResult("valid", _("plan válido"), value, violated, exit_code, output)
    if "Bad plan file" in output or "Bad plan description" in output:
        return ValResult(
            "error", _("VAL no ha podido leer el plan"), value, violated, exit_code, output
        )
    if "bad_alloc" in output:
        return ValResult("error", _("VAL se ha quedado sin memoria"), None, [], exit_code, output)
    if exit_code < 0 or exit_code == 139:
        return ValResult(
            "error",
            _("VAL ha fallado (fallo de segmentación); ver docs/es/val.md"),
            None,
            [],
            exit_code,
            output,
        )
    if exit_code == 1 or "Plan failed" in output or "Goal not satisfied" in output:
        reason = next((r for r in _INVALID_REASONS if r in output), _("plan no válido"))
        detail = _first_problem_line(output)
        message = f"{reason}: {detail}" if detail else reason
        return ValResult("invalid", message, value, violated, exit_code, output)
    last = output.strip().splitlines()[-1] if output.strip() else _("sin salida")
    message = _("VAL terminó con código {code}: {last}", code=exit_code, last=last)
    return ValResult("error", message, value, violated, exit_code, output)


def _first_problem_line(output: str) -> str:
    """La primera línea que explica el fallo (las de "Plan Repair Advice")."""
    lines = output.splitlines()
    for index, line in enumerate(lines):
        if "Plan Repair Advice" in line:
            for detail in lines[index + 1 :]:
                if detail.strip():
                    return detail.strip()
    return ""


def _limit_memory(megabytes: int) -> None:
    limit = megabytes * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def is_hierarchical(domain: Path) -> bool:
    """Si un dominio es jerárquico (HDDL): por su extensión o por tener tareas o métodos."""
    if domain.suffix == ".hddl":
        return True
    try:
        from pddldomains.pddl import read_domain, read_text

        return read_domain(read_text(domain)).hierarchical
    except Exception:  # un dominio ilegible lo trata VAL, que dirá por qué
        return False


def validate(
    domain: Path,
    problem: Path,
    plan: Path,
    *,
    tolerance: float | None = None,
    memory_mb: int | None = None,
    timeout: float | None = 300,
    verbose: bool = False,
) -> ValResult:
    """Valida ``plan`` con VAL (``Validate``), o con pandaPIparser si el dominio es jerárquico
    (entonces ``tolerance`` no se usa)."""
    if is_hierarchical(domain):
        return validate_htn(domain, problem, plan, memory_mb=memory_mb, timeout=timeout)
    validate_bin = find_tool("Validate")
    if validate_bin is None:
        return ValResult("error", _("VAL no está compilado (scripts/build_val.sh)"))
    if not plan.exists():
        return ValResult("error", _("no existe el plan {path}", path=plan))
    command = [str(validate_bin)]
    if verbose:
        command.append("-v")
    if tolerance is not None:
        command += ["-t", str(tolerance)]
    command += [str(domain), str(problem), str(plan)]
    memory = memory_mb or default_memory_mb()
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            preexec_fn=lambda: _limit_memory(memory),
        )
    except subprocess.TimeoutExpired:
        return ValResult("error", _("VAL no ha terminado en {seconds} s", seconds=timeout))
    return parse_output(process.stdout + process.stderr, process.returncode)


#: Lo que se quita de un dominio jerárquico para validar solo sus acciones.
_HIERARCHY_SECTIONS = {":task", ":method", ":durative-method"}
_HIERARCHY_REQUIREMENTS = {":hierarchy", ":method-preconditions", ":method-constraints"}


def without_hierarchy(domain_text: str, problem_text: str) -> tuple[str, str]:
    """Un dominio y un problema jerárquicos sin la jerarquía (sin tareas, métodos ni red
    inicial), para que VAL valide solo las acciones de un plan: un plan temporal de HDDL 2.1,
    que pandaPIparser no lee. Sin ``:goal``, el problema pide ``(and)``. Los campos vacíos,
    ``()``, pasan a ``(and)``, que es lo que lee VAL."""
    from pddldomains.sexpr import SList, parse, to_text

    def empty_fields(node: SList) -> None:
        for index, item in enumerate(node):
            if isinstance(item, SList):
                if (
                    not item
                    and index > 0
                    and node[index - 1] in (":precondition", ":effect", ":condition")
                ):
                    item.append("and")
                else:
                    empty_fields(item)

    (domain,) = parse(domain_text)
    (problem,) = parse(problem_text)
    assert isinstance(domain, SList) and isinstance(problem, SList)
    kept = SList(domain.offset)
    for item in domain:
        if isinstance(item, SList) and item and item[0] in _HIERARCHY_SECTIONS:
            continue
        if isinstance(item, SList) and item and item[0] == ":requirements":
            requirements = SList(item.offset)
            requirements.extend(r for r in item if r not in _HIERARCHY_REQUIREMENTS)
            item = requirements
        kept.append(item)
    empty_fields(kept)
    actions = SList(problem.offset)
    actions.extend(x for x in problem if not (isinstance(x, SList) and x and x[0] == ":htn"))
    if not any(isinstance(x, SList) and x and x[0] == ":goal" for x in actions):
        actions.append(parse("(:goal (and))")[0])
    return to_text(kept, 0) + "\n", to_text(actions, 0) + "\n"


def validate_schedule(
    domain: Path,
    problem: Path,
    schedule: Path,
    *,
    tolerance: float | None = None,
    memory_mb: int | None = None,
    timeout: float | None = 300,
) -> ValResult:
    """Valida con VAL un plan temporal (``t: (acción args) [duración]``) de un dominio
    jerárquico temporal (HDDL 2.1), sin la jerarquía (:func:`without_hierarchy`): que las
    acciones se pueden ejecutar en esos tiempos. La descomposición no se comprueba. La
    tolerancia por defecto es 0,001, por debajo de la separación de los planes de SIADEX
    (:data:`pddldomains.siadex.EPSILON`)."""
    import tempfile

    domain_text, problem_text = without_hierarchy(
        domain.read_text(encoding="utf-8", errors="replace"),
        problem.read_text(encoding="utf-8", errors="replace"),
    )
    with tempfile.TemporaryDirectory(prefix="pddldomains-val-") as temporary:
        flat_domain = Path(temporary) / "domain.pddl"
        flat_problem = Path(temporary) / "problem.pddl"
        flat_domain.write_text(domain_text, encoding="utf-8")
        flat_problem.write_text(problem_text, encoding="utf-8")
        return validate(
            flat_domain,
            flat_problem,
            schedule,
            tolerance=0.001 if tolerance is None else tolerance,
            memory_mb=memory_mb,
            timeout=timeout,
        )


#: Códigos de color de la salida de pandaPIparser.
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _run(
    command: list[str], memory_mb: int | None, timeout: float | None
) -> subprocess.CompletedProcess[str] | None:
    memory = memory_mb or default_memory_mb()
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            preexec_fn=lambda: _limit_memory(memory),
        )
    except subprocess.TimeoutExpired:
        return None


def validate_htn(
    domain: Path,
    problem: Path,
    plan: Path,
    *,
    memory_mb: int | None = None,
    timeout: float | None = 300,
) -> ValResult:
    """Valida un plan jerárquico con el verificador de pandaPIparser (o, si no está
    compilado, con el de :mod:`pddldomains.htn`)."""
    panda = find_tool("pandaPIparser")
    if panda is None:
        return verify_internal(domain, problem, plan)
    if not plan.exists():
        return ValResult("error", _("no existe el plan {path}", path=plan))
    broken = _plan_structure(plan)
    if broken is not None:
        # pandaPIparser revienta (segmentation fault) con un plan así: se rechaza antes.
        return ValResult("invalid", broken, tool="internal")
    process = _run(
        [str(panda), "--verify", str(domain), str(problem), str(plan)], memory_mb, timeout
    )
    if process is None:
        return ValResult(
            "error", _("pandaPIparser no ha terminado en {seconds} s", seconds=timeout)
        )
    result = parse_htn_output(_ANSI.sub("", process.stdout + process.stderr), process.returncode)
    if result.valid:
        # pandaPIparser acepta una tarea descompuesta con menos subtareas que su método (un plan
        # al que le falta una acción): el verificador interno lo comprueba también.
        internal = verify_internal(domain, problem, plan)
        if internal.verdict == "invalid":
            message = _("pandaPIparser lo acepta, pero {message}", message=internal.message)
            return ValResult("invalid", message, output=result.output, tool="internal")
    return result


def _plan_structure(plan: Path) -> str | None:
    """Lo que está mal en la estructura de un plan jerárquico (identificadores repetidos o
    citados sin definir), o ``None``."""
    from pddldomains.htn import PlanFormatError, read_plan

    try:
        parsed = read_plan(plan.read_text(encoding="utf-8", errors="replace"))
    except PlanFormatError as error:
        return _("el plan no tiene el formato de las IPC (línea {line})", line=str(error))
    defined = [identifier for identifier, _task in parsed.actions]
    defined += [d.id for d in parsed.decompositions]
    repeated = sorted({i for i in defined if defined.count(i) > 1})
    if repeated:
        return _("el identificador {id} está repetido en el plan", id=repeated[0])
    known = set(defined)
    cited = [*parsed.root, *(s for d in parsed.decompositions for s in d.subtasks)]
    for identifier in cited:
        if identifier not in known:
            return _("el plan cita el identificador {id}, que no define", id=identifier)
    return None


def verify_internal(domain: Path, problem: Path, plan: Path) -> ValResult:
    """Valida un plan jerárquico con el verificador de :mod:`pddldomains.htn`."""
    from pddldomains.htn import Decomposer, PlanFormatError, read_plan
    from pddldomains.pddl import PDDLStructureError, read_domain, read_problem, read_text
    from pddldomains.sexpr import PDDLSyntaxError
    from pddldomains.simulator import SimulationError

    tool = "internal"
    try:
        engine = Decomposer(read_domain(read_text(domain)), read_problem(read_text(problem)))
        hierarchical = read_plan(plan.read_text(encoding="utf-8", errors="replace"))
        problems = engine.verify(hierarchical)
    except PlanFormatError as error:
        message = _(
            "el plan no está en el formato jerárquico de las IPC (línea {line})", line=error
        )
        return ValResult("error", message, tool=tool)
    except (OSError, PDDLSyntaxError, PDDLStructureError, SimulationError) as error:
        return ValResult("error", str(error), tool=tool)
    if problems:
        return ValResult("invalid", "; ".join(problems), tool=tool)
    return ValResult("valid", _("plan válido"), tool=tool)


def parse_htn_output(output: str, exit_code: int) -> ValResult:
    """Lee el veredicto de la salida del verificador de pandaPIparser (sin colores)."""
    tool = "pandaPIparser"
    verdict = re.search(r"^Plan verification result: (true|false)", output, re.MULTILINE)
    if verdict and verdict.group(1) == "true":
        return ValResult("valid", _("plan válido"), None, [], exit_code, output, tool)
    if verdict:
        # Las comprobaciones van tras "Checking the given plan" (antes está la configuración,
        # con líneas como "Lenient mode: false"); las que fallan acaban en ": false" ("Plan is
        # executable: false"), y las demás líneas explican por qué.
        start = output.find("Checking the given plan")
        checks = output[start if start >= 0 else 0 : verdict.start()].splitlines()[1:]
        failed = [
            line.split(":")[0].strip() for line in checks if line.rstrip().endswith(": false")
        ]
        details = [
            line.strip()
            for line in checks
            if line.strip() and not re.search(r": (true|false|unknown)\s*$", line)
        ]
        message = "; ".join(failed) or _("plan no válido")
        if details:
            message += f" ({details[0]}{' …' if len(details) > 1 else ''})"
        return ValResult("invalid", message, None, [], exit_code, output, tool)
    last = output.strip().splitlines()[-1] if output.strip() else _("sin salida")
    message = _("pandaPIparser terminó con código {code}: {last}", code=exit_code, last=last)
    return ValResult("error", message, None, [], exit_code, output, tool)


@dataclass(frozen=True)
class ValMessage:
    """Un mensaje de ``Parser`` de VAL.

    Attributes:
        level: ``"error"`` o ``"warning"``.
        file: fichero al que se refiere, si lo dice.
        line: línea, si la dice (0 si no).
        text: el mensaje.
    """

    level: str
    file: Path | None
    line: int
    text: str


@dataclass
class ParseResult:
    """El resultado de comprobar un dominio y un problema con ``Parser`` de VAL.

    Attributes:
        ok: si VAL los ha leído sin errores.
        errors: número de errores que da VAL.
        warnings: número de avisos que da VAL.
        messages: los mensajes de VAL.
        exit_code: código de salida.
    """

    ok: bool
    errors: int
    warnings: int
    messages: list[ValMessage]
    exit_code: int | None


_PARSER_MESSAGE = re.compile(
    r"^(?P<file>\S+): line: (?P<line>\d+): (?P<kind>Warning|Error|Fatal Error)\b:?\s*(?P<text>.*)$",
    re.MULTILINE,
)


def parse_check(
    domain: Path, problem: Path | None = None, *, memory_mb: int | None = None, timeout: float = 120
) -> ParseResult:
    """Comprueba la sintaxis con ``Parser`` de VAL (que no necesita plan), o con pandaPIparser
    si el dominio es jerárquico (entonces hace falta el problema)."""
    if problem is not None and is_hierarchical(domain):
        return _parse_check_htn(domain, problem, memory_mb=memory_mb, timeout=timeout)
    parser_bin = find_tool("Parser")
    if parser_bin is None:
        message = ValMessage("error", None, 0, _("VAL no está compilado (scripts/build_val.sh)"))
        return ParseResult(False, 1, 0, [message], None)
    command = [str(parser_bin), str(domain)] + ([str(problem)] if problem else [])
    memory = memory_mb or default_memory_mb()
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            preexec_fn=lambda: _limit_memory(memory),
        )
    except subprocess.TimeoutExpired:
        message = ValMessage(
            "error", None, 0, _("VAL no ha terminado en {seconds} s", seconds=timeout)
        )
        return ParseResult(False, 1, 0, [message], None)
    output = process.stdout + process.stderr
    counts = re.search(r"Errors:\s*(\d+),\s*warnings:\s*(\d+)", output)
    errors = int(counts.group(1)) if counts else 0
    warnings = int(counts.group(2)) if counts else 0
    messages = [
        ValMessage(
            "warning" if match["kind"] == "Warning" else "error",
            Path(match["file"]),
            int(match["line"]),
            match["text"].strip(),
        )
        for match in _PARSER_MESSAGE.finditer(output)
    ]
    if not counts:
        text = _(
            "VAL terminó con código {code} sin leer los ficheros (ver docs/es/val.md)",
            code=process.returncode,
        )
        messages.append(ValMessage("error", None, 0, text))
        errors = max(errors, 1)
    return ParseResult(errors == 0, errors, warnings, messages, process.returncode)


def _parse_check_htn(
    domain: Path, problem: Path, *, memory_mb: int | None, timeout: float
) -> ParseResult:
    """Comprueba un dominio y un problema HDDL leyéndolos con pandaPIparser."""
    panda = find_tool("pandaPIparser")
    if panda is None:
        message = ValMessage(
            "error", None, 0, _("pandaPIparser no está compilado (scripts/build_panda.sh)")
        )
        return ParseResult(False, 1, 0, [message], None)
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        output_file = Path(directory) / "problema.htn"
        process = _run(
            [str(panda), str(domain), str(problem), str(output_file)], memory_mb, timeout
        )
    if process is None:
        message = ValMessage(
            "error", None, 0, _("pandaPIparser no ha terminado en {seconds} s", seconds=timeout)
        )
        return ParseResult(False, 1, 0, [message], None)
    if process.returncode == 0:
        return ParseResult(True, 0, 0, [], 0)
    output = _ANSI.sub("", process.stdout + process.stderr).strip()
    detail = output.splitlines()[-1] if output else _("sin salida")
    message = ValMessage(
        "error",
        None,
        0,
        _(
            "pandaPIparser no ha podido leerlo (código {code}): {detail}",
            code=process.returncode,
            detail=detail,
        ),
    )
    return ParseResult(False, 1, 0, [message], process.returncode)
