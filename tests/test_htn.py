"""Descomposición HTN: buscar planes jerárquicos, escribirlos, leerlos y verificarlos."""

import random

import pytest
from test_hddl import DOMAIN, PROBLEM

from pddldomains.htn import Decomposer, HTNPlan, PlanFormatError, _linearize, read_plan
from pddldomains.pddl import read_domain, read_problem


def decomposer(problem: str = PROBLEM, domain: str = DOMAIN) -> Decomposer:
    return Decomposer(read_domain(domain), read_problem(problem))


def solve(engine: Decomposer, seed: int = 1) -> HTNPlan:
    assert engine.problem.htn is not None
    plan = engine.solve_network(
        engine.problem.htn, engine.initial_state(), random.Random(seed), goal=engine.problem.goal
    )
    assert plan is not None
    return plan


@pytest.mark.parametrize("seed", range(5))
def test_solve_and_verify(seed: int) -> None:
    engine = decomposer()
    plan = solve(engine, seed)
    names = [task[0] for _id, task in plan.actions]
    assert names.count("pick-up") == 2 and names.count("drop") == 2
    assert ("pat", "p", "c") in plan.final.atoms and ("pat", "q", "a") in plan.final.atoms
    assert engine.verify(plan) == []
    # El texto, en el formato de las IPC, se lee igual y sigue siendo válido.
    text = plan.text()
    assert text.startswith("==>\n0 ") and text.endswith("<==\n")
    assert engine.verify(read_plan(text)) == []


def test_left_recursion_is_cut() -> None:
    # get-to es recursivo por la izquierda: sin cortar los ciclos, la búsqueda no acabaría.
    engine = decomposer()
    plan = engine.solve([("get-to", "t", "c")], engine.initial_state(), random.Random(3))
    assert plan is not None and [t[0] for _i, t in plan.actions] == ["drive", "drive"]


def test_unsolvable() -> None:
    engine = decomposer(PROBLEM.replace("(road b c) (road c b) ", ""))
    plan = engine.solve(
        [("deliver", "p", "c")], engine.initial_state(), random.Random(1), budget=5000
    )
    assert plan is None


def test_goal_is_checked() -> None:
    engine = decomposer(PROBLEM.replace("(:init", "(:goal (pat p a))\n  (:init"))
    assert engine.problem.htn is not None
    plan = engine.solve_network(
        engine.problem.htn,
        engine.initial_state(),
        random.Random(1),
        goal=engine.problem.goal,
        budget=5000,
    )
    assert plan is None  # la red deja p en c


def test_network_parameters_are_bound_during_search() -> None:
    problem = PROBLEM.replace(":parameters ()", ":parameters (?to - location)").replace(
        "(deliver p c)", "(deliver p ?to)"
    )
    engine = decomposer(problem.replace("(:init", "(:goal (pat p c))\n  (:init"))
    plan = solve(engine)
    assert ("pat", "p", "c") in plan.final.atoms and engine.verify(plan) == []


def test_linearize_respects_the_ordering() -> None:
    rng = random.Random(4)
    for _attempt in range(20):
        order = _linearize(4, [(0, 2), (2, 3), (1, 3)], False, rng)
        assert sorted(order) == [0, 1, 2, 3]
        assert order.index(0) < order.index(2) < order.index(3) and order.index(1) < order.index(3)
    assert _linearize(3, [], True, rng) == [0, 1, 2]


def mutate(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def test_verify_finds_broken_plans() -> None:
    engine = decomposer()
    text = solve(engine, 0).text()
    lines = text.splitlines()
    actions = [
        line for line in lines[1:] if "->" not in line and not line.startswith(("root", "<"))
    ]
    deliver = next(line for line in lines if " deliver p c ->" in line)
    subtasks = deliver.split(" -> ")[1].split()[1:]
    broken = {
        "dos acciones intercambiadas": mutate(
            text, f"{actions[0]}\n{actions[1]}", f"{actions[1]}\n{actions[0]}"
        )
        if len(actions) > 1
        else None,
        "una acción menos": "\n".join(line for line in lines if line != actions[-1]),
        "método que no existe": mutate(text, " -> m-deliver ", " -> m-send "),
        "subtareas en otro orden": mutate(
            text, " ".join(subtasks), " ".join([subtasks[1], subtasks[0], *subtasks[2:]])
        ),
        "otra tarea": mutate(text, " deliver p c ->", " deliver q c ->"),
        "sin root": "\n".join("root" if line.startswith("root") else line for line in lines),
    }
    for name, plan in broken.items():
        if plan is not None:
            assert engine.verify(read_plan(plan)), name


def test_verify_checks_method_preconditions() -> None:
    # m-there exige que el vehículo ya esté allí.
    engine = decomposer()
    plan = read_plan("==>\n0 drive t a b\nroot 1\n1 get-to t b -> m-there 0\n<==\n")
    problems = engine.verify(plan)
    assert problems and any("m-there" in p for p in problems)


def test_read_plan_errors() -> None:
    with pytest.raises(PlanFormatError):
        read_plan("(drive t a b)\n")
    with pytest.raises(PlanFormatError):
        read_plan("==>\nx drive t a b\n<==\n")
