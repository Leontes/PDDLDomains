"""Los requisitos de HPDL: qué construcción necesita qué requisito.

HPDL tiene sus propios requisitos (manual de HTN-PDDL 1.1), con nombres distintos de los de
PDDL en lo numérico (``:fluents``) y dos nuevos, ``:metatags`` y ``:htn-expansion``. Como en
PDDL, toda construcción usada tiene que tener su requisito declarado:

* la sección ``:types``, una lista con tipos o una variable con tipo en un literal →
  ``:typing``;
* ``(not <átomo>)`` (también de ``=`` o de una comparación) → ``:negative-preconditions``;
* ``(not <fórmula compuesta>)``, ``or`` e ``imply`` → ``:disjunctive-preconditions``;
* ``exists`` → ``:existential-preconditions``; ``forall`` en una fórmula →
  ``:universal-preconditions``;
* ``=``, ``!=`` y ``<>`` entre objetos → ``:equality``;
* ``forall`` y ``when`` en un efecto → ``:conditional-effects``;
* las funciones, las comparaciones numéricas, los efectos numéricos, los valores iniciales y
  ``bind`` de un número → ``:fluents``;
* las acciones durativas → ``:durative-actions``;
* ``:derived`` → ``:derived-predicates``;
* los literales temporizados del estado inicial (``at`` y ``between``) →
  ``:timed-initial-literals``;
* ``:meta`` → ``:metatags``;
* las tareas compuestas y la red objetivo → ``:htn-expansion``.

``:strips`` se supone siempre. ``:adl`` implica ``:strips``, ``:typing``,
``:negative-preconditions``, ``:disjunctive-preconditions``, ``:equality``,
``:quantified-preconditions`` y ``:conditional-effects``; ``:quantified-preconditions``
implica ``:existential-preconditions`` y ``:universal-preconditions``; y, a diferencia de PDDL,
``:durative-actions`` implica ``:fluents``.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from pddldomains.hpdl.reader import (
    COMPARISONS,
    HPDLDomain,
    HPDLProblem,
    Node,
    to_text,
    word,
)
from pddldomains.pddl import TypedName
from pddldomains.sexpr import SExpr, SList, is_number

#: Los requisitos de HPDL.
HPDL_REQUIREMENTS = frozenset(
    {
        ":strips", ":typing", ":negative-preconditions", ":disjunctive-preconditions",
        ":equality", ":existential-preconditions", ":universal-preconditions",
        ":quantified-preconditions", ":conditional-effects", ":fluents", ":adl",
        ":durative-actions", ":derived-predicates", ":timed-initial-literals", ":metatags",
        ":htn-expansion",
    }
)  # fmt: skip

#: Lo que implica cada requisito.
EXPANSIONS: dict[str, frozenset[str]] = {
    ":adl": frozenset(
        {
            ":strips",
            ":typing",
            ":negative-preconditions",
            ":disjunctive-preconditions",
            ":equality",
            ":quantified-preconditions",
            ":conditional-effects",
        }
    ),  # fmt: skip
    ":quantified-preconditions": frozenset(
        {":existential-preconditions", ":universal-preconditions"}
    ),
    ":durative-actions": frozenset({":fluents"}),
}

_NUMERIC_EFFECTS = {"assign", "increase", "decrease", "scale-up", "scale-down"}
_TIMED = {("at", "start"), ("at", "end"), ("over", "all")}


@dataclass(frozen=True)
class RequirementUse:
    """Una construcción que necesita un requisito, y dónde está."""

    requirement: str
    construct: str
    where: str


def expand(requirements: Iterable[str]) -> frozenset[str]:
    """Los requisitos declarados, ``:strips`` y todos los que implican."""
    result: set[str] = set()
    pending = [":strips", *(r.lower() for r in requirements)]
    while pending:
        requirement = pending.pop()
        if requirement not in result:
            result.add(requirement)
            pending.extend(EXPANSIONS.get(requirement, ()))
    return frozenset(result)


def missing_requirements(
    domain: HPDLDomain, problems: Iterable[HPDLProblem] = (), declared: Iterable[str] = ()
) -> list[str]:
    """Los requisitos que usan el dominio y sus problemas y que no se declaran (en el dominio,
    en ``declared`` o en el problema), en el orden en que aparecen."""
    problems = list(problems)
    covered = expand([*domain.requirements, *declared])
    result: list[str] = []
    for use in requirement_uses(domain):
        if use.requirement not in covered and use.requirement not in result:
            result.append(use.requirement)
    for problem in problems:
        local = covered | expand(problem.requirements)
        for use in requirement_uses_of_problem(problem):
            if use.requirement not in local and use.requirement not in result:
                result.append(use.requirement)
    return result


def requirement_uses(domain: HPDLDomain) -> Iterator[RequirementUse]:
    """Cada construcción de un dominio HPDL que necesita un requisito, en orden."""
    if domain.types:
        yield RequirementUse(":typing", ":types", domain.name)
    yield from _typed(domain.constants, ":constants")
    for predicate in domain.predicates:
        yield from _typed(predicate.parameters, predicate.name)
    for function in domain.functions:
        yield RequirementUse(":fluents", ":functions", function.name)
        yield from _typed(function.parameters, function.name)
    for derived in domain.derived:
        yield RequirementUse(":derived-predicates", ":derived", derived.name)
        yield from _typed(derived.parameters, derived.name)
        yield from _goal(derived.body, derived.name)
    for action in domain.actions:
        yield from _typed(action.parameters, action.name)
        if action.meta:
            yield RequirementUse(":metatags", ":meta", action.name)
        if action.durative:
            yield RequirementUse(":durative-actions", ":durative-action", action.name)
            if action.duration is not None:
                yield from _goal(action.duration, action.name)
        yield from _goal(action.precondition, action.name)
        yield from _effect(action.effect, action.name)
    for task in domain.tasks:
        yield RequirementUse(":htn-expansion", ":task", task.name)
        yield from _typed(task.parameters, task.name)
        if task.meta:
            yield RequirementUse(":metatags", ":meta", task.name)
        for method in task.methods:
            where = f"{task.name}/{method.name}"
            if method.meta:
                yield RequirementUse(":metatags", ":meta", where)
            yield from _goal(method.precondition, where)
            yield from _network(method.network, where)


def requirement_uses_of_problem(problem: HPDLProblem) -> Iterator[RequirementUse]:
    """Cada construcción de un problema HPDL que necesita un requisito, en orden."""
    yield from _typed(problem.objects, ":objects")
    for fact in problem.init:
        head = word(fact[0]) if isinstance(fact, SList) and fact else None
        if head == "between" or (
            head == "at" and isinstance(fact, SList) and len(fact) == 3 and is_number(fact[1])
        ):
            yield RequirementUse(":timed-initial-literals", to_text(fact), ":init")
        elif head == "=":
            yield RequirementUse(":fluents", to_text(fact), ":init")
    if problem.tasks_goal is not None:
        yield RequirementUse(":htn-expansion", ":tasks-goal", problem.name)
        if problem.meta:
            yield RequirementUse(":metatags", ":meta", problem.name)
        yield from _network(problem.tasks_goal, ":tasks-goal")
    yield from _goal(problem.goal, ":goal")


def _typed(items: Sequence[TypedName], where: str) -> Iterator[RequirementUse]:
    if any(item.explicit for item in items):
        yield RequirementUse(":typing", "- <tipo>", where)


def _network(root: Node, where: str) -> Iterator[RequirementUse]:
    for node in root.nodes():
        if node.kind == "inline":
            yield from _goal(node.condition, where)
            yield from _effect(node.effect, where)
        elif node.kind == "task" and node.task is not None:
            yield from _annotations(node.task, where)


def _annotations(atom: SList, where: str) -> Iterator[RequirementUse]:
    """``?x - T`` en un literal o una tarea."""
    if any(word(term) == "-" for term in atom[1:]):
        yield RequirementUse(":typing", to_text(atom), where)


def _is_object_term(term: SExpr) -> bool:
    return isinstance(term, str) and not is_number(term)


def _goal(node: SExpr | None, where: str) -> Iterator[RequirementUse]:
    """Una condición (precondición, condición de una inline o de un ``when``, objetivo)."""
    if not isinstance(node, SList) or not node:
        return
    head = word(node[0])
    if head == "and":
        for child in node[1:]:
            yield from _goal(child, where)
    elif head in ("or", "imply"):
        yield RequirementUse(":disjunctive-preconditions", head, where)
        for child in node[1:]:
            yield from _goal(child, where)
    elif head == "not":
        inner = node[1] if len(node) == 2 else None
        inner_head = word(inner[0]) if isinstance(inner, SList) and inner else None
        compound = inner_head in ("and", "or", "imply", "exists", "forall", "not")
        requirement = ":disjunctive-preconditions" if compound else ":negative-preconditions"
        yield RequirementUse(requirement, to_text(node), where)
        yield from _goal(inner, where)
    elif head in ("exists", "forall") and len(node) == 3:
        requirement = (
            ":existential-preconditions" if head == "exists" else ":universal-preconditions"
        )
        yield RequirementUse(requirement, head, where)
        if isinstance(node[1], SList) and any(word(t) == "-" for t in node[1]):
            yield RequirementUse(":typing", to_text(node[1]), where)
        yield from _goal(node[2], where)
    elif head in ("!", ":sortby", ":print"):
        for child in node[1:]:
            yield from _goal(child, where)
    elif head == "bind":
        value = node[2] if len(node) == 3 else None
        if not (isinstance(value, SList) and value and word(value[0]) is not None):
            yield RequirementUse(":fluents", to_text(node), where)  # bind de un número
    elif head in COMPARISONS:
        sides = list(node[1:])
        if head in ("=", "!=", "<>") and all(_is_object_term(side) for side in sides):
            yield RequirementUse(":equality", to_text(node), where)
        else:
            yield RequirementUse(":fluents", to_text(node), where)
    elif len(node) == 3 and (head, word(node[1])) in _TIMED:
        yield from _goal(node[2], where)
    elif head == "between" and len(node) == 7:
        yield from _goal(node[6], where)
    elif head is not None and not head.startswith(":"):
        yield from _annotations(node, where)


def _effect(node: SExpr | None, where: str) -> Iterator[RequirementUse]:
    if not isinstance(node, SList) or not node:
        return
    head = word(node[0])
    if head == "and":
        for child in node[1:]:
            yield from _effect(child, where)
    elif head == "forall" and len(node) == 3:
        yield RequirementUse(":conditional-effects", "forall", where)
        if isinstance(node[1], SList) and any(word(t) == "-" for t in node[1]):
            yield RequirementUse(":typing", to_text(node[1]), where)
        yield from _effect(node[2], where)
    elif head == "when" and len(node) == 3:
        yield RequirementUse(":conditional-effects", "when", where)
        yield from _goal(node[1], where)
        yield from _effect(node[2], where)
    elif head in _NUMERIC_EFFECTS:
        yield RequirementUse(":fluents", to_text(node), where)
    elif len(node) == 3 and (head, word(node[1])) in _TIMED:
        yield from _effect(node[2], where)
    elif head in ("not", ":maintain") and len(node) == 2:
        yield from _effect(node[1], where)
