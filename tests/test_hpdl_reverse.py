"""HPDL → HDDL (fase 2): el lector de HPDL (:mod:`pddldomains.hpdl.reader`) y la traducción
(:mod:`pddldomains.hpdl.to_hddl`, reglas H1–H10).

``datos/hpdl/casos/`` son casos pequeños de HPDL, uno por cada duda sobre la semántica de
SIADEX, que se comprobaron ejecutándolo. Se usan para probar el lector y la traducción.
"""

import json
from collections import Counter
from pathlib import Path

import pytest

from pddldomains.catalog import Catalog, Task
from pddldomains.cli import main
from pddldomains.hpdl import (
    MAP_FILE,
    HDDLMap,
    HPDLError,
    TranslationError,
    hddl_plan_to_hpdl,
    read_hpdl_domain,
    read_hpdl_problem,
    translate_hpdl_domain,
    translate_hpdl_files,
    translate_hpdl_problem,
    translate_tasks,
)
from pddldomains.hpdl.reader import Bracket, Code, Text, parse, tokens
from pddldomains.pddl import TaskNetwork, read_domain, read_problem, read_text
from pddldomains.val import find_tool, parse_check

CASES = Path(__file__).resolve().parent / "datos" / "hpdl" / "casos"

requires_panda = pytest.mark.skipif(
    find_tool("pandaPIparser") is None, reason="pandaPIparser no está compilado"
)


# --- El lector ------------------------------------------------------------------------------


def test_tokens() -> None:
    text = """(:task t [ (a) ] {return {"}": 1}["}"]  # }
} "un texto" ; comentario
!(b) (!= ?x ?y) (:!inline () ()) <(c)>)"""
    found = [token for token, _offset in tokens(text)]
    assert found[:6] == ["(", ":task", "t", "[", "(", "a"]
    code = next(t for t in found if isinstance(t, Code))
    assert code == 'return {"}": 1}["}"]  # }\n'
    assert Text("un texto") in found and all("comentario" not in t for t in found)
    assert found[found.index("!") + 1] == "("
    assert "!=" in found and ":!inline" in found
    assert found[-6:-1] == ["<", "(", "c", ")", ">"]


def test_tree() -> None:
    tree = parse('(a [b (c)] {x} "y")')
    node = tree[0]
    assert isinstance(node[1], Bracket) and node[1][0] == "b"
    assert isinstance(node[2], Code) and isinstance(node[3], Text)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("(a {b", "llaves sin cerrar|unclosed"),
        ("(a [b)", "does not close|no cierra"),
        ("(a\n(b", "line 2"),
        ('(a "b', "unclosed string"),
    ],
)
def test_syntax_errors(text: str, message: str) -> None:
    with pytest.raises(HPDLError, match=message):
        parse(text)


def case_files() -> list[Path]:
    return sorted(CASES.rglob("*.hpdl"))


