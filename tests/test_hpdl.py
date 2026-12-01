"""Traducción de HDDL a HPDL (:mod:`pddldomains.hpdl`): las reglas T1–T12 y el catálogo entero.

Los números de los apartados son los criterios de aceptación de la traducción (ver
``docs/es/htn.md``, «HPDL y SIADEX»).
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from pddldomains.catalog import Catalog
from pddldomains.cli import main
from pddldomains.hpdl import (
    MAP_FILE,
    HPDLOptions,
    TranslationError,
    TranslationMap,
    translate_domain,
    translate_files,
    translate_problem,
    translate_tasks,
)

#: Un dominio con un caso de cada regla de la cabecera y de la precondición de los métodos.
DOMAIN = """(define (domain t)
 (:requirements :typing :hierarchy :negative-preconditions :method-preconditions :equality
                :existential-preconditions)
 (:types thing - object block - thing)
 (:constants c0 - thing)
 (:predicates (p ?x - thing) (q ?x - thing) (r ?x ?y - thing))
 (:task move :parameters (?a ?b - thing))
 (:action act :parameters (?x - thing)
   :precondition (not (exists (?y - thing) (r ?x ?y))) :effect (p ?x))
 (:action blk :parameters (?x - block) :precondition () :effect (p ?x))
 (:method m-same :parameters (?x - thing) :task (move ?x ?x) :subtasks (act ?x))
 (:method m-const :parameters (?x - thing) :task (move ?x c0) :subtasks (act ?x))
 (:method m-narrow :parameters (?x - block ?y - thing) :task (move ?x ?y) :subtasks (blk ?x))
 (:method m-clash :parameters (?u ?v ?a - thing) :task (move ?u ?v)
   :precondition (r ?u ?a) :subtasks (act ?a))
 (:method m-order :parameters (?a ?b ?y ?z - thing) :task (move ?a ?b)
   :precondition (and (not (p ?y)) (q ?y) (not (= ?a ?b))) :subtasks (and (act ?y) (act ?z)))
 (:method m-eq :parameters (?a ?b ?w - thing) :task (move ?a ?b)
   :precondition (and (q ?a) (= ?w ?a)) :subtasks (act ?w)))"""

PROBLEM = """(define (problem p1) (:domain t) (:objects k - block o - thing)
 (:htn :parameters (?h - block) :subtasks (move ?h o)) (:init (q o))
 (:goal (not (exists (?x - thing) (p ?x)))))"""


def method_text(domain: str, name: str) -> str:
    """El texto de un método de un dominio HPDL."""
    start = domain.index(f"(:method {name}\n")
    return domain[start : domain.index("\n    )", start)]


def precondition_items(method: str) -> list[str]:
    """Las líneas de la precondición de un método (una por conjunción)."""
    body = method.split(":precondition", 1)[1].split(":tasks", 1)[0].strip()
    if not body.startswith("(and"):
        return [body]
    return [line.strip() for line in body.splitlines()[1:-1]]


@pytest.fixture(scope="module")
def translated() -> tuple[str, str, TranslationMap]:
    domain, mapping = translate_domain(DOMAIN, problems=[PROBLEM])
    return domain, translate_problem(PROBLEM, DOMAIN, mapping), mapping


# --- 1. Cabecera de los métodos -------------------------------------------------------------


def test_repeated_variable_becomes_equality(translated: tuple[str, str, TranslationMap]) -> None:
    assert precondition_items(method_text(translated[0], "m-same")) == ["(= ?b ?a)"]
    assert "(act ?a)" in method_text(translated[0], "m-same")


def test_constant_becomes_equality(translated: tuple[str, str, TranslationMap]) -> None:
    assert precondition_items(method_text(translated[0], "m-const")) == ["(= ?b c0)"]


def test_narrower_type_becomes_type_check(translated: tuple[str, str, TranslationMap]) -> None:
    method = method_text(translated[0], "m-narrow")
    assert precondition_items(method) == ["(hddl_type_block ?a - block)"]
    assert "(blk ?a)" in method


def test_clashing_variable_is_renamed(translated: tuple[str, str, TranslationMap]) -> None:
    method = method_text(translated[0], "m-clash")
    assert precondition_items(method) == ["(r ?a ?a_2)"]
    assert ":tasks ((act ?a_2))" in method


# --- 2. Orden de la precondición ------------------------------------------------------------


def test_precondition_order(translated: tuple[str, str, TranslationMap]) -> None:
    items = precondition_items(method_text(translated[0], "m-order"))
    # Primero lo que liga, después el predicado de tipo de la variable que solo está en las
    # subtareas, el resto de la precondición y las restricciones.
    assert items == [
        "(q ?y)",
        "(hddl_type_thing ?z - thing)",
        "(not (p ?y))",
        "(not (= ?a ?b))",
    ]


# --- 3. Reescrituras ------------------------------------------------------------------------


def test_not_exists_becomes_forall(translated: tuple[str, str, TranslationMap]) -> None:
    domain, problem, _mapping = translated
    assert ":precondition (forall (?y - thing) (not (r ?x ?y)))" in domain
    assert "(:inline (forall (?x - thing) (not (p ?x))) ())" in problem
    assert ":universal-preconditions" in domain.splitlines()[1]


def test_equality_with_free_variable_eliminates_it(
    translated: tuple[str, str, TranslationMap],
) -> None:
    method = method_text(translated[0], "m-eq")
    assert precondition_items(method) == ["(q ?a)"]
    assert ":tasks ((act ?a))" in method
    assert "?w" not in method


def test_adds_are_guarded() -> None:
    """Rodeo del fallo de SIADEX al deshacer la adición de un hecho que ya era cierto: cada
    adición se condiciona a que no lo sea, y el borrado del mismo hecho no se aplica."""
    domain = DOMAIN.replace(
        "(:action blk :parameters (?x - block) :precondition () :effect (p ?x))",
        "(:action blk :parameters (?x - block ?y - thing) :precondition (not (q ?y))"
        " :effect (and (not (p ?y)) (p ?x) (q ?y) (not (r ?x ?x))))",
    ).replace("(blk ?x)", "(blk ?x ?y)")
    text, _mapping = translate_domain(domain)
    action = text[text.index("(:action blk") : text.index("(:task")]
    assert "(when (not (= ?y ?x)) (not (p ?y)))" in action
    assert "(when (not (p ?x)) (p ?x))" in action
    assert "\n      (q ?y)\n" in action  # la precondición ya dice que no es cierto
    assert "\n      (not (r ?x ?x))\n" in action  # ninguna adición de r
    assert ":conditional-effects" in text.splitlines()[1]


def test_delete_of_the_added_fact_is_dropped() -> None:
    domain = DOMAIN.replace(
        ":effect (p ?x))\n (:action blk", ":effect (and (not (p ?x)) (p ?x)))\n (:action blk"
    )
    text, _mapping = translate_domain(domain)
    action = text[text.index("(:action act") : text.index("(:action blk")]
    assert ":effect (when (not (p ?x)) (p ?x))\n" in action  # sin el borrado


# --- 4. Redes -------------------------------------------------------------------------------

NETWORKS = """(define (domain n)
 (:requirements :hierarchy)
 (:task top :parameters ())
 (:action a :parameters () :precondition () :effect ())
 (:action b :parameters () :precondition () :effect ())
 (:action c :parameters () :precondition () :effect ())
 (:action d :parameters () :precondition () :effect ())
 (:method m-total :parameters () :task (top) :ordered-subtasks (and (a) (b) (c)))
 (:method m-sp :parameters () :task (top)
   :subtasks (and (t1 (a)) (t2 (b)) (t3 (c)) (t4 (d)))
   :ordering (and (< t1 t3) (< t2 t3) (< t3 t4)))
 (:method m-nested :parameters () :task (top)
   :subtasks (and (t1 (a)) (t2 (b)) (t3 (c)))
   :ordering (and (< t1 t2)))
 %s)"""

N_SHAPED = """(:method m-n :parameters () :task (top)
   :subtasks (and (t1 (a)) (t2 (b)) (t3 (c)) (t4 (d)))
   :ordering (and (< t1 t3) (< t2 t3) (< t2 t4)))"""


def tasks_of(domain: str, method: str) -> str:
    text = method_text(domain, method)
    return text.split(":tasks ", 1)[1].strip()


def test_total_order_is_a_sequence() -> None:
    text, _mapping = translate_domain(NETWORKS % "")
    assert tasks_of(text, "m-total") == "((a) (b) (c))"


def test_series_parallel_networks() -> None:
    text, _mapping = translate_domain(NETWORKS % "")
    assert tasks_of(text, "m-sp") == "([ (a) (b) ] (c) (d))"
    # Una secuencia que acaba en un bloque sin orden se cierra con una inline vacía.
    assert tasks_of(text, "m-nested") == "([ ((a) (b)) (c) ] (:inline () ()))"
    angles, _mapping = translate_domain(NETWORKS % "", HPDLOptions(parallel="angles"))
    assert tasks_of(angles, "m-sp") == "(< (a) (b) > (c) (d))"
    assert tasks_of(angles, "m-nested") == "(< ((a) (b)) (c) > (:inline () ()))"


def test_non_series_parallel_network() -> None:
    with pytest.raises(TranslationError, match="series-parallel"):
        translate_domain(NETWORKS % N_SHAPED)
    text, mapping = translate_domain(NETWORKS % N_SHAPED, HPDLOptions(non_sp="linearize"))
    order = tasks_of(text, "m-n")
    assert re.fullmatch(r"\((\([abcd]\) ?){4}\)", order)
    assert order.index("(a)") < order.index("(c)") and order.index("(b)") < order.index("(d)")
    assert any("m-n" in warning for warning in mapping.warnings)


# --- 5. Nombres -----------------------------------------------------------------------------

NAMES = """(define (domain names)
 (:requirements :hierarchy :typing)
 (:types between - object)
 (:predicates (bind ?x - between) (Ready) (ready))
 (:task go :parameters (?x - between))
 (:action Step :parameters (?x - between) :precondition (bind ?x) :effect (ready))
 (:action step :parameters () :precondition (Ready) :effect ())
 (:method m :parameters (?x - between) :task (go ?x) :ordered-subtasks (and (Step ?x) (step))))"""


def test_names_siadex_does_not_take_are_renamed() -> None:
    text, mapping = translate_domain(NAMES)
    assert mapping.renamed["type"] == {"between": "between_2"}
    assert mapping.renamed["predicate"] == {"bind": "bind_2", "ready": "ready_2"}
    assert mapping.renamed["action"] == {"step": "step_2"}
    assert "(bind_2 ?x - between_2)" in text
    assert "(Ready)" in text and "(ready_2)" in text
    assert "((Step ?x) (step_2))" in text
    assert mapping.original_names()["step_2"] == "step"


def test_non_ascii_name_is_an_error() -> None:
    with pytest.raises(TranslationError, match="ASCII"):
        translate_domain(NAMES.replace("(Ready) (ready)", "(señal)").replace("(Ready)", "(señal)"))


# --- 6. Problemas ---------------------------------------------------------------------------


def test_goal_becomes_final_inline(translated: tuple[str, str, TranslationMap]) -> None:
    _domain, problem, mapping = translated
    assert problem.rstrip().endswith("(:inline (forall (?x - thing) (not (p ?x))) ()))\n  )\n)")
    assert mapping.problems["p1"]["goal_check"] is True


def test_empty_goal_adds_nothing() -> None:
    problem = PROBLEM.replace("(not (exists (?x - thing) (p ?x)))", "(and)")
    domain, mapping = translate_domain(DOMAIN, problems=[problem])
    text = translate_problem(problem, DOMAIN, mapping)
    assert ":inline" not in text
    assert mapping.problems["p1"]["goal_check"] is False


def test_network_variables_go_to_a_root_task(translated: tuple[str, str, TranslationMap]) -> None:
    """T9: SIADEX no propaga la ligadura de una variable de la red objetivo, así que la red
    pasa a un método de una tarea auxiliar que liga las variables en su precondición."""
    domain, problem, mapping = translated
    assert "  (:task hddl_root_p1\n    :parameters (?o1 - thing)\n" in domain
    method = method_text(domain, "hddl_root_p1")
    assert precondition_items(method) == ["(hddl_type_block ?h - block)"]
    assert ":tasks ((move ?h ?o1))" in method
    assert ":tasks ((hddl_root_p1 o) (:inline" in problem
    assert mapping.auxiliary_tasks == ["hddl_root_p1"]
    assert mapping.problems["p1"]["root_task"] == "hddl_root_p1"
    assert mapping.problems["p1"]["root_arguments"] == ["o"]


def test_root_task_needs_the_domain_translated_with_the_problem() -> None:
    _domain, mapping = translate_domain(DOMAIN)
    with pytest.raises(TranslationError, match="root task"):
        translate_problem(PROBLEM, DOMAIN, mapping)


def test_type_facts(translated: tuple[str, str, TranslationMap]) -> None:
    """Los hechos de tipo incluyen los subtipos y las constantes, y solo los de los tipos que
    hacen falta; los objetos de la red inicial, al final."""
    problem = translated[1]
    facts = re.findall(r"\((hddl_type_\w+) (\w+)\)", problem)
    assert facts == [
        ("hddl_type_block", "k"),
        ("hddl_type_thing", "c0"),
        ("hddl_type_thing", "k"),
        ("hddl_type_thing", "o"),
    ]
    assert sorted(translated[2].type_predicates) == ["block", "thing"]


# --- 7. El catálogo entero ------------------------------------------------------------------


def hierarchical_collections(catalog: Catalog) -> list[str]:
    return sorted(c for c in catalog.collections if "-htn-" in c or c.startswith("hddl-"))


@pytest.fixture(scope="module")
def whole_catalog(catalog: Catalog) -> dict[str, object]:
    """La traducción de todas las colecciones jerárquicas, o el error de cada una."""
    results: dict[str, object] = {}
    for identifier in hierarchical_collections(catalog):
        collection = catalog.find(identifier)
        try:
            results[identifier] = translate_tasks(collection.tasks, collection=identifier)
        except TranslationError as error:
            results[identifier] = error
    return results


def test_every_collection_translates(catalog: Catalog, whole_catalog: dict[str, object]) -> None:
    """Las 38 colecciones de HDDL clásico y las 2 de HDDL 2.1 (temporales, fase 3)."""
    failed = {k: v for k, v in whole_catalog.items() if isinstance(v, TranslationError)}
    assert not failed
    assert len(whole_catalog) == 40
    for identifier, result in whole_catalog.items():
        names = {t.name for t in catalog.find(identifier).tasks}
        assert {f"{name}.hpdl" for name in names} <= set(result.files)  # type: ignore[attr-defined]


def test_translation_is_deterministic(catalog: Catalog) -> None:
    for identifier in (
        "ipc-2020-htn-partial-order/um-translog",
        "ipc-2020-htn-total-order/woodworking",
        "ipc-2023-htn-partial-order/ultralight-cockpit",
    ):
        collection = catalog.find(identifier)
        first = translate_tasks(collection.tasks, collection=identifier)
        second = translate_tasks(collection.tasks, collection=identifier)
        assert first.files == second.files
        assert first.mapping.dumps() == second.mapping.dumps()


def test_map_round_trip(catalog: Catalog) -> None:
    collection = catalog.find("ipc-2020-htn-total-order/woodworking")
    mapping = translate_tasks(collection.tasks, collection=collection.id).mapping
    again = TranslationMap.from_json(json.loads(mapping.dumps()))
    assert again.dumps() == mapping.dumps()


def test_per_problem_domains() -> None:
    items = [
        (
            "p01",
            "domain-p01.hddl",
            NETWORKS % "",
            "(define (problem a) (:domain n) (:htn :subtasks (top)))",
        ),
        (
            "p02",
            "domain-p02.hddl",
            NETWORKS % "",
            "(define (problem b) (:domain n) (:htn :subtasks (top)))",
        ),
    ]
    result = translate_files(items)
    assert sorted(result.files) == ["domain-p01.hpdl", "domain-p02.hpdl", "p01.hpdl", "p02.hpdl"]
    assert result.mapping.problems["p02"]["domain"] == "domain-p02.hpdl"


# --- CLI ------------------------------------------------------------------------------------


def test_cli_translate_collection(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        ["translate", "--to", "hpdl", "ipc-2020-htn-total-order/transport", "-o", str(tmp_path)]
    )
    assert code == 0
    directory = tmp_path / "ipc-2020-htn-total-order" / "transport"
    assert (directory / "domain.hpdl").exists() and (directory / "p01.hpdl").exists()
    mapping = json.loads((directory / MAP_FILE).read_text())
    assert mapping["source"]["collection"] == "ipc-2020-htn-total-order/transport"
    assert "22" in capsys.readouterr().out


def test_cli_translate_files(tmp_path: Path) -> None:
    domain = tmp_path / "in" / "domain.hddl"
    domain.parent.mkdir()
    domain.write_text(DOMAIN)
    (tmp_path / "in" / "p1.hddl").write_text(PROBLEM)
    code = main(
        [
            "translate",
            "--to",
            "hpdl",
            str(domain),
            str(tmp_path / "in" / "p1.hddl"),
            "-o",
            str(tmp_path / "out"),
        ]
    )
    assert code == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "domain.hpdl",
        "p1.hpdl",
        MAP_FILE,
    ]


def test_cli_translate_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    domain = tmp_path / "domain.hddl"
    domain.write_text(NETWORKS % N_SHAPED)
    assert main(["translate", "--to", "hpdl", str(domain), "-o", str(tmp_path / "out")]) == 2
    assert "series-parallel" in capsys.readouterr().err
    assert main(["translate", str(domain), "-o", str(tmp_path / "out")]) == 2


def test_dataset_export_to_hpdl(tmp_path: Path) -> None:
    code = main(
        [
            "dataset",
            "htn-smoke-test",
            "--collection",
            "ipc-2020-htn-total-order/transport",
            "--export",
            str(tmp_path),
            "--to",
            "hpdl",
        ]
    )
    assert code == 0
    manifest = json.loads((tmp_path / "dataset.json").read_text())
    assert manifest["tasks"]
    for entry in manifest["tasks"]:
        for key in ("domain_file", "problem_file", "map_file"):
            assert (tmp_path / entry[key]).exists()
        assert entry["problem_file"].endswith(".hpdl")


def test_dataset_export_skips_what_does_not_translate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import pddldomains.hpdl as hpdl

    original = hpdl.translate_tasks

    def failing(tasks: Any, *args: Any, **kwargs: Any) -> Any:
        if tasks[0].collection.startswith("hddl-2.1/"):
            raise TranslationError("no")
        return original(tasks, *args, **kwargs)

    monkeypatch.setattr(hpdl, "translate_tasks", failing)
    code = main(
        [
            "dataset",
            "htn-smoke-test",
            "--collection",
            "*/transport",
            "--export",
            str(tmp_path),
            "--to",
            "hpdl",
        ]
    )
    assert code == 0
    manifest = json.loads((tmp_path / "dataset.json").read_text())
    assert sorted(e["collection"] for e in manifest["tasks"]) == [
        "ipc-2020-htn-partial-order/transport",
        "ipc-2020-htn-total-order/transport",
    ]
    assert "hddl-2.1/transport" in capsys.readouterr().err
