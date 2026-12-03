"""Planes y requisitos alrededor de la traducción a HPDL.

* Los requisitos de HPDL (:mod:`pddldomains.hpdl.requirements`): toda construcción de una
  traducción tiene su requisito declarado.
* La vuelta al HDDL de un plan jerárquico escrito con los nombres del HPDL traducido
  (``translate plan --from hpdl``, :func:`pddldomains.hpdl.plan_to_hddl`) y su validación.

``datos/hpdl/planes/`` son tres planes de un planificador de HPDL sobre ``htn-smoke-test``
traducido, cada uno con el mapa de su colección.
"""

import json
from pathlib import Path

import pytest

from pddldomains.catalog import Catalog
from pddldomains.cli import main
from pddldomains.hpdl import TranslationMap, plan_to_hddl, spelling_of, translate_tasks
from pddldomains.hpdl.reader import read_hpdl_domain, read_hpdl_problem
from pddldomains.hpdl.requirements import expand, missing_requirements, requirement_uses
from pddldomains.htn import read_plan
from pddldomains.pddl import read_text
from pddldomains.siadex import siadex_plan
from pddldomains.val import find_tool, validate_htn

DATA = Path(__file__).resolve().parent / "datos"
PLANS = DATA / "hpdl" / "planes"
SIADEX = DATA / "siadex"

requires_panda = pytest.mark.skipif(
    find_tool("pandaPIparser") is None, reason="pandaPIparser no está compilado"
)


# --- Requisitos -----------------------------------------------------------------------------

DOMAIN = """(define (domain r)
  (:requirements :typing :htn-expansion)
  (:types cosa)
  (:predicates (p ?x - cosa) (q ?x - cosa))
  (:functions (f ?x - cosa))
  (:action a :parameters (?x - cosa)
    :precondition (and (not (and (p ?x) (q ?x))) (exists (?y - cosa) (p ?y)) (> (f ?x) 1))
    :effect (when (p ?x) (q ?x)))
  (:task t :parameters () (:method m :precondition (or (p ?x) (not (= ?x ?x))) :tasks ((a ?x)))))"""


def test_requirement_rules() -> None:
    uses = {use.requirement for use in requirement_uses(read_hpdl_domain(DOMAIN))}
    assert {
        ":typing", ":disjunctive-preconditions", ":existential-preconditions", ":fluents",
        ":conditional-effects", ":negative-preconditions", ":equality", ":htn-expansion",
    } <= uses  # fmt: skip
    missing = missing_requirements(read_hpdl_domain(DOMAIN))
    assert ":disjunctive-preconditions" in missing and ":typing" not in missing
    assert ":disjunctive-preconditions" in expand([":adl"])
    assert ":fluents" in expand([":durative-actions"])  # en HPDL, a diferencia de PDDL


def test_problem_requirements() -> None:
    problem = """(define (problem p) (:domain r) (:objects a - cosa)
      (:init (between 1 and 5 (p a)) (= (f a) 2)) (:tasks-goal :tasks ((t))))"""
    missing = missing_requirements(read_hpdl_domain(DOMAIN), [read_hpdl_problem(problem)])
    assert ":timed-initial-literals" in missing and ":fluents" in missing


def test_towers_declares_disjunctive_preconditions(catalog: Catalog) -> None:
    collection = catalog.find("ipc-2020-htn-total-order/towers")
    domain = translate_tasks([collection.tasks[0]], collection=collection.id).files["domain.hpdl"]
    assert ":disjunctive-preconditions" in domain.splitlines()[1]
    assert "(not (and (= ?o2 ?o1) (= ?t2 ?t1)))" in domain


def test_every_translation_declares_its_requirements(catalog: Catalog) -> None:
    """Ninguna traducción (dominio y problemas) usa una construcción sin su requisito."""
    for identifier in sorted(
        c for c in catalog.collections if "-htn-" in c or c.startswith("hddl-")
    ):
        collection = catalog.find(identifier)
        files = translate_tasks(collection.tasks, collection=identifier).files
        for name, text in files.items():
            if not name.startswith("domain"):
                continue
            problems = (
                [t for n, t in files.items() if not n.startswith("domain")]
                if name == "domain.hpdl"
                else [files[name.split("-", 1)[1]]]
            )
            missing = missing_requirements(
                read_hpdl_domain(text), [read_hpdl_problem(p) for p in problems]
            )
            assert not missing, f"{identifier}/{name}: {missing}"


# --- De un plan con nombres HPDL al HDDL ----------------------------------------------------


def example(name: str) -> tuple[str, TranslationMap, str]:
    """El plan, el mapa y la tarea del catálogo de un ejemplo."""
    plan = (PLANS / f"{name}.plan").read_text()
    mapping = TranslationMap.from_json(json.loads((PLANS / f"{name}.traduccion.json").read_text()))
    collection, problem = name.rsplit("-", 1)
    return plan, mapping, f"{collection.replace('_', '/')}/{problem}"


