"""HDDL (jerárquico): lectura, clasificación, revisión y selección en los datasets."""

from pathlib import Path

import pytest
from conftest import Writer

from pddldomains.catalog import Catalog, read_collection
from pddldomains.datasets import select, wants_hierarchical
from pddldomains.features import classify, domain_uses, htn_order, problem_uses, used_requirements
from pddldomains.lint import Finding, lint_domain, lint_problem
from pddldomains.pddl import TaskNetwork, read_domain, read_problem

#: Un transporte jerárquico pequeño: entregar es llegar, cargar, llegar y descargar; llegar es
#: recursivo por la izquierda (llegar a ?l2 y conducir hasta ?l3).
DOMAIN = """(define (domain transport)
  (:requirements :typing :hierarchy :negative-preconditions :method-preconditions)
  (:types location package vehicle)
  (:predicates (road ?a ?b - location) (at ?x - vehicle ?l - location)
               (pat ?p - package ?l - location) (in ?p - package ?v - vehicle))
  (:task deliver :parameters (?p - package ?l - location))
  (:task get-to :parameters (?v - vehicle ?l - location))
  (:method m-deliver
    :parameters (?p - package ?l1 ?l2 - location ?v - vehicle)
    :task (deliver ?p ?l2)
    :ordered-subtasks (and (get-to ?v ?l1) (pick-up ?v ?l1 ?p) (get-to ?v ?l2) (drop ?v ?l2 ?p)))
  (:method m-drive
    :parameters (?v - vehicle ?l1 ?l2 - location)
    :task (get-to ?v ?l2)
    :subtasks (and (t1 (get-to ?v ?l1)) (t2 (drive ?v ?l1 ?l2)))
    :ordering (and (< t1 t2)))
  (:method m-there
    :parameters (?v - vehicle ?l - location)
    :task (get-to ?v ?l)
    :precondition (at ?v ?l)
    :subtasks ())
  (:action drive :parameters (?v - vehicle ?a ?b - location)
    :precondition (and (at ?v ?a) (road ?a ?b))
    :effect (and (not (at ?v ?a)) (at ?v ?b)))
  (:action pick-up :parameters (?v - vehicle ?l - location ?p - package)
    :precondition (and (at ?v ?l) (pat ?p ?l))
    :effect (and (not (pat ?p ?l)) (in ?p ?v)))
  (:action drop :parameters (?v - vehicle ?l - location ?p - package)
    :precondition (and (at ?v ?l) (in ?p ?v))
    :effect (and (not (in ?p ?v)) (pat ?p ?l))))"""

PROBLEM = """(define (problem p1) (:domain transport)
  (:objects a b c - location p q - package t - vehicle)
  (:htn :parameters () :subtasks (and (task0 (deliver p c)) (task1 (deliver q a)))
        :ordering (and (< task0 task1)))
  (:init (road a b) (road b a) (road b c) (road c b) (at t a) (pat p b) (pat q c)))"""


def codes(findings: list[Finding], level: str | None = None) -> set[str]:
    return {f.code for f in findings if level is None or f.level == level}


def check(write: Writer, domain: str, problem: str | None = None) -> set[str]:
    parsed, findings = lint_domain(write("domain.hddl", domain))
    if problem is not None:
        assert parsed is not None
        findings += lint_problem(write("p01.hddl", problem), parsed)
    return codes(findings, "error") | codes(findings, "warning")


# --- Lectura -------------------------------------------------------------------------------


def test_read_domain() -> None:
    domain = read_domain(DOMAIN)
    assert domain.hierarchical and not domain.issues
    assert [t.name for t in domain.tasks] == ["deliver", "get-to"]
    deliver, drive, there = domain.methods
    assert deliver.task == ["deliver", "?p", "?l2"]
    assert deliver.network.ordered and [s.name for s in deliver.network.subtasks] == [
        "get-to",
        "pick-up",
        "get-to",
        "drop",
    ]
    assert [s.id for s in drive.network.subtasks] == ["t1", "t2"]
    assert drive.network.ordering == [("t1", "t2")]
    assert there.precondition == ["at", "?v", "?l"] and there.network.subtasks == []
    assert len(domain.operators) == 3


def test_read_problem() -> None:
    problem = read_problem(PROBLEM)
    assert problem.htn is not None and problem.goal is None and not problem.issues
    assert [s.task for s in problem.htn.subtasks] == [["deliver", "p", "c"], ["deliver", "q", "a"]]
    with_parameters = read_problem(PROBLEM.replace(":parameters ()", ":parameters (?x - location)"))
    assert with_parameters.htn is not None
    assert [p.name for p in with_parameters.htn.parameters] == ["?x"]


