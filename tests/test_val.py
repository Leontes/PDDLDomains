"""VAL: lectura del veredicto y validación de los planes de referencia."""

from pathlib import Path

import pytest

from pddldomains.catalog import Catalog
from pddldomains.val import (
    find_tool,
    is_hierarchical,
    parse_check,
    parse_htn_output,
    parse_output,
    validate,
    verify_internal,
)

requires_val = pytest.mark.skipif(find_tool("Validate") is None, reason="VAL no está compilado")


def test_parse_valid() -> None:
    result = parse_output(
        "Checking plan: p.plan\nPlan executed successfully\nPlan valid\nFinal value: 12\n", 0
    )
    assert result.verdict == "valid" and result.value == 12


def test_parse_bad_plan_file_is_an_error_not_invalid() -> None:
    # VAL sale con 0 cuando no puede leer el plan (también si no existe).
    assert parse_output("Bad plan file!\n", 0).verdict == "error"


def test_parse_invalid() -> None:
    output = "Plan failed because of unsatisfied precondition\nGoal not satisfied\nPlan invalid\n"
    result = parse_output(output, 1)
    assert result.verdict == "invalid"
    assert result.message.startswith("Goal not satisfied")


def test_parse_crashes() -> None:
    assert parse_output("", 139).verdict == "error"
    assert (
        parse_output("terminate called after throwing an instance of 'std::bad_alloc'", 255).verdict
        == "error"
    )


@requires_val
def test_reference_plans_are_valid(catalog: Catalog) -> None:
    tasks = [t for c in catalog for t in c.tasks if t.plan is not None]
    assert len(tasks) >= 100
    for task in tasks[::10]:  # una muestra: todos tardarían demasiado
        assert task.plan is not None
        result = validate(task.domain, task.problem, task.plan)
        assert result.valid, f"{task.id}: {result.message}"


@requires_val
def test_truncated_plan_is_invalid(catalog: Catalog, tmp_path: Path) -> None:
    task = catalog.find_task("ipc-2023-classical/folding/p01")
    assert task.plan is not None
    truncated = tmp_path / "p01.plan"
    truncated.write_text("".join(task.plan.read_text().splitlines(keepends=True)[:2]))
    assert validate(task.domain, task.problem, truncated).verdict == "invalid"
    assert validate(task.domain, task.problem, tmp_path / "no-existe.plan").verdict == "error"


@pytest.mark.skipif(find_tool("Parser") is None, reason="VAL no está compilado")
def test_parser(catalog: Catalog) -> None:
    task = catalog.find_task("ipc-1998/gripper-round-1-strips/p01")
    result = parse_check(task.domain, task.problem)
    assert result.ok and result.errors == 0


requires_panda = pytest.mark.skipif(
    find_tool("pandaPIparser") is None, reason="pandaPIparser no está compilado"
)


def test_parse_htn_output() -> None:
    valid = "Plan is executable: \x1b[32mtrue\x1b[0m\nPlan verification result: true\n"
    assert parse_htn_output(valid.replace("\x1b[32m", "").replace("\x1b[0m", ""), 0).valid
    # La salida real de un plan con las subtareas de un método en otro orden (resumida).
    invalid = (
        "pandaPIparser is configured as follows\n  Lenient mode: false\n"
        "  Ignore given order: false\nParsing domain.hddl\n\nChecking the given plan ...\n"
        "IDs of subtasks used in the plan exist: true\n"
        "Task with id=24 has no matchings for its subtasks.\n"
        "Task with id=26 has no matchings for its subtasks.\n"
        "Methods can be instantiated: false\nPlan is executable: unknown\n"
        "Order induced by methods is present in plan: false\nPlan verification result: false\n"
    )
    result = parse_htn_output(invalid, 1)
    assert result.verdict == "invalid" and result.tool == "pandaPIparser"
    assert result.message == (
        "Methods can be instantiated; Order induced by methods is present in plan "
        "(Task with id=24 has no matchings for its subtasks. …)"
    )
    assert parse_htn_output("Segmentation fault", 139).verdict == "error"


def hierarchical_task(catalog: Catalog, tmp_path: Path) -> tuple[Path, Path, Path]:
    task = catalog.find_task("ipc-2020-htn-total-order/transport/p01")
    plan = tmp_path / "p01.plan"
    plan.write_text(
        "==>\n0 noop truck_0 city_loc_2\nroot 1\n"
        "1 get_to truck_0 city_loc_2 -> m_i_am_there_ordering_0 0\n<==\n",
        encoding="utf-8",
    )
    return task.domain, task.problem, plan


def test_verify_internal(catalog: Catalog, tmp_path: Path) -> None:
    domain, problem, plan = hierarchical_task(catalog, tmp_path)
    assert is_hierarchical(domain)
    # El plan es correcto, pero no es una solución: root no da la red inicial del problema.
    result = verify_internal(domain, problem, plan)
    assert result.verdict == "invalid" and result.tool == "internal"
    assert "root" in result.message
    flat = tmp_path / "flat.plan"
    flat.write_text("(noop truck_0 city_loc_2)\n", encoding="utf-8")
    assert verify_internal(domain, problem, flat).verdict == "error"


def test_validate_uses_a_hierarchical_validator(catalog: Catalog, tmp_path: Path) -> None:
    domain, problem, plan = hierarchical_task(catalog, tmp_path)
    expected = "internal" if find_tool("pandaPIparser") is None else "pandaPIparser"
    assert validate(domain, problem, plan).tool == expected


@requires_panda
def test_panda_parser(catalog: Catalog) -> None:
    task = catalog.find_task("ipc-2020-htn-total-order/transport/p01")
    assert parse_check(task.domain, task.problem).ok
