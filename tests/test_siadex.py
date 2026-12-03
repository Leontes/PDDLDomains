"""SIADEX (:mod:`pddldomains.siadex`): el conversor de su salida al formato de plan de las IPC
y, si está instalado (``scripts/build_siadex.sh``), su ejecución sobre las traducciones.

Los datos de ``datos/siadex/`` son salidas reales de SIADEX (``planner -t``) con el mapa de su
traducción y el plan que tiene que salir, validado con pandaPIparser contra el HDDL original:
transport (orden total), rover (orden parcial), blocksworld-gtohp (con ``:goal``) y woodworking
(con ``:htn :parameters``).

Los tests con SIADEX se saltan si no está instalado. El de validez (criterio 10) resuelve todo
el dataset ``htn-smoke-test`` con 60 s por problema y tarda unos minutos: solo se ejecuta con
``PDDLDOMAINS_SIADEX_FULL=1``.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from pddldomains.catalog import Catalog
from pddldomains.cli import main
from pddldomains.hpdl import MAP_FILE, TranslationMap
from pddldomains.siadex import (
    SiadexOutputError,
    classify,
    find_siadex,
    run_siadex,
    schedule_text,
    separated,
    siadex_plan,
    siadex_plan_text,
    siadex_schedule,
)
from pddldomains.val import find_tool, validate, validate_schedule, verify_internal

DATA = Path(__file__).resolve().parent / "datos" / "siadex"
CASES = sorted(path.name for path in DATA.iterdir())


def load(case: str) -> tuple[str, TranslationMap]:
    mapping = TranslationMap.from_json(json.loads((DATA / case / MAP_FILE).read_text()))
    return (DATA / case / "salida.txt").read_text(), mapping


# --- 8. El conversor ------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_converter_gives_the_expected_plan(case: str, catalog: Catalog) -> None:
    output, mapping = load(case)
    expected = (DATA / case / "plan.txt").read_text()
    assert siadex_plan_text(output, mapping) == expected
    assert mapping.collection is not None
    task = catalog.find_task(f"{mapping.collection}/{case.rsplit('-', 1)[1]}")
    temporal = DATA / case / "temporal.txt"
    if temporal.exists():  # HDDL 2.1: el plan temporal de las acciones
        assert schedule_text(siadex_schedule(output, mapping)) == temporal.read_text()
        if find_tool("Validate") is not None:
            result = validate_schedule(task.domain, task.problem, temporal)
            assert result.valid, result.message
        return
    result = verify_internal(task.domain, task.problem, DATA / case / "plan.txt")
    assert result.valid, result.message


def test_separated() -> None:
    """Los sucesos simultáneos se separan: los finales antes que los comienzos, y cada comienzo
    un ε después del suceso anterior, sin cambiar las duraciones."""
    schedule = [(0.0, 5.0, ("a",)), (5.0, 2.0, ("b",)), (5.0, 1.0, ("c",)), (20.0, 1.0, ("d",))]
    assert separated(schedule, 0.01) == [
        (0.0, 5.0, ("a",)),
        (5.01, 2.0, ("b",)),
        (5.02, 1.0, ("c",)),
        (20.0, 1.0, ("d",)),
    ]
    assert schedule_text(separated(schedule, 0.01)).startswith(
        "0.000: (a) [5.000]\n5.010: (b) [2.000]\n"
    )


def test_schedule_needs_times() -> None:
    output, mapping = load("to-transport-p01")
    with pytest.raises(SiadexOutputError, match="times|tiempos"):
        siadex_schedule(output, mapping)


def test_converter_drops_the_root_task() -> None:
    output, mapping = load("to-woodworking-p02")
    plan = siadex_plan(output, mapping)
    assert len(plan.root) == 3
    assert all(d.task[0] != "hddl_root_p02" for d in plan.decompositions)
    assert ("do_colour", "p2", "red", "spray_varnisher0", "untreated") in [
        d.task for d in plan.decompositions
    ]


def test_converter_without_goal_inline() -> None:
    output, mapping = load("to-blocksworld-gtohp-p01")
    assert mapping.problems["p01"]["goal_check"] is True
    plan = siadex_plan(output, mapping)
    assert len(plan.actions) == 22


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Tarea:2\n", "Tarea:99\n"),  # un identificador que no está
        ("   (get_to truck_0 city_loc_1)\n", "   (get_to truck_0 city_loc_2)\n"),  # otra tarea
    ],
)
def test_converter_rejects_numbering_that_does_not_match(old: str, new: str) -> None:
    output, mapping = load("to-transport-p01")
    assert old in output
    with pytest.raises(SiadexOutputError):
        siadex_plan(output.replace(old, new, 1), mapping)


def test_converter_needs_a_plan() -> None:
    with pytest.raises(SiadexOutputError, match="Root"):
        siadex_plan("Exception caught!: std::bad_alloc\n")
    with pytest.raises(SiadexOutputError):
        siadex_plan("Root:0-1-2-\n[Error]: Empty stack\n")


def test_classify() -> None:
    assert classify((DATA / "to-transport-p01" / "salida.txt").read_text(), 0) == "plan"
    assert classify("Root:0-Exception caught!: std::bad_alloc\n", 0) == "memory"
    assert classify("Root:0-1-\n", 124) == "time"
    assert classify("Root:0-1-\n[Error]: Empty stack\n", 0) == "no-plan"
    assert classify("x.hpdl:1: error: syntax error\n1 errors 0 warnings parsing domain\n", 0) == (
        "parse-error"
    )
    assert classify("Segmentation fault\n", 139) == "error"


def test_cli_translate_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case = DATA / "po-rover-p02"
    arguments = ["translate", "plan", "--from", "siadex", str(case / "salida.txt")]
    arguments += ["--map", str(case / MAP_FILE)]
    assert main([*arguments, "-o", str(tmp_path / "plan.txt")]) == 0
    assert (tmp_path / "plan.txt").read_text() == (case / "plan.txt").read_text()
    assert main(arguments) == 0
    assert capsys.readouterr().out == (case / "plan.txt").read_text()
    assert main(["translate", "plan", str(case / "salida.txt")]) == 2  # falta --from
    broken = tmp_path / "salida.txt"
    broken.write_text("Root:0-\n")
    assert main(["translate", "plan", "--from", "siadex", str(broken)]) == 2


# --- 9 y 10. Con SIADEX ---------------------------------------------------------------------

requires_siadex = pytest.mark.skipif(find_siadex() is None, reason="SIADEX no está instalado")


@pytest.fixture(scope="module")
def smoke_test(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[dict[str, str]]]:
    """El dataset htn-smoke-test traducido a HPDL, con las dos colecciones de HDDL 2.1."""
    directory = tmp_path_factory.mktemp("smoke-hpdl")
    assert main(["dataset", "htn-smoke-test", "--export", str(directory), "--to", "hpdl"]) == 0
    tasks = json.loads((directory / "dataset.json").read_text())["tasks"]
    assert len(tasks) == 40
    return directory, tasks


def run_all(
    directory: Path, tasks: list[dict[str, str]], **limits: float
) -> list[tuple[dict[str, str], object]]:
    def run(entry: dict[str, str]) -> tuple[dict[str, str], object]:
        domain, problem = directory / entry["domain_file"], directory / entry["problem_file"]
        return entry, run_siadex(domain, problem, **limits)  # type: ignore[arg-type]

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, tasks))


@requires_siadex
def test_siadex_reads_every_translation(
    smoke_test: tuple[Path, list[dict[str, str]]],
) -> None:
    """Criterio 9: SIADEX lee los 40 problemas sin errores (basta con unos segundos)."""
    directory, tasks = smoke_test
    for entry, run in run_all(directory, tasks, time=3, memory_mb=1024):
        assert run.outcome != "parse-error", f"{entry['collection']}: {run.output[-500:]}"  # type: ignore[attr-defined]


@requires_siadex
@pytest.mark.skipif(
    os.environ.get("PDDLDOMAINS_SIADEX_FULL") != "1", reason="PDDLDOMAINS_SIADEX_FULL=1"
)
def test_siadex_plans_are_valid(
    smoke_test: tuple[Path, list[dict[str, str]]], catalog: Catalog, tmp_path: Path
) -> None:
    """Criterio 10: con 60 s, 2 GB y profundidad 2000, ningún plan inválido, al menos 24
    planes, y los que daban planes inválidos con la traducción de pandaPIparser, válidos o sin
    plan."""
    directory, tasks = smoke_test
    plans = 0
    for entry, run in run_all(directory, tasks, time=60, memory_mb=2048, depth_limit=2000):
        if run.outcome != "plan":  # type: ignore[attr-defined]
            continue
        mapping = TranslationMap.from_json(json.loads((directory / entry["map_file"]).read_text()))
        plan = tmp_path / f"{entry['collection'].replace('/', '__')}.txt"
        plan.write_text(siadex_plan_text(run.output, mapping))  # type: ignore[attr-defined]
        task = catalog.find_task(f"{entry['collection']}/{entry['problem']}")
        if entry["collection"].startswith("hddl-2.1/"):
            # Temporal: pandaPIparser no lee HDDL 2.1; VAL valida las acciones y sus tiempos.
            timed = plan.with_suffix(".temporal.txt")
            timed.write_text(schedule_text(siadex_schedule(run.output, mapping)))  # type: ignore[attr-defined]
            result = validate_schedule(task.domain, task.problem, timed)
            assert result.valid, f"{task.id}: {result.message}"
            plans += 1
            continue
        for result in (
            validate(task.domain, task.problem, plan),
            verify_internal(task.domain, task.problem, plan),
        ):
            assert result.valid, f"{task.id}: {result.message}"
        # El mismo plan escrito con los nombres del HPDL, devuelto con --from hpdl, es igual.
        hpdl_names = tmp_path / f"{entry['collection'].replace('/', '__')}.hpdl.txt"
        hpdl_names.write_text(siadex_plan(run.output).text())  # type: ignore[attr-defined]
        back = tmp_path / f"{entry['collection'].replace('/', '__')}.back.txt"
        arguments = ["translate", "plan", "--from", "hpdl", str(hpdl_names)]
        arguments += ["--map", str(directory / entry["map_file"]), "-o", str(back)]
        assert main(arguments) == 0
        assert back.read_text() == plan.read_text(), task.id
        # Y la línea de órdenes da el mismo veredicto.
        assert main(["validate", "--task", task.id, str(back)]) == 0
        plans += 1
    assert plans >= 24