def network(text: str) -> TaskNetwork:
    method = read_domain(
        f"(define (domain d) (:task t :parameters ()) (:method m :parameters () :task (t) {text}))"
    ).methods[0]
    return method.network


@pytest.mark.parametrize(
    ("text", "total"),
    [
        (":ordered-subtasks (and (a) (b) (c))", True),
        (":subtasks (and (x (a)) (y (b)) (z (c))) :ordering (and (< y z) (< x y))", True),
        (":subtasks (and (x (a)) (y (b)) (z (c))) :ordering (and (< x y) (< x z))", False),
        (":subtasks (and (x (a)) (y (b)))", False),
        (":subtasks (a)", True),
        (":subtasks (and (x (a)) (y (b))) :ordering (and (< x y) (< y x))", False),
    ],
)
def test_total_order(text: str, total: bool) -> None:
    assert network(text).is_total_order() is total


def test_invalid_networks() -> None:
    issues = read_domain(
        "(define (domain d) (:task t :parameters ())"
        " (:method m :parameters () :task (t) :subtasks (and (x (a))) :ordered-subtasks (and (b))"
        " :ordering (and (before x y))))"
    ).issues
    assert {i.code for i in issues} == {"invalid-network"}
    assert len(issues) == 2


# --- Clasificación --------------------------------------------------------------------------


def test_classification() -> None:
    domain, problem = read_domain(DOMAIN), read_problem(PROBLEM)
    uses = [*domain_uses(domain), *problem_uses(problem, domain)]
    used = used_requirements(uses)
    assert {":hierarchy", ":typing", ":method-preconditions"} <= used
    # m-drive ordena con :ordering, pero su orden es total, y la red inicial también.
    assert htn_order(domain, problem) == "total-order"
    reversed_order = read_problem(PROBLEM.replace("(< task0 task1)", "(< task1 task0)"))
    assert htn_order(domain, reversed_order) == "total-order"
    assert classify(used, "total-order") == ["hierarchical", "total-order"]
    assert "classical" not in classify(used)


def test_order_comes_from_methods_and_network() -> None:
    domain = read_domain(DOMAIN)
    assert htn_order(domain) == "total-order"  # todos los métodos son de orden total
    unordered = read_problem(PROBLEM.replace(":ordering (and (< task0 task1))", ""))
    assert htn_order(domain, unordered) == "partial-order"
    assert htn_order(read_domain("(define (domain d) (:predicates (p)))")) is None


# --- Revisión -------------------------------------------------------------------------------


def test_clean_hierarchical_domain(write: Writer) -> None:
    # Sin :goal no es un error en HTN, y la acción sin efectos tampoco.
    domain = DOMAIN.replace(
        "(:action drive",
        "(:action wait :parameters (?v - vehicle) :precondition (at ?v ?v))\n(:action drive",
    )
    assert check(write, DOMAIN, PROBLEM) == set()
    assert "missing-effect" not in check(write, domain)


@pytest.mark.parametrize(
    ("before", "after", "code"),
    [
        ("(get-to ?v ?l1) (pick-up", "(goto ?v ?l1) (pick-up", "undeclared-task"),
        ("(pick-up ?v ?l1 ?p)", "(pick-up ?v ?l1)", "arity"),
        (":task (get-to ?v ?l)\n", ":task (drive ?v ?l ?l)\n", "method-for-action"),
        ("(t2 (drive ?v ?l1 ?l2))", "(t1 (drive ?v ?l1 ?l2))", "repeated-subtask-id"),
        ("(< t1 t2)", "(< t1 t3)", "undeclared-subtask-id"),
        ("(and (< t1 t2))", "(and (< t1 t2) (< t2 t1))", "ordering-cycle"),
        ("(get-to ?v ?l1) (pick-up", "(get-to ?w ?l1) (pick-up", "unbound-variable"),
        (":precondition (at ?v ?l)", ":precondition (atx ?v ?l)", "undeclared-predicate"),
        (":hierarchy :negative-preconditions", ":negative-preconditions", "undeclared-requirement"),
        ("(:task get-to :parameters (?v - vehicle ?l - location))", "", "undeclared-task"),
        (
            "(:task deliver",
            "(:task get-to :parameters (?v - vehicle))\n(:task deliver",
            "repeated-declaration",
        ),
    ],
)
def test_lint_finds_hierarchical_errata(write: Writer, before: str, after: str, code: str) -> None:
    assert before in DOMAIN
    assert code in check(write, DOMAIN.replace(before, after, 1), PROBLEM)