@pytest.mark.parametrize("path", case_files(), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_reads_every_case(path: Path) -> None:
    text = read_text(path)
    if path.parent.name == "c21-action-duracion" and path.name == "domain.hpdl":
        # SIADEX tampoco admite :duration en una :action.
        with pytest.raises(HPDLError, match=":duration"):
            read_hpdl_domain(text)
        return
    if path.name.startswith("domain"):
        read_hpdl_domain(text)
    else:
        read_hpdl_problem(text)


def test_network_trees() -> None:
    problem = read_hpdl_problem(read_text(CASES / "c06-restriccion-varias" / "problem5.hpdl"))
    assert problem.tasks_goal is not None
    assert problem.tasks_goal.kind == "parallel"
    assert [str(c[0]) for c in problem.tasks_goal.constraints] == ["="]
    permutation = read_hpdl_problem(read_text(CASES / "c03-intercalado" / "problem3.hpdl"))
    assert permutation.tasks_goal is not None and permutation.tasks_goal.kind == "permutation"
    domain = read_hpdl_domain(read_text(CASES / "c05b-inmediata-sin-tiempo" / "domain.hpdl"))
    network = domain.tasks[0].methods[0].network
    assert network.kind == "sequence"
    assert [leaf.immediate for leaf in network.leaves()] == [False, True]
    cut = read_hpdl_domain(read_text(CASES / "c11-corte-metodos" / "domain.hpdl"))
    assert [t.cut for t in cut.tasks] == [True, False]


def test_python_and_customization_are_read() -> None:
    domain = read_hpdl_domain(read_text(CASES / "c15-python" / "domain.hpdl"))
    assert domain.pyinit is not None and "K = 7" in domain.pyinit
    doble = next(f for f in domain.functions if f.name == "doble")
    assert doble.code is not None and "return ?n * 2" in doble.code
    problem = read_hpdl_problem(read_text(CASES / "c18-periodicos" / "problem1.hpdl"))
    assert problem.customization and "every" in [str(w) for w in problem.init[0]]


# --- Reglas H1–H10 --------------------------------------------------------------------------

DOMAIN = """(define (domain d)
  (:requirements :typing :htn-expansion :negative-preconditions :fluents)
  (:types lugar cosa - object caja - cosa)
  (:constants base - lugar)
  (:predicates (en ?c - cosa ?l - lugar) (libre ?l - lugar) (hecho))
  (:action mover :parameters (?c - cosa ?a ?b - lugar)
    :precondition (en ?c ?a) :effect (and (not (en ?c ?a)) (en ?c ?b)))
  (:action marcar :parameters () :precondition () :effect (hecho))
  (:task llevar :parameters (?c - cosa ?l - lugar)
    (:method directo
      :precondition (and (en ?c ?o) (libre ?l))
      :tasks ((mover ?c ?o ?l)))
    (:method caja
      :precondition (en ?c - caja ?o)
      :tasks ([ (mover ?c ?o base) (marcar) ] (mover ?c base ?l))))
)"""

PROBLEM = """(define (problem p) (:domain d)
  (:objects a b - lugar x - caja)
  (:init (en x a) (libre b))
  (:tasks-goal :tasks ((llevar x ?l) (:inline (en x ?l) ()))))"""


def method(text: str, name: str) -> str:
    start = text.index(f"(:method {name}\n")
    return text[start : text.index("\n  )", start)]


@pytest.fixture(scope="module")
def translated() -> tuple[str, str, HDDLMap]:
    domain, mapping = translate_hpdl_domain(DOMAIN, problems={"p": PROBLEM})
    return domain, translate_hpdl_problem(PROBLEM, DOMAIN, mapping, name="p"), mapping


def test_h1_methods(translated: tuple[str, str, HDDLMap]) -> None:
    domain, _problem, mapping = translated
    direct = method(domain, "llevar__directo")
    # Los parámetros de la tarea y las variables libres, con el tipo de su predicado.
    assert ":parameters (?c - cosa ?l - lugar ?o - lugar)" in direct
    assert ":task (llevar ?c ?l)" in direct
    # La anotación ?c - caja estrecha el parámetro de la tarea (y no queda en la fórmula).
    box = method(domain, "llevar__caja")
    assert ":parameters (?c - caja ?l - lugar ?o - lugar)" in box
    assert ":precondition (en ?c ?o)" in box
    assert mapping.methods["llevar__directo"] == ["llevar", "directo"]


def test_h2_networks(translated: tuple[str, str, HDDLMap]) -> None:
    domain, _problem, mapping = translated
    assert ":ordered-subtasks (and (mover ?c ?o ?l))" in method(domain, "llevar__directo")
    box = method(domain, "llevar__caja")
    assert (
        ":subtasks (and (task0 (mover ?c ?o base)) (task1 (marcar)) (task2 (mover ?c base ?l)))"
        in box
    )
    assert ":ordering (and (< task0 task2) (< task1 task2))" in box
    assert any("[ ]" in warning for warning in mapping.warnings)


def test_h2_immediate_and_constraints() -> None:
    immediate = DOMAIN.replace("((mover ?c ?o ?l))", "((marcar) !(mover ?c ?o ?l))")
    _text, mapping = translate_hpdl_domain(immediate)
    assert any("'! t'" in warning for warning in mapping.warnings)
    timed = DOMAIN.replace("((mover ?c ?o ?l))", "((= ?start 5) (mover ?c ?o ?l))")
    with pytest.raises(TranslationError, match="HDDL 2.1"):
        translate_hpdl_domain(timed)


def test_h3_inlines(translated: tuple[str, str, HDDLMap]) -> None:
    domain, problem, mapping = translated
    # La inline de la red objetivo: sus variables y los objetos del problema, como parámetros.
    assert "(:action hddl_inline_1\n    :parameters (?l - lugar ?x - caja)" in domain
    assert ":precondition (en ?x ?l)" in domain
    assert ":ordered-subtasks (and (llevar x ?l) (hddl_inline_1 ?l x))" in problem
    assert mapping.inline_actions == ["hddl_inline_1"]
    cut = DOMAIN.replace(
        "((mover ?c ?o ?l))", "((:!inline (libre ?o) (hecho)) (:inline () ()) (mover ?c ?o ?l))"
    )
    text, _mapping = translate_hpdl_domain(cut)
    inline = "(:action hddl_inline_1\n    :parameters (?o - lugar)\n"
    assert inline + "    :effect (when (libre ?o) (hecho))" in text
    assert "hddl_inline_2" not in text  # la inline vacía se quita


def test_h3_plan_back() -> None:
    mapping = HDDLMap(methods={"t__m": ["t", "m"]}, inline_actions=["hddl_inline_1"])
    plan = "==>\n0 a x\n1 hddl_inline_1 x\nroot 2\n2 t x -> t__m 0 1\n<==\n"
    back = hddl_plan_to_hpdl(plan, mapping)
    assert back.text() == "==>\n0 a x\nroot 1\n1 t x -> m 0\n<==\n"


def test_h4_search_control() -> None:
    controlled = (
        DOMAIN.replace(
            ":precondition (and (en ?c ?o) (libre ?l))",
            ':precondition (:sortby ?o :asc (and (! (en ?c ?o)) (:print "hola") (libre ?l)))',
        )
        .replace("(:method directo", "(! (:method directo")
        .replace("(:method caja", ") (:method caja")
    )
    text, mapping = translate_hpdl_domain(controlled)
    assert ":precondition (and\n      (en ?c ?o)\n      (libre ?l)\n    )" in method(
        text, "llevar__directo"
    )
    for construct in ("(! φ)", ":sortby", ":print", "(! …)"):
        assert any(construct in warning for warning in mapping.warnings), construct


FLUENTS = """(define (domain f)
  (:requirements :typing :htn-expansion :fluents)
  (:types persona lugar)
  (:predicates (visto ?l - lugar))
  (:functions (posicion ?p - persona) - lugar (edad ?p - persona))
  (:action mover :parameters (?p - persona ?l - lugar) :precondition (> (edad ?p) 3)
    :effect (assign (posicion ?p) ?l))
  (:action ver :parameters (?l - lugar) :precondition () :effect (visto ?l))
  (:task mirar :parameters (?p - persona)
    (:method m :precondition (bind ?o (posicion ?p)) :tasks ((ver ?o)))
    (:method n :precondition (= ?o (posicion ?p)) :tasks ((ver ?o)))))"""


def test_h5_object_fluents() -> None:
    text, mapping = translate_hpdl_domain(FLUENTS)
    assert "(posicion ?p - persona ?value - lugar)" in text
    assert "(edad ?p - persona) - number" in text
    assert ":precondition (posicion ?p ?o)" in method(text, "mirar__m")
    assert ":precondition (posicion ?p ?o)" in method(text, "mirar__n")
    assert (
        "(forall (?hddl_old - lugar) (when (posicion ?p ?hddl_old) (not (posicion ?p ?hddl_old))))"
        in text
    )
    assert "(posicion ?p ?l)" in text and ":precondition (> (edad ?p) 3)" in text
    assert mapping.fluents == ["posicion"]
    numeric = FLUENTS.replace("(bind ?o (posicion ?p))", "(bind ?o (edad ?p))")
    with pytest.raises(TranslationError, match="HDDL 2.1"):
        translate_hpdl_domain(numeric)


@pytest.mark.parametrize("case", ["c15-python", "c15b-python-derivados", "c20-sobrecarga"])
def test_h6_python(case: str) -> None:
    with pytest.raises(TranslationError, match="Python|PyInit"):
        translate_hpdl_domain(read_text(CASES / case / "domain.hpdl"))


def test_h7_maintain() -> None:
    text, mapping = translate_hpdl_domain(read_text(CASES / "c07-maintain" / "domain.hpdl"))
    assert ":effect (and\n      (m)\n      (hddl_protected_m)\n    )" in text
    assert ":effect (not (hddl_protected_m))" in text
    assert ":precondition (not (hddl_protected_m))\n    :effect (not (m))" in text
    assert mapping.auxiliary_predicates == ["hddl_protected_m"]


def test_h8_durative_actions() -> None:
    text, _mapping = translate_hpdl_domain(read_text(CASES / "c05-inmediata" / "domain.hpdl"))
    assert "(:durative-action b" in text and "(at start (abierto))" in text
    assert ":durative-actions" in text.splitlines()[1]


def test_h8_what_hddl_cannot_write() -> None:
    # (= ?start 10) en la red objetivo.
    domain = read_text(CASES / "c06-restriccion-varias" / "domain.hpdl")
    problem = read_text(CASES / "c06-restriccion-varias" / "problem1.hpdl")
    with pytest.raises(TranslationError, match="HDDL 2.1"):
        translate_hpdl_files(("domain.hpdl", domain), [("problem1", problem)])
    # Una ventana periódica.
    domain = read_text(CASES / "c18-periodicos" / "domain.hpdl")
    periodic = """(define (problem p) (:domain periodicos) (:objects)
      (:init (between 10 and 20 and every 5 (abierto))) (:tasks-goal :tasks ((usar))))"""
    with pytest.raises(TranslationError, match="periodic"):
        translate_hpdl_files(("domain.hpdl", domain), [("p", periodic)])
    # Una unidad de tiempo.
    unit = periodic.replace("(:objects)", "(:customization (= :time-unit :hours)) (:objects)")
    with pytest.raises(TranslationError, match="time-unit"):
        translate_hpdl_files(("domain.hpdl", domain), [("p", unit)])


def test_h8_timed_literals() -> None:
    windows = "(between 10 and 20 (libre b)) (between 0 and 5 (libre a))"
    problem = PROBLEM.replace("(libre b)", windows)
    domain, mapping = translate_hpdl_domain(DOMAIN, problems={"p": problem})
    text = translate_hpdl_problem(problem, DOMAIN, mapping, name="p")
    assert "(at 10 (libre b))" in text and "(at 20 (not (libre b)))" in text
    assert "    (libre a)\n" in text and "(at 5 (not (libre a)))" in text
    assert ":timed-initial-literals" in domain.splitlines()[1]


def test_h9_problem(translated: tuple[str, str, HDDLMap]) -> None:
    problem = translated[1]
    assert "(:objects\n    a - lugar\n    b - lugar\n    x - caja\n  )" in problem
    # La variable de la red, con el tipo de la subtarea.
    assert "(:htn\n    :parameters (?l - lugar)" in problem
    assert "(:init\n    (en x a)\n    (libre b)\n  )" in problem
    goal = read_text(CASES / "c23-goal-plano" / "problem1.hpdl")
    domain = read_text(CASES / "c23-goal-plano" / "domain.hpdl")
    _text, mapping = translate_hpdl_domain(domain, problems=[goal])
    assert "(:goal" in translate_hpdl_problem(goal, domain, mapping)


def test_h10_requirements(translated: tuple[str, str, HDDLMap]) -> None:
    requirements = translated[0].splitlines()[1]
    assert ":hierarchy" in requirements and ":htn-expansion" not in requirements
    assert ":fluents" not in requirements and ":method-preconditions" in requirements
    unknown = DOMAIN.replace(":fluents", ":tiempo-real")
    with pytest.raises(TranslationError, match="tiempo-real"):
        translate_hpdl_domain(unknown)


def test_derived_predicates_are_inlined() -> None:
    text, _mapping = translate_hpdl_domain(
        read_text(CASES / "c14b-derivados-negacion" / "domain.hpdl")
    )
    assert ":derived" not in text
    assert ":precondition (forall (?y - nodo) (not (enlace ?x ?y)))" in text
    with pytest.raises(TranslationError, match="recursive|recursivo"):
        translate_hpdl_domain(read_text(CASES / "c14-derivados" / "domain.hpdl"))


def test_names() -> None:
    # SIADEX no distingue mayúsculas en ASCII: se escribe la grafía de la declaración.
    mixed = DOMAIN.replace("(:action marcar", "(:ACTION Marcar").replace("(marcar)", "(MARCAR)")
    text, _mapping = translate_hpdl_domain(mixed)
    assert "(:action Marcar" in text and "(task1 (Marcar))" in text
    with pytest.raises(TranslationError, match="Léxico"):
        translate_hpdl_domain(read_text(CASES / "c24-lexico" / "domain.hpdl"))


# --- Ida y vuelta: HDDL → HPDL → HDDL -------------------------------------------------------


def shape(
    network: TaskNetwork, auxiliary: bool = False
) -> tuple[Counter[str], Counter[tuple[str, str]]]:
    """Las subtareas (por nombre) y los pares de su orden (cierre transitivo), sin las acciones
    de las inlines."""
    every = network.subtasks
    position = {s.id: i for i, s in enumerate(every)}
    size = len(every)
    closure: list[set[int]] = [set() for _i in range(size)]
    if network.ordered:
        closure = [set(range(i + 1, size)) for i in range(size)]
    for a, b in network.ordering:
        closure[position[a]].add(position[b])
    for k in range(size):
        for i in range(size):
            if k in closure[i]:
                closure[i] |= closure[k]
    keep = [i for i, s in enumerate(every) if not (auxiliary and s.name.startswith("hddl_inline_"))]
    names = {i: every[i].name.lower() for i in keep}
    pairs = Counter((names[i], names[j]) for i in keep for j in closure[i] if j in names)
    return Counter(names.values()), pairs


@pytest.fixture(scope="module")
def round_trips(catalog: Catalog) -> dict[str, list[tuple[Path, str, Path, str]]]:
    """Por colección: (dominio original, dominio de ida y vuelta, problema, su ida y vuelta)."""
    result: dict[str, list[tuple[Path, str, Path, str]]] = {}
    for identifier in sorted(c for c in catalog.collections if "-htn-" in c):
        collection = catalog.find(identifier)
        by_domain: dict[Path, list[Task]] = {}
        for task in collection.tasks:
            by_domain.setdefault(task.domain, []).append(task)
        entries = []
        for domain_path, tasks in sorted(by_domain.items()):
            first = tasks[0]
            hpdl = translate_tasks([first], collection=identifier)
            domain_name = domain_path.with_suffix(".hpdl").name
            back = translate_hpdl_files(
                (domain_name, hpdl.files[domain_name]),
                [(first.name, hpdl.files[f"{first.name}.hpdl"])],
            )
            hddl_domain = domain_path.with_suffix(".hddl").name
            entries.append(
                (
                    domain_path,
                    back.files[hddl_domain],
                    first.problem,
                    back.files[f"{first.name}.hddl"],
                )
            )
        result[identifier] = entries
    return result


def test_round_trip_keeps_the_model(
    round_trips: dict[str, list[tuple[Path, str, Path, str]]],
) -> None:
    assert len(round_trips) == 38
    for identifier, entries in round_trips.items():
        for original_path, text, _problem, _back in entries:
            original = read_domain(read_text(original_path))
            again = read_domain(text)
            assert {t.name.lower() for t in original.tasks} == {
                t.name.lower() for t in again.tasks if not t.name.startswith("hddl_root_")
            }, identifier
            methods = {m.name.lower(): m for m in again.methods}
            for m in original.methods:
                assert m.task is not None
                name = f"{m.task[0]}__{m.name}".lower()
                assert name in methods, f"{identifier}: {name}"
                again_task = methods[name].task
                assert again_task is not None and again_task[0] == m.task[0]
                assert shape(m.network) == shape(methods[name].network, auxiliary=True), name
            extra = {n for n in methods if not n.startswith("hddl_root_")} - {
                f"{m.task[0]}__{m.name}".lower() for m in original.methods if m.task is not None
            }
            assert not extra, identifier


def test_round_trip_keeps_initial_networks(
    round_trips: dict[str, list[tuple[Path, str, Path, str]]],
) -> None:
    for identifier, entries in round_trips.items():
        for _domain, _text, problem_path, back in entries:
            original = read_problem(read_text(problem_path))
            again = read_problem(back)
            if original.htn is None or original.htn.parameters:
                continue  # con variables, la red pasa a una tarea raíz (T9)
            assert again.htn is not None
            assert shape(original.htn) == shape(again.htn, auxiliary=True), identifier


@requires_panda
def test_pandapiparser_reads_the_round_trips(
    round_trips: dict[str, list[tuple[Path, str, Path, str]]], tmp_path: Path
) -> None:
    for identifier, entries in round_trips.items():
        domain_text, problem_text = entries[0][1], entries[0][3]
        directory = tmp_path / identifier.replace("/", "__")
        directory.mkdir()
        (directory / "domain.hddl").write_text(domain_text)
        (directory / "p.hddl").write_text(problem_text)
        result = parse_check(directory / "domain.hddl", directory / "p.hddl")
        assert result.ok, f"{identifier}: {[m.text for m in result.messages]}"


TRANSLATABLE = [
    "c01-orden-corchetes", "c02-vuelta-atras-orden", "c03-intercalado", "c03b-intercalado-libre",
    "c05b-inmediata-sin-tiempo", "c07-maintain", "c08-inline-corte", "c09-inline-ligaduras",
    "c11-corte-metodos", "c12-random-semilla1", "c14b-derivados-negacion", "c14c-not-exists",
    "c23-goal-plano", "c26-traduccion",
]  # fmt: skip


@pytest.mark.parametrize("case", TRANSLATABLE)
def test_cases_translate(case: str, tmp_path: Path) -> None:
    directory = CASES / case
    problems = sorted(directory.glob("problem*.hpdl"))
    result = translate_hpdl_files(
        ("domain.hpdl", read_text(directory / "domain.hpdl")),
        [(p.stem, read_text(p)) for p in problems],
    )
    for name, text in result.files.items():
        (tmp_path / name).write_text(text)
        (read_domain if name == "domain.hddl" else read_problem)(text)
    if find_tool("pandaPIparser") is not None:
        for problem in problems:
            check = parse_check(tmp_path / "domain.hddl", tmp_path / f"{problem.stem}.hddl")
            assert check.ok, f"{problem.name}: {[m.text for m in check.messages]}"


# --- CLI ------------------------------------------------------------------------------------


def test_cli_translate_to_hddl(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case = CASES / "c26-traduccion"
    arguments = [
        "translate",
        "--to",
        "hddl",
        str(case / "domain.hpdl"),
        str(case / "problem1.hpdl"),
    ]
    assert main([*arguments, "-o", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["domain.hddl", "problem1.hddl", MAP_FILE]
    mapping = json.loads((tmp_path / MAP_FILE).read_text())
    assert mapping["from"] == "hpdl" and mapping["auxiliary"]["actions"] == ["hddl_inline_1"]
    plan = tmp_path / "plan.txt"
    plan.write_text("==>\n0 hacer a\n1 hddl_inline_1 a\nroot 2 1\n2 T a -> T__m 0\n<==\n")
    capsys.readouterr()
    arguments = [
        "translate",
        "plan",
        "--from",
        "hddl",
        str(plan),
        "--map",
        str(tmp_path / MAP_FILE),
    ]
    assert main(arguments) == 0
    assert capsys.readouterr().out == "==>\n0 hacer a\nroot 1\n1 t a -> m 0\n<==\n"
    assert main(["translate", "plan", "--from", "hddl", str(plan)]) == 2  # falta el mapa
    error = [
        "translate",
        "--to",
        "hddl",
        str(CASES / "c15-python" / "domain.hpdl"),
        "-o",
        str(tmp_path / "x"),
    ]
    assert main(error) == 2
