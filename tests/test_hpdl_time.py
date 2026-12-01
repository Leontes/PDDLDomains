"""El tiempo entre HDDL 2.1 y HPDL (fase 3): acciones durativas, literales temporizados y la
escala del tiempo, en las dos direcciones, y los planes temporales de SIADEX.

SIADEX usa tiempos enteros, comprueba las condiciones ``at end`` al empezar la acción y pone en
el mismo instante sucesos que dependen uno de otro; la traducción y el conversor lo rodean (ver
``docs/es/htn.md``, «Tiempo»).
"""

from pathlib import Path

import pytest

from pddldomains.catalog import Catalog
from pddldomains.hpdl import (
    TranslationError,
    translate_domain,
    translate_hpdl_files,
    translate_problem,
    translate_tasks,
)
from pddldomains.pddl import read_domain, read_problem
from pddldomains.siadex import find_siadex, run_siadex, schedule_text, siadex_schedule
from pddldomains.val import find_tool, validate_schedule

#: Un dominio de HDDL 2.1 pequeño, con un caso de cada cosa.
DOMAIN = """(define (domain t)
 (:requirements :hierarchy :typing :durative-actions :timed-initial-literals :numeric-fluents)
 (:types sitio)
 (:predicates (abierto ?s - sitio) (hecho ?s - sitio) (listo))
 (:functions (tarda ?s - sitio))
 (:task visitar :parameters (?s - sitio))
 (:durative-action ver :parameters (?s - sitio)
   :duration (= ?duration (tarda ?s))
   :condition (and (at start (abierto ?s)) (over all (abierto ?s)) (at end (listo)))
   :effect (and (at end (hecho ?s)) (at start (not (listo))) (at end (listo))))
 (:durative-action esperar :parameters () :duration (= ?duration 2.5)
   :condition () :effect (at end (listo)))
 (:method m :parameters (?s - sitio) :task (visitar ?s)
   :ordered-subtasks (and (esperar) (ver ?s))))"""

PROBLEM = """(define (problem p) (:domain t)
 (:objects a b - sitio)
 (:htn :parameters () :subtasks (and (visitar a) (visitar b)))
 (:init (listo) (= (tarda a) 3) (= (tarda b) 4.5) (abierto a)
   (at 100 (not (abierto a))) (at 10 (abierto b)) (at 30.25 (not (abierto b)))))"""


def translated(problem: str = PROBLEM) -> tuple[str, str, int]:
    domain, mapping = translate_domain(DOMAIN, problems={"p": problem})
    return domain, translate_problem(problem, DOMAIN, mapping, name="p"), mapping.time_scale


# --- HDDL 2.1 → HPDL ------------------------------------------------------------------------


def test_durative_actions() -> None:
    domain, _problem, _scale = translated()
    assert ":durative-actions" in domain.splitlines()[1]
    action = domain[
        domain.index("(:durative-action ver") : domain.index("(:durative-action esperar")
    ]
    assert ":duration (= ?duration (tarda ?s))" in action
    assert "(at start (abierto ?s))" in action and "(over all (abierto ?s))" in action
    # SIADEX comprueba at end al empezar: se refuerza con over all.
    assert "(at end (listo))\n      (over all (listo))" in action
    assert "(at end (hecho ?s))" in action and "(at start (not (listo)))" in action


def test_time_scale() -> None:
    """SIADEX redondea los tiempos a enteros: con dos decimales (30.25), todo por 100. Las
    funciones que solo salen en las duraciones (tarda) se escalan en el estado inicial."""
    domain, problem, scale = translated()
    assert scale == 100
    assert ":duration (= ?duration 250)" in domain
    assert "(= (tarda a) 300)" in problem and "(= (tarda b) 450)" in problem