def test_subtask_types(write: Writer) -> None:
    # Como en Ultralight Cockpit: un parámetro de un supertipo pasado a una subtarea que pide
    # el subtipo.
    domain = DOMAIN.replace(
        "(:types location package vehicle)",
        "(:types location package thing - object vehicle - thing)",
    )
    domain = domain.replace(
        "(?v - vehicle ?l1 ?l2 - location)\n    :task (get-to",
        "(?v - thing ?l1 ?l2 - location)\n    :task (get-to",
    )
    assert "incompatible-type" in check(write, domain)


@pytest.mark.parametrize(
    ("before", "after", "code"),
    [
        ("(deliver p c)", "(deliver p c d)", "arity"),
        ("(deliver p c)", "(deliver p z)", "undeclared-object"),
        ("(deliver p c)", "(deliver t c)", "incompatible-type"),
        ("(deliver p c)", "(send p c)", "undeclared-task"),
        ("(< task0 task1)", "(< task0 task9)", "undeclared-subtask-id"),
    ],
)
def test_lint_checks_the_initial_network(write: Writer, before: str, after: str, code: str) -> None:
    assert code in check(write, DOMAIN, PROBLEM.replace(before, after, 1))


def test_problems_need_a_network_or_a_goal(write: Writer) -> None:
    without = PROBLEM.split("  (:htn")[0] + "  (:init (at t a)))"
    found = check(write, DOMAIN, without)
    assert {"missing-goal", "missing-htn"} <= found


def test_multiple_supertypes(write: Writer) -> None:
    # Como en UM Translog: un tipo con dos supertipos es herencia múltiple, no una errata.
    domain = DOMAIN.replace(
        "(:types location package vehicle)",
        "(:types location package truck - vehicle truck - movable vehicle movable - object)",
    )
    parsed, findings = lint_domain(write("domain.hddl", domain))
    assert codes(findings, "warning") >= {"multiple-supertypes"}
    assert "repeated-declaration" not in codes(findings)
    repeated = domain.replace("truck - movable", "truck - vehicle")
    assert "repeated-declaration" in codes(lint_domain(write("domain.hddl", repeated))[1])


# --- Catálogo y datasets --------------------------------------------------------------------


def test_hddl_collections(tmp_path: Path) -> None:
    (tmp_path / "domain.hddl").write_text(DOMAIN, encoding="utf-8")
    (tmp_path / "p01.hddl").write_text(PROBLEM, encoding="utf-8")
    collection = read_collection(tmp_path, "test/transport")
    assert collection.suffix == ".hddl"
    assert [t.name for t in collection.tasks] == ["p01"]
    assert collection.tasks[0].domain == tmp_path / "domain.hddl"
    assert collection.task("p01.hddl").name == "p01"


def test_catalog_hierarchical_collections(catalog: Catalog) -> None:
    transport = catalog.find("ipc-2020-htn-total-order/transport")
    assert transport.suffix == ".hddl" and len(transport.tasks) == 20
    monroe = catalog.find("ipc-2020-htn-partial-order/monroe-fully-observable")
    assert len(monroe.domain_files()) == 20  # un dominio por problema


@pytest.mark.parametrize(
    ("selection", "wanted"),
    [
        ({}, False),
        ({"types": ["temporal"]}, False),
        ({"types": ["hierarchical"]}, True),
        ({"types": ["partial-order"]}, True),
        ({"requirements": [":hierarchy"]}, True),
        ({"collections": ["ipc-2020-htn-*/*"]}, True),
        ({"hierarchical": True}, True),
        ({"types": ["hierarchical"], "hierarchical": False}, False),
    ],
)
def test_wants_hierarchical(selection: dict[str, object], wanted: bool) -> None:
    assert wants_hierarchical(selection) is wanted


def test_selections_leave_hierarchical_problems_out(catalog: Catalog) -> None:
    def collections(**filters: object) -> set[str]:
        return {t.collection for t in select(catalog, **filters)}

    smallest = collections(per_collection=1)
    assert not any("htn" in c or c.startswith("hddl") for c in smallest)
    hierarchical = collections(types=["hierarchical"], per_collection=1)
    assert len(hierarchical) == 40 and all("htn" in c or c.startswith("hddl") for c in hierarchical)
    assert collections(per_collection=1, hierarchical=True) == smallest | hierarchical