EXAMPLES = sorted(path.stem for path in PLANS.glob("*.plan"))


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_convert(name: str, catalog: Catalog, tmp_path: Path) -> None:
    text, mapping, task_id = example(name)
    task = catalog.find_task(task_id)
    spelling = spelling_of(read_text(task.domain), read_text(task.problem))
    plan = plan_to_hddl(read_plan(text, keep_case=True), mapping, spelling=spelling)
    assert all(not d.task[0].startswith("hddl_root") for d in plan.decompositions)
    if find_tool("pandaPIparser") is not None:
        path = tmp_path / "plan.txt"
        path.write_text(plan.text())
        result = validate_htn(task.domain, task.problem, path)
        assert result.valid, result.message


def test_woodworking_gets_the_hddl_root() -> None:
    text, mapping, _task = example("ipc-2020-htn-total-order_woodworking-p02")
    assert "root 1\n1 hddl_root_p02" in text
    plan = plan_to_hddl(read_plan(text, keep_case=True), mapping)
    assert [d.task[0] for d in plan.decompositions if d.id in plan.root] == [
        "grindNplane",
        "grindNplane",
        "do_colour",
    ]
    assert "root 3 4 5" in plan.text()


def test_case_does_not_matter(catalog: Catalog) -> None:
    text, mapping, task_id = example("ipc-2023-htn-partial-order_ultralight-cockpit-p01")
    shouted = text.replace("check_condition", "CHECK_CONDITION")
    task = catalog.find_task(task_id)
    spelling = spelling_of(read_text(task.domain), read_text(task.problem))
    plain = plan_to_hddl(read_plan(text, keep_case=True), mapping, spelling=spelling).text()
    assert plan_to_hddl(read_plan(shouted, keep_case=True), mapping, spelling=spelling).text() == (
        plain
    )


@pytest.mark.parametrize("case", sorted(p.name for p in SIADEX.iterdir()))
def test_siadex_plans_round_trip(case: str) -> None:
    """El plan de SIADEX escrito con los nombres del HPDL, devuelto con --from hpdl, es el
    mismo que da --from siadex."""
    output = (SIADEX / case / "salida.txt").read_text()
    mapping = TranslationMap.from_json(json.loads((SIADEX / case / "traduccion.json").read_text()))
    hpdl_names = siadex_plan(output).text()
    back = plan_to_hddl(read_plan(hpdl_names, keep_case=True), mapping)
    assert back.text() == siadex_plan(output, mapping).text()


def test_cli_translate_plan_from_hpdl(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    name = "ipc-2020-htn-total-order_woodworking-p02"
    arguments = ["translate", "plan", "--from", "hpdl", str(PLANS / f"{name}.plan")]
    arguments += ["--map", str(PLANS / f"{name}.traduccion.json")]
    assert main([*arguments, "-o", str(tmp_path / "plan.txt")]) == 0
    assert "root 3 4 5" in (tmp_path / "plan.txt").read_text()
    with_task = [*arguments, "--task", "ipc-2020-htn-total-order/woodworking/p02"]
    assert main(with_task) == 0
    assert "do_colour p2 red spray_varnisher0 untreated" in capsys.readouterr().out
    assert main(arguments[:5]) == 2  # sin --map


# --- Validación de un plan jerárquico -------------------------------------------------------


@requires_panda
def test_cli_validates_hierarchical_plans(tmp_path: Path) -> None:
    case = SIADEX / "to-transport-p01"
    task = "ipc-2020-htn-total-order/transport/p01"
    plan = case / "plan.txt"
    assert main(["validate", "--task", task, str(plan)]) == 0
    domain = "dominios/ipc-2020-htn-total-order/transport/domain.hddl"
    problem = "dominios/ipc-2020-htn-total-order/transport/p01.hddl"
    assert main(["validate", domain, problem, str(plan)]) == 0
    lines = plan.read_text().splitlines()
    # Sin la acción 7 (y la tarea que la usa sin ella): pandaPIparser lo rechaza.
    without = [line for line in lines if not line.startswith("7 ")]
    without = [line.removesuffix(" 7") if line.startswith("17 ") else line for line in without]
    (tmp_path / "sin-accion.txt").write_text("\n".join(without) + "\n")
    assert main(["validate", "--task", task, str(tmp_path / "sin-accion.txt")]) == 1
    # Con la tarea citándola todavía: el plan no tiene la estructura de un plan.
    dangling = [line for line in lines if not line.startswith("7 ")]
    (tmp_path / "colgando.txt").write_text("\n".join(dangling) + "\n")
    assert main(["validate", "--task", task, str(tmp_path / "colgando.txt")]) == 1