def test_timed_literals_become_windows() -> None:
    _domain, problem, _scale = translated()
    # Cierto al principio y borrado a 100; añadido a 10 y borrado a 30.25 (por 100).
    assert "(between 0 and 10000 (abierto a))" in problem
    assert "(between 1000 and 3025 (abierto b))" in problem
    assert "    (abierto a)\n" not in problem
    _domain, _problem, scale = translated(PROBLEM.replace("30.25", "30").replace("4.5", "4"))
    assert scale == 10  # por la duración de esperar, 2.5
    never_deleted = translated(PROBLEM.replace("(at 30.25 (not (abierto b)))", ""))[1]
    assert "(between 100 and 10000000 (abierto b))" in never_deleted  # escala 10


def test_problem_with_more_decimals_needs_the_domain() -> None:
    _domain, mapping = translate_domain(DOMAIN, problems={"p": PROBLEM.replace("30.25", "30")})
    with pytest.raises(TranslationError, match="decimal"):
        translate_problem(PROBLEM.replace("30.25", "30.125"), DOMAIN, mapping, name="p")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("(:method m", "(:durative-method m", "durative methods|métodos durativos"),
        (
            ":ordered-subtasks (and (esperar) (ver ?s))",
            ":subtasks (and (t1 (esperar)) (t2 (ver ?s))) :ordering (< (end t1) (start t2))",
            "HPDL",
        ),
        ("(at end (hecho ?s))", "(at end (when (listo) (hecho ?s)))", "conditional|condicionales"),
        ("(at start (abierto ?s))", "(at 3 (abierto ?s))", "at <"),
    ],
)
def test_what_hpdl_cannot_write(old: str, new: str, message: str) -> None:
    assert old in DOMAIN
    with pytest.raises(TranslationError, match=message):
        translate_domain(DOMAIN.replace(old, new), problems={"p": PROBLEM})


# --- Ida y vuelta: HDDL 2.1 → HPDL → HDDL 2.1 ------------------------------------------------


@pytest.mark.parametrize("identifier", ["hddl-2.1/transport", "hddl-2.1/satellite"])
def test_round_trip(catalog: Catalog, identifier: str) -> None:
    collection = catalog.find(identifier)
    hpdl = translate_tasks(collection.tasks, collection=identifier)
    task = collection.tasks[0]
    back = translate_hpdl_files(
        ("domain.hpdl", hpdl.files["domain.hpdl"]), [(task.name, hpdl.files[f"{task.name}.hpdl"])]
    )
    original = read_domain(task.domain.read_text())
    again = read_domain(back.files["domain.hddl"])
    assert {t.name for t in original.tasks} == {t.name for t in again.tasks}
    assert {f"{m.task[0]}__{m.name}" for m in original.methods if m.task} == {
        m.name for m in again.methods
    }
    assert [(o.kind, o.name) for o in original.operators] == [
        (o.kind, o.name) for o in again.operators
    ]
    problem = read_problem(back.files[f"{task.name}.hddl"])
    assert problem.htn is not None and len(problem.htn.subtasks) == len(
        read_problem(task.problem.read_text()).htn.subtasks  # type: ignore[union-attr]
    )


# --- Con SIADEX y VAL -----------------------------------------------------------------------


@pytest.mark.skipif(
    find_siadex() is None or find_tool("Validate") is None, reason="faltan SIADEX o VAL"
)
def test_siadex_solves_temporal_transport(catalog: Catalog, tmp_path: Path) -> None:
    collection = catalog.find("hddl-2.1/transport")
    translation = translate_tasks(collection.tasks, collection=collection.id)
    for name, text in translation.files.items():
        (tmp_path / name).write_text(text)
    run = run_siadex(tmp_path / "domain.hpdl", tmp_path / "p01.hpdl", time=30)
    assert run.outcome == "plan", run.output[-500:]
    schedule = tmp_path / "temporal.txt"
    schedule.write_text(schedule_text(siadex_schedule(run.output, translation.mapping)))
    task = collection.tasks[0]
    result = validate_schedule(task.domain, task.problem, schedule)
    assert result.valid, result.message
