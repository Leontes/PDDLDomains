"""Traducción de HDDL a HPDL (HTN-PDDL), el lenguaje del planificador SIADEX (fase 1).

HPDL describe las tareas con sus métodos dentro (``(:task t :parameters … (:method m …))``),
las redes como árboles de secuencias ``( )``, paralelos ``[ ]`` y permutaciones ``< >``, y el
problema con una red objetivo (``:tasks-goal``). La traducción conserva los nombres y la
grafía del HDDL y cumple estas reglas:

* **T1 requisitos**: ``:hierarchy`` pasa a ``:htn-expansion``; los numéricos, a ``:fluents``.
* **T2 nombres**: se renombran (``_2``, ``_3``…) los que SIADEX no distingue o no admite:
  ``bind`` y ``between``, los que solo se diferencian en las mayúsculas y los que no empiezan
  por una letra (estos llevan además el prefijo ``n``). Un nombre no ASCII es un error.
* **T3 tipos**: la jerarquía se copia; para enumerar los objetos de un tipo ``T`` se declara
  ``(hddl_type_T ?x - object)``, con sus hechos en cada problema.
* **T4 acciones**: se copian; ``(not (exists …))``, que SIADEX evalúa mal, pasa a
  ``(forall … (not …))``.
* **T5–T7 métodos**: la cabecera (``:task``) se traduce a comprobaciones sobre los parámetros de
  la tarea; la precondición se reordena para que SIADEX, que liga de izquierda a derecha y
  solo con literales positivos, ligue todas las variables (las demás, con su predicado de
  tipo); las restricciones ``=`` y ``not =`` pasan a comprobaciones (o eliminan la variable).
* **T8 redes**: el orden parcial se descompone en serie y paralelo; con ``[ ]`` SIADEX no
  vuelve atrás sobre el orden (se pierden soluciones), con ``< >`` sí.
* **T9–T11 problemas**: una red inicial con variables (``:htn :parameters``) pasa a ser la de
  una tarea auxiliar, ``hddl_root_<problema>``, cuyo método liga las variables (SIADEX no
  propaga la ligadura de una variable de la red objetivo); el ``:goal`` se comprueba con una
  inline al final.
* **Tiempo (fase 3)**: las acciones durativas de HDDL 2.1 se copian (una condición ``at end``
  se refuerza con ``over all``, porque SIADEX la comprueba al empezar), y los literales
  temporizados del problema pasan a ventanas ``(between a and b lit)``. SIADEX usa tiempos
  enteros: si hay decimales, el tiempo se multiplica por 10^k (``time_scale`` en el mapa).
* **T12**: lo que no se sabe traducir (métodos durativos, órdenes temporales, otras
  restricciones, redes que no son serie-paralelo) da un error que dice qué y dónde.

El mapa (:class:`TranslationMap`, ``traduccion.json``) guarda lo necesario para volver de un plan
de SIADEX al HDDL original (:mod:`pddldomains.siadex`).
"""

import decimal
import json
import math
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pddldomains.i18n import _
from pddldomains.pddl import (
    Domain,
    Method,
    Problem,
    Signature,
    Subtask,
    TaskNetwork,
    TypedName,
    read_domain,
    read_problem,
    read_text,
)
from pddldomains.sexpr import SExpr, SList, is_number

if TYPE_CHECKING:
    from pddldomains.catalog import Task
    from pddldomains.htn import HTNPlan

#: Versión del formato del mapa.
MAP_FORMAT = 1
#: El fichero del mapa, junto a los ficheros traducidos.
MAP_FILE = "traduccion.json"
#: Las formas de escribir los bloques sin orden: ``[ ]`` (SIADEX no vuelve atrás sobre el
#: orden) o ``< >`` (prueba todos los órdenes).
PARALLEL = ("brackets", "angles")
#: Qué hacer con una red que no es serie-paralelo.
NON_SP = ("error", "linearize")
#: Prefijo de los nombres que crea el traductor.
AUXILIARY_PREFIX = "hddl_"

#: Requisitos que pasan igual.
_SAME_REQUIREMENTS = (
    ":strips",
    ":typing",
    ":negative-preconditions",
    ":disjunctive-preconditions",
    ":equality",
    ":existential-preconditions",
    ":universal-preconditions",
    ":quantified-preconditions",
    ":conditional-effects",
    ":adl",
    ":derived-predicates",
    ":durative-actions",
    ":timed-initial-literals",
)
#: Requisitos que no pasan: lo suyo se escribe en HPDL sin requisito.
_DROPPED_REQUIREMENTS = (":hierarchy", ":method-preconditions", ":method-constraints",
                         ":duration-inequalities")  # fmt: skip
#: Fin de una ventana temporal que no se cierra (SIADEX usa tiempos enteros).
HORIZON = 1_000_000
#: Palabras que no son nombres (operadores, partes de la sintaxis).
_SYNTAX = {
    "and", "or", "not", "imply", "exists", "forall", "when", "either", "define", "domain",
    "problem", "object", "number", "increase", "decrease", "assign", "scale-up", "scale-down",
    "-", "=", "<", ">", "<=", ">=", "+", "*", "/", "at", "over", "all", "start", "end",
}  # fmt: skip
#: Nombres que SIADEX no admite (los demás reservados ya lo son en HDDL).
_RESERVED = {"bind", "between"}
#: Un nombre (o variable, sin el ``?``) que admite el léxico de SIADEX, en ASCII.
_SIADEX_NAME = re.compile(r"[A-Za-z][0-9A-Za-z_.\-]*")
_TOKEN = re.compile(r";[^\n]*|\(|\)|[^\s();]+")
_LOGIC = {"and", "or", "not", "imply", "exists", "forall", "when", "="}
_COMPARISONS = {"=", "<", ">", "<=", ">="}


class TranslationError(ValueError):
    """Algo que no se sabe traducir (o que no es HDDL válido para traducir)."""


@dataclass(frozen=True)
class HPDLOptions:
    """Opciones de la traducción.

    Attributes:
        parallel: ``"brackets"`` (``[ ]``, por defecto: SIADEX sigue el orden escrito y no
            vuelve atrás sobre él) o ``"angles"`` (``< >``: prueba todos los órdenes).
        non_sp: con una red que no es serie-paralelo, ``"error"`` (por defecto) o
            ``"linearize"`` (una extensión lineal, con un aviso: se pierde completitud).
    """

    parallel: str = "brackets"
    non_sp: str = "error"

    def check(self) -> None:
        if self.parallel not in PARALLEL:
            raise TranslationError(
                _("parallel tiene que ser brackets o angles (es '{value}')", value=self.parallel)
            )
        if self.non_sp not in NON_SP:
            raise TranslationError(
                _("non_sp tiene que ser error o linearize (es '{value}')", value=self.non_sp)
            )


#: Las clases de nombres que se pueden renombrar.
NAME_KINDS = ("type", "constant", "object", "predicate", "function", "task", "action", "method")


@dataclass
class TranslationMap:
    """Lo que hace falta para volver de un plan de SIADEX al HDDL original.

    Attributes:
        collection: la colección del catálogo, si lo es.
        catalog: la versión del catálogo (``git describe``), si se sabe.
        options: las opciones de la traducción.
        renamed: por clase de nombre, los nombres que cambian (original → HPDL).
        auxiliary: los predicados que crea el traductor (``types``: de cada tipo, su predicado
            de tipo).
        problems: por problema, ``goal_check`` (si lleva la inline del ``:goal``),
            ``root_task`` (la tarea auxiliar que liga sus ``:htn :parameters``, o ``None``) con
            ``root_arguments`` (los objetos que recibe) y, si tiene su propio
            dominio, ``domain``.
        warnings: los avisos de la traducción (pérdidas de completitud).
    """

    collection: str | None = None
    catalog: str | None = None
    options: HPDLOptions = field(default_factory=HPDLOptions)
    renamed: dict[str, dict[str, str]] = field(
        default_factory=lambda: {kind: {} for kind in NAME_KINDS}
    )
    auxiliary: list[str] = field(default_factory=list)
    #: Las tareas que crea el traductor (las raíces de los problemas con ``:htn :parameters``).
    auxiliary_tasks: list[str] = field(default_factory=list)
    problems: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    #: De cada tipo (en minúsculas), su predicado de tipo.
    type_predicates: dict[str, str] = field(default_factory=dict)
    #: Los objetos de los problemas (en minúsculas), para que los auxiliares no choquen.
    object_names: set[str] = field(default_factory=set)
    #: Con acciones durativas: por cuánto se multiplica el tiempo (SIADEX usa tiempos enteros).
    time_scale: int = 1

    def to_json(self) -> dict[str, Any]:
        return {
            "format": MAP_FORMAT,
            "from": "hddl",
            "to": "hpdl",
            "source": {"collection": self.collection, "catalog": self.catalog},
            "options": {"parallel": self.options.parallel, "non_sp": self.options.non_sp},
            "renamed": {kind: dict(sorted(self.renamed[kind].items())) for kind in NAME_KINDS},
            "auxiliary": {
                "predicates": sorted(self.auxiliary),
                "tasks": sorted(self.auxiliary_tasks),
                "types": dict(sorted(self.type_predicates.items())),
            },
            "problems": {name: self.problems[name] for name in sorted(self.problems)},
            "time_scale": self.time_scale,
            "warnings": self.warnings,
        }

    def dumps(self) -> str:
        return json.dumps(self.to_json(), ensure_ascii=False, indent=2) + "\n"

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "TranslationMap":
        if data.get("format") != MAP_FORMAT or data.get("to") != "hpdl":
            raise TranslationError(_("no es un mapa de traducción de HDDL a HPDL"))
        options = data.get("options", {})
        renamed = {kind: dict(data.get("renamed", {}).get(kind, {})) for kind in NAME_KINDS}
        return cls(
            collection=data.get("source", {}).get("collection"),
            catalog=data.get("source", {}).get("catalog"),
            options=HPDLOptions(
                options.get("parallel", "brackets"), options.get("non_sp", "error")
            ),
            renamed=renamed,
            auxiliary=list(data.get("auxiliary", {}).get("predicates", [])),
            auxiliary_tasks=list(data.get("auxiliary", {}).get("tasks", [])),
            type_predicates=dict(data.get("auxiliary", {}).get("types", {})),
            problems=dict(data.get("problems", {})),
            warnings=list(data.get("warnings", [])),
            time_scale=int(data.get("time_scale", 1)),
        )

    def original_names(self) -> dict[str, str]:
        """De cada nombre HPDL renombrado (en minúsculas) al original."""
        return {new.lower(): old for kind in NAME_KINDS for old, new in self.renamed[kind].items()}


# --- Nombres (T2) -----------------------------------------------------------------------------


@dataclass
class _Token:
    start: int
    end: int
    text: str


def _name_tokens(text: str, *, methods: bool) -> list[_Token]:
    """Los nombres de un texto HDDL (sin palabras clave, variables, números ni los nombres del
    dominio y del problema). Con ``methods``, solo los nombres de método; si no, sin ellos."""
    tokens: list[_Token] = []
    previous = ""
    for match in _TOKEN.finditer(text):
        token = match.group()
        if token[0] == ";" or token in "()":
            if token != "(":
                previous = token
            continue
        is_method = previous == ":method"
        skip = (
            token[0] in ":?"
            or token.lower() in _SYNTAX
            or is_number(token)
            or previous in ("domain", "problem", ":domain")
            or is_method != methods
        )
        if not skip:
            tokens.append(_Token(match.start(), match.end(), token))
        previous = token.lower()
    return tokens


def _check_name(name: str, where: str) -> None:
    if not name.isascii():
        raise TranslationError(
            _(
                "{where}: el nombre '{name}' no es ASCII (SIADEX no lo admite)",
                where=where,
                name=name,
            )
        )


def _fix_name(name: str) -> str | None:
    """Lo que hay que añadirle a un nombre para SIADEX (``None`` si nada): prefijo ``n`` si no
    empieza por una letra."""
    if not name[0].isalpha():
        return "n" + name
    return None


def _plan_renames(tokens: Iterable[_Token], taken: set[str], where: str) -> dict[str, str]:
    """Los renombrados (grafía → grafía nueva) de unos nombres: los reservados, los que no
    empiezan por letra y, de los que solo difieren en las mayúsculas, todos menos el primero.
    ``taken`` son los nombres en minúsculas que no se pueden usar."""
    first: dict[str, str] = {}  # minúsculas → primera grafía
    renames: dict[str, str] = {}
    for token in tokens:
        spelling = token.text
        _check_name(spelling, where)
        if spelling in renames:
            continue
        lower = spelling.lower()
        base = _fix_name(spelling) or spelling
        if lower in _RESERVED or first.setdefault(lower, spelling) != spelling or base != spelling:
            renames[spelling] = _fresh(base, taken, always=base == spelling)
        if not _SIADEX_NAME.fullmatch(renames.get(spelling, spelling)):
            raise TranslationError(
                _(
                    "{where}: el nombre '{name}' tiene caracteres que SIADEX no admite",
                    where=where,
                    name=spelling,
                )
            )
    return renames


def _fresh(base: str, taken: set[str], *, always: bool = True) -> str:
    """``base`` con el primer sufijo ``_2``, ``_3``… que no esté en ``taken`` (en minúsculas);
    sin ``always``, ``base`` tal cual si está libre."""
    if not always and base.lower() not in taken:
        taken.add(base.lower())
        return base
    number = 2
    while f"{base}_{number}".lower() in taken:
        number += 1
    taken.add(f"{base}_{number}".lower())
    return f"{base}_{number}"


def _apply_renames(text: str, tokens: Iterable[_Token], renames: Mapping[str, str]) -> str:
    parts: list[str] = []
    position = 0
    for token in tokens:
        if token.text in renames:
            parts.append(text[position : token.start])
            parts.append(renames[token.text])
            position = token.end
    parts.append(text[position:])
    return "".join(parts)


def _spellings(*texts: str) -> dict[str, str]:
    """De cada palabra en minúsculas, su grafía (la primera de los textos)."""
    spelled: dict[str, str] = {}
    for text in texts:
        for match in _TOKEN.finditer(text):
            token = match.group()
            if token[0] != ";" and token not in "()":
                spelled.setdefault(token.lower(), token)
    return spelled


# --- Tipos ------------------------------------------------------------------------------------


type _Type = str | tuple[str, ...]


def _names_of(type_: _Type) -> tuple[str, ...]:
    return (type_,) if isinstance(type_, str) else type_


class _Types:
    """La jerarquía de tipos de un dominio."""

    def __init__(self, domain: Domain) -> None:
        self.parents: dict[str, set[str]] = {}
        for typed in domain.types:
            self.parents.setdefault(typed.name, set()).update(_names_of(typed.type))

    def ancestors(self, name: str) -> set[str]:
        seen = {"object", name}
        pending = [name]
        while pending:
            for parent in self.parents.get(pending.pop(), ()):
                if parent not in seen:
                    seen.add(parent)
                    pending.append(parent)
        return seen

    def subtype(self, inner: _Type, outer: _Type) -> bool:
        """Si todo objeto de ``inner`` es de ``outer``."""
        return all(any(o in self.ancestors(i) for o in _names_of(outer)) for i in _names_of(inner))


# --- Fórmulas ---------------------------------------------------------------------------------


def _is_variable(term: SExpr) -> bool:
    return isinstance(term, str) and term.startswith("?")


def _conjuncts(node: SExpr | None) -> list[SExpr]:
    if node is None or (isinstance(node, list) and not node):
        return []
    if isinstance(node, list) and node[0] == "and":
        return [c for child in node[1:] for c in _conjuncts(child)]
    return [node]


def _without_not_exists(node: SExpr) -> tuple[SExpr, bool]:
    """``(not (exists (vars) φ))`` → ``(forall (vars) (not φ))`` en toda la fórmula; devuelve
    además si ha cambiado algo."""
    if not isinstance(node, list) or not node:
        return node, False
    if (
        node[0] == "not"
        and len(node) == 2
        and isinstance(node[1], list)
        and len(node[1]) == 3
        and node[1][0] == "exists"
    ):
        body, _changed = _without_not_exists(node[1][2])
        rewritten = _slist(["forall", node[1][1], _slist(["not", body])])
        return rewritten, True
    changed = False
    result = SList(node.offset if isinstance(node, SList) else 0)
    for child in node:
        new, child_changed = _without_not_exists(child)
        result.append(new)
        changed |= child_changed
    return result, changed


def _effect_conditions(node: SExpr) -> tuple[SExpr, bool]:
    """Un efecto con las condiciones de sus ``when`` sin ``not exists``."""
    if not isinstance(node, list) or not node:
        return node, False
    if node[0] == "when" and len(node) == 3:
        condition, changed = _without_not_exists(node[1])
        return _slist(["when", condition, node[2]]), changed
    changed = False
    result = SList(0)
    for child in node:
        new, child_changed = _effect_conditions(child)
        result.append(new)
        changed |= child_changed
    return result, changed


_NUMERIC_EFFECTS = {"increase", "decrease", "assign", "scale-up", "scale-down"}


@dataclass
class _Literal:
    """Un literal de un efecto, con los ``forall`` y la condición (``when``) que lo rodean."""

    atom: SList
    positive: bool
    quantified: list[SList]  # las listas de variables de los forall, de fuera adentro
    condition: SExpr | None


def _effect_literals(
    node: SExpr, quantified: list[SList], condition: SExpr | None
) -> Iterator[_Literal]:
    if not isinstance(node, list) or not node:
        return
    if node[0] == "and":
        for child in node[1:]:
            yield from _effect_literals(child, quantified, condition)
    elif node[0] == "forall" and len(node) == 3 and isinstance(node[1], SList):
        yield from _effect_literals(node[2], [*quantified, node[1]], condition)
    elif node[0] == "when" and len(node) == 3:
        yield from _effect_literals(node[2], quantified, node[1])
    elif node[0] == "not" and len(node) == 2 and isinstance(node[1], SList):
        yield _Literal(node[1], False, quantified, condition)
    elif node[0] not in _NUMERIC_EFFECTS and isinstance(node, SList):
        yield _Literal(node, True, quantified, condition)


def _variables_in(node: SExpr) -> set[str]:
    if isinstance(node, str):
        return {node} if _is_variable(node) else set()
    return {v for child in node for v in _variables_in(child)}


def _conjunction(items: Sequence[SExpr]) -> SExpr:
    return items[0] if len(items) == 1 else _slist(["and", *items])


def _guarded_effect(effect: SExpr, precondition: SExpr) -> tuple[SExpr, bool]:
    """Rodea a SIADEX al deshacer efectos (su fallo al volver atrás): si una acción añade un
    hecho que ya era cierto y SIADEX la deshace, el hecho desaparece. Cada adición ``(p u)``
    pasa a ``(when (not (p u)) (p u))`` (salvo si la precondición ya exige ``(not (p u))``), y
    cada borrado ``(not (p t))`` se condiciona a que ninguna adición del mismo predicado añada
    el mismo hecho, para conservar la semántica de PDDL (la adición gana) sin borrar un hecho
    que la adición, ya condicionada, no vuelve a poner. Devuelve también si ha cambiado algo."""
    literals = list(_effect_literals(effect, [], None))
    adds = [lit for lit in literals if lit.positive]
    if not adds:
        return effect, False
    required = [c for c in _conjuncts(precondition) if isinstance(c, list)]
    taken = _variables_in(effect) | _variables_in(precondition)
    changed = False

    def add_guard(atom: SList) -> SExpr | None:
        negated = _slist(["not", atom])
        return None if negated in required else negated

    def delete_guards(atom: SList) -> list[SExpr] | None:
        """Las condiciones para que el borrado de ``atom`` no choque con ninguna adición;
        ``None`` si el borrado nunca tiene efecto."""
        guards: list[SExpr] = []
        for add in adds:
            if add.atom[0] != atom[0] or len(add.atom) != len(atom):
                continue
            renames: dict[str, SExpr] = {}
            variables: list[SExpr] = []
            for declaration in add.quantified:  # las variables de la adición, sin capturas
                for item in declaration:
                    if _is_variable(item):
                        assert isinstance(item, str)
                        fresh = _fresh_variable(item, taken)
                        taken.add(fresh)
                        renames[item] = fresh
                        variables.append(fresh)
                    else:
                        variables.append(item)
            added = _substitute(add.atom, renames, set())
            equalities: list[SExpr] = []
            for t, u in zip(atom[1:], added[1:], strict=True):
                if t == u:
                    continue
                if not _is_variable(t) and not _is_variable(u):
                    break  # dos constantes distintas: nunca es el mismo hecho
                equalities.append(_slist(["=", t, u]))
            else:
                parts = equalities
                if add.condition is not None:
                    parts = [_substitute(add.condition, renames, set()), *equalities]
                if not parts:
                    if not variables:
                        return None
                    parts = [_slist(["and"])]
                guard: SExpr = _slist(["not", _conjunction(parts)])
                if variables:
                    guard = _slist(["forall", _slist(variables), guard])
                guards.append(guard)
        return guards

    def rewrite(node: SExpr, condition: SExpr | None) -> SExpr | None:
        nonlocal changed
        if not isinstance(node, list) or not node:
            return node
        if node[0] == "and":
            children = [rewrite(child, condition) for child in node[1:]]
            return _slist(["and", *(c for c in children if c is not None)])
        if node[0] == "forall" and len(node) == 3:
            body = rewrite(node[2], condition)
            return None if body is None else _slist(["forall", node[1], body])
        if node[0] == "when" and len(node) == 3:
            return rewrite(node[2], node[1])
        guards: list[SExpr] = []
        if node[0] == "not" and len(node) == 2 and isinstance(node[1], SList):
            found = delete_guards(node[1])
            if found is None:
                changed = True
                return None
            guards = found
        elif node[0] not in _NUMERIC_EFFECTS and isinstance(node, SList):
            guard = add_guard(node)
            guards = [] if guard is None else [guard]
        changed |= bool(guards)
        parts = ([] if condition is None else [condition]) + guards
        return _slist(["when", _conjunction(parts), node]) if parts else node

    result = rewrite(effect, None)
    return (_slist(["and"]) if result is None else result), changed


def _slist(items: Iterable[SExpr]) -> SList:
    result = SList(0)
    result.extend(items)
    return result


def _substitute(node: SExpr, mapping: Mapping[str, SExpr], avoid: set[str]) -> SExpr:
    """``node`` con las variables de ``mapping`` sustituidas. Las variables cuantificadas que
    chocan con ``avoid`` (o con las de ``mapping``) se renombran."""
    if isinstance(node, str):
        return mapping.get(node, node) if _is_variable(node) else node
    if not node:
        return _slist([])
    if node[0] in ("forall", "exists") and len(node) == 3 and isinstance(node[1], list):
        inner = dict(mapping)
        variables = SList(0)
        for item in node[1]:
            if _is_variable(item):
                assert isinstance(item, str)
                if item in avoid or any(item == v for v in mapping.values()):
                    fresh = _fresh_variable(item, avoid | set(_strings(mapping.values())))
                    inner[item] = fresh
                    avoid = avoid | {fresh}
                    variables.append(fresh)
                    continue
                inner.pop(item, None)
            variables.append(item)
        return _slist([node[0], variables, _substitute(node[2], inner, avoid)])
    return _slist(_substitute(child, mapping, avoid) for child in node)


def _strings(values: Iterable[SExpr]) -> Iterator[str]:
    return (v for v in values if isinstance(v, str))


def _fresh_variable(variable: str, taken: set[str]) -> str:
    number = 2
    while f"{variable}_{number}" in taken:
        number += 1
    return f"{variable}_{number}"


# --- Escritura --------------------------------------------------------------------------------


class _Writer:
    """Escribe S-expresiones con la grafía original de los nombres."""

    def __init__(self, spelled: Mapping[str, str]) -> None:
        self.spelled = spelled

    def word(self, token: str) -> str:
        return self.spelled.get(token, token)

    def text(self, node: SExpr) -> str:
        if isinstance(node, str):
            return self.word(node)
        return "(" + " ".join(self.text(child) for child in node) + ")"

    def formula(self, node: SExpr | None, indent: str) -> str:
        """Una fórmula: ``()`` si está vacía; un ``and`` con un conjunto por línea."""
        items = _conjuncts(node)
        if not items:
            return "()"
        if len(items) == 1:
            return self.text(items[0])
        lines = "".join(f"\n{indent}  {self.text(item)}" for item in items)
        return f"(and{lines}\n{indent})"

    def typed(self, items: Sequence[TypedName]) -> str:
        """Una lista con tipos: ``?a ?b - t ?c - u`` (agrupando los seguidos del mismo tipo)."""
        parts: list[str] = []
        group: list[str] = []
        current: _Type | None = None
        for item in items:
            if group and item.type != current:
                parts.append(" ".join(group) + " - " + self.type_text(current))
                group = []
            group.append(self.word(item.name))
            current = item.type
        if group:
            parts.append(" ".join(group) + " - " + self.type_text(current))
        return " ".join(parts)

    def type_text(self, type_: _Type | None) -> str:
        if type_ is None:
            return "object"
        if isinstance(type_, str):
            return self.word(type_)
        return "(either " + " ".join(self.word(t) for t in type_) + ")"


# --- Redes (T8) -------------------------------------------------------------------------------


@dataclass
class _Node:
    kind: str  # "task", "sequence" o "parallel"
    task: SExpr | None = None
    children: list["_Node"] = field(default_factory=list)
    first: int = 0  # la posición escrita de su primera tarea


def _closure(size: int, pairs: Iterable[tuple[int, int]]) -> list[set[int]]:
    after: list[set[int]] = [set() for _ in range(size)]
    for before, later in pairs:
        after[before].add(later)
    for middle in range(size):
        for start in range(size):
            if middle in after[start]:
                after[start] |= after[middle]
    return after


def _components(nodes: list[int], linked: Callable[[int, int], bool]) -> list[list[int]]:
    remaining = list(nodes)
    result = []
    while remaining:
        component = [remaining.pop(0)]
        index = 0
        while index < len(component):
            current = component[index]
            for other in list(remaining):
                if linked(current, other):
                    remaining.remove(other)
                    component.append(other)
            index += 1
        result.append(sorted(component))
    return result


def _network_tree(
    network: TaskNetwork, tasks: Sequence[SExpr], options: HPDLOptions, where: str
) -> tuple[_Node, list[str]]:
    """El árbol serie-paralelo de una red (T8), y los avisos (si se ha linealizado)."""
    size = len(tasks)
    index = {s.id: i for i, s in enumerate(network.subtasks) if s.id is not None}
    pairs: list[tuple[int, int]] = []
    if network.ordered:
        pairs = [(i, i + 1) for i in range(size - 1)]
    for before, later in network.ordering:
        if before not in index or later not in index:
            raise TranslationError(
                _("{where}: un orden con una subtarea que no existe", where=where)
            )
        pairs.append((index[before], index[later]))
    after = _closure(size, pairs)
    if any(i in after[i] for i in range(size)):
        raise TranslationError(_("{where}: los órdenes forman un ciclo", where=where))
    warnings: list[str] = []

    def less(a: int, b: int) -> bool:
        return b in after[a]

    def comparable(a: int, b: int) -> bool:
        return less(a, b) or less(b, a)

    def build(nodes: list[int]) -> _Node:
        if len(nodes) == 1:
            return _Node("task", tasks[nodes[0]], first=nodes[0])
        parts = _components(nodes, comparable)
        if len(parts) > 1:
            children = sorted((build(p) for p in parts), key=lambda n: n.first)
            return _Node("parallel", children=children, first=children[0].first)
        parts = _components(nodes, lambda a, b: not comparable(a, b))
        parts.sort(key=lambda p: sum(1 for n in nodes for q in p if less(n, q)))
        if len(parts) > 1 and all(
            less(a, b) for x, y in zip(parts, parts[1:], strict=False) for a in x for b in y
        ):
            children = [build(p) for p in parts]
            return _Node("sequence", children=children, first=min(nodes))
        if options.non_sp == "error":
            raise TranslationError(
                _(
                    "{where}: la red no es serie-paralelo (use --non-sp linearize para tomar "
                    "una extensión lineal)",
                    where=where,
                )
            )
        warnings.append(
            _(
                "{where}: la red no es serie-paralelo; se toma una extensión lineal y se pierden "
                "las soluciones de los demás órdenes",
                where=where,
            )
        )
        linear: list[int] = []
        pending = sorted(nodes)
        while pending:
            ready = next(n for n in pending if not any(less(m, n) for m in pending if m != n))
            pending.remove(ready)
            linear.append(ready)
        children = [_Node("task", tasks[n], first=n) for n in linear]
        return _Node("sequence", children=children, first=min(nodes))

    if size == 0:
        return _Node("sequence"), warnings
    return build(list(range(size))), warnings


#: Una inline vacía: cierra una secuencia que acaba en un bloque sin orden (ver
#: :func:`_network_text`).
JOIN = "(:inline () ())"


def _network_text(root: _Node, writer: _Writer, options: HPDLOptions, extra_last: str = "") -> str:
    """La red escrita: siempre entre paréntesis (la secuencia de primer nivel).

    Una secuencia que acaba en un bloque sin orden (``[ ]`` o ``< >``) se cierra con una inline
    vacía: si no, SIADEX no ordena el bloque entero antes de lo que sigue a la tarea en la red
    de arriba (se queda sin plan o da «Trying to expand an expanded task»). La inline no
    cambia nada ni sale en el plan.
    """
    open_, close = ("[", "]") if options.parallel == "brackets" else ("<", ">")

    def sequence(children: Sequence[_Node]) -> list[str]:
        items = [text(child) for child in children]
        if children and children[-1].kind == "parallel":
            items.append(JOIN)
        return items

    def text(node: _Node) -> str:
        if node.kind == "task":
            assert node.task is not None
            return writer.text(node.task)
        if node.kind == "sequence":
            return "(" + " ".join(sequence(node.children)) + ")"
        return f"{open_} {' '.join(text(child) for child in node.children)} {close}"

    items = sequence(root.children) if root.kind == "sequence" else sequence([root])
    parts = [p for p in (*items, extra_last) if p]
    return "(" + " ".join(parts) + ")"


# --- Traducción -------------------------------------------------------------------------------


@dataclass
class _PreparedDomain:
    """Un dominio leído con los renombrados de T2 y la grafía de sus nombres."""

    model: Domain
    spelled: dict[str, str]  # minúsculas → grafía
    renames: dict[str, str]  # grafía original → grafía HPDL
    names: dict[str, str]  # nombres en minúsculas → clase
    types: _Types


def _prepare_domain(domain: Domain | str) -> _PreparedDomain:
    if isinstance(domain, str):
        tokens = _name_tokens(domain, methods=False)
        methods = _name_tokens(domain, methods=True)
        taken = {t.text.lower() for t in tokens}
        renames = _plan_renames(tokens, taken, "domain")
        renames.update(_plan_renames(methods, set(taken), "domain"))
        text = _apply_renames(domain, sorted(tokens + methods, key=lambda t: t.start), renames)
        model, spelled = read_domain(text), _spellings(text)
    else:
        model, renames, spelled = domain, {}, {}
    _check_supported(model)
    return _PreparedDomain(model, spelled, renames, _domain_names(model), _Types(model))


def _prepare_problem(
    domain: _PreparedDomain, problem: Problem | str
) -> tuple[Problem, dict[str, str], dict[str, str]]:
    """Un problema leído con los renombrados del dominio y los suyos; devuelve también la grafía
    de sus nombres (los del dominio, con la del dominio) y sus renombrados propios."""
    if not isinstance(problem, str):
        return problem, dict(domain.spelled), {}
    tokens = _name_tokens(problem, methods=False)
    taken = set(domain.names) | {t.text.lower() for t in tokens}
    renames: dict[str, str] = {}
    own: list[_Token] = []
    for token in tokens:
        lower = token.text.lower()
        if token.text in domain.renames or token.text in renames:
            continue
        if lower in domain.names:
            if domain.spelled.get(lower) != token.text:  # otro nombre que solo difiere en caja
                renames[token.text] = _fresh(token.text, taken)
        else:
            own.append(token)
    renames.update(_plan_renames(own, taken, "problem"))
    text = _apply_renames(problem, tokens, {**domain.renames, **renames})
    parsed = read_problem(text)
    spelled = dict(domain.spelled)
    for lower, spelling in _spellings(text).items():
        if lower not in domain.names:
            spelled[lower] = spelling
    return parsed, spelled, renames


@dataclass
class _Context:
    """Lo que comparten la traducción de un dominio y la de sus problemas."""

    domain: _PreparedDomain
    options: HPDLOptions
    mapping: TranslationMap
    frozen: bool = False  # con el dominio ya traducido: no se crean predicados de tipo
    flags: set[str] = field(default_factory=set)  # requisitos que exige lo escrito
    warnings: list[str] = field(default_factory=list)
    taken: set[str] = field(default_factory=set)
    never: str = ""  # el predicado de los métodos que nunca se aplican, si hace falta
    roots: list[tuple[Signature, Method]] = field(default_factory=list)  # T9

    def fresh_name(self, base: str) -> str:
        """Un nombre auxiliar que no choca con los del dominio ni con los objetos."""
        if not self.taken:
            self.taken = set(self.domain.names) | set(self.mapping.object_names)
        return _fresh(base, self.taken, always=base.lower() in self.taken)

    def type_predicate(self, type_: _Type, where: str) -> str:
        if not isinstance(type_, str):
            raise TranslationError(
                _(
                    "{where}: un tipo 'either' en una variable de método o de red no se sabe "
                    "traducir",
                    where=where,
                )
            )
        predicates = self.mapping.type_predicates
        if type_ not in predicates:
            if self.frozen:
                raise TranslationError(
                    _(
                        "{where}: hace falta el predicado de tipo de '{type}', que el dominio no "
                        "declara: traduzca el dominio con este problema",
                        where=where,
                        type=type_,
                    )
                )
            base = AUXILIARY_PREFIX + "type_" + self.domain.spelled.get(type_, type_)
            predicates[type_] = self.fresh_name(base)
        return predicates[type_]


def translate_domain(
    domain: Domain | str,
    options: HPDLOptions | None = None,
    *,
    problems: Sequence[Problem | str] | Mapping[str, Problem | str] = (),
    mapping: TranslationMap | None = None,
) -> tuple[str, TranslationMap]:
    """Traduce un dominio HDDL a HPDL; devuelve el texto y el mapa.

    ``domain`` puede ser el texto, para conservar la grafía de los nombres (con un
    :class:`~pddldomains.pddl.Domain` ya leído, salen en minúsculas). ``problems`` son los
    problemas que lo van a usar (una lista, o un diccionario con su clave en el mapa; por
    defecto, su nombre): el dominio declara la tarea raíz de los que tienen ``:htn
    :parameters`` (T9) y los predicados de tipo que necesiten, y el mapa recoge sus
    renombrados. Con ``mapping``, se añade a ese mapa (el de la colección).
    """
    options = options or HPDLOptions()
    options.check()
    prepared = _prepare_domain(domain)
    result = mapping or TranslationMap(options=options)
    _record_renames(result, prepared.renames, prepared.names)
    context = _Context(prepared, options, result)
    named = (
        list(problems.items())
        if isinstance(problems, Mapping)
        else [(None, problem) for problem in problems]
    )
    parsed_problems = []
    spellings = []
    for key, problem in named:
        parsed, spelled, renames = _prepare_problem(prepared, problem)
        result.object_names.update(o.name for o in parsed.objects)
        _record_renames(result, renames, {o.name: "object" for o in parsed.objects})
        parsed_problems.append((key or parsed.name, parsed))
        spellings.append(spelled)
    for key, parsed in parsed_problems:
        if parsed.htn and parsed.htn.parameters:
            _add_root_task(context, parsed, key)
    if any(o.kind == "durative-action" for o in prepared.model.operators):
        decimals = max(
            [_time_decimals(prepared.model, parsed) for _key, parsed in parsed_problems] or [0]
        )
        result.time_scale = max(result.time_scale, 10**decimals)
    text = _write_domain(context)
    # T1: los requisitos de todo lo escrito, también en los problemas (que no los declaran).
    problem_texts = [
        _write_problem(_Context(prepared, options, result, frozen=True), parsed, spelled, key)
        for (key, parsed), spelled in zip(parsed_problems, spellings, strict=True)
    ]
    return _declare_requirements(text, problem_texts), result


def _declare_requirements(domain_text: str, problem_texts: Sequence[str]) -> str:
    """El dominio traducido con los requisitos que usan él y sus problemas y no declara
    (:mod:`pddldomains.hpdl.requirements`)."""
    from pddldomains.hpdl.reader import read_hpdl_domain, read_hpdl_problem
    from pddldomains.hpdl.requirements import missing_requirements

    domain = read_hpdl_domain(domain_text)
    missing = missing_requirements(domain, [read_hpdl_problem(t) for t in problem_texts])
    if not missing:
        return domain_text
    first, line, rest = domain_text.split("\n", 2)
    assert line.lstrip().startswith("(:requirements") and line.endswith(")")
    return "\n".join([first, line[:-1] + " " + " ".join(missing) + ")", rest])


def _decimals(number: str) -> int:
    exponent = decimal.Decimal(number).normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def _time_decimals(domain: Domain, problem: Problem | None) -> int:
    """Los decimales de los tiempos: los números de las duraciones y, en el problema, los de
    los literales temporizados y los valores de las funciones que salen en una duración."""
    numbers: list[str] = []
    functions: set[str] = set()

    def visit(node: SExpr) -> None:
        if isinstance(node, str):
            if is_number(node):
                numbers.append(node)
        elif node:
            if isinstance(node[0], str) and not is_number(node[0]):
                functions.add(node[0])
            for child in node[1:]:
                visit(child)

    for operator in domain.operators:
        if operator.kind == "durative-action":
            visit(operator.fields.get(":duration", SList(0)))
    for fact in problem.init or [] if problem is not None else []:
        timed = _timed_literal(fact)
        if timed is not None:
            numbers.append(str(fact[1]))
        elif (
            isinstance(fact, list)
            and len(fact) == 3
            and fact[0] == "="
            and isinstance(fact[1], list)
            and fact[1]
            and fact[1][0] in functions
            and is_number(fact[2])
        ):
            numbers.append(str(fact[2]))
    return max([_decimals(n) for n in numbers] or [0])


def _root_arguments(problem: Problem) -> list[str]:
    """Los objetos del problema que aparecen en su red inicial (subtareas y restricciones), en
    orden de aparición."""
    objects = {o.name for o in problem.objects}
    network = problem.htn or TaskNetwork()
    found: list[str] = []

    def visit(node: SExpr) -> None:
        if isinstance(node, str):
            if node in objects and node not in found:
                found.append(node)
        else:
            for child in node:
                visit(child)

    for subtask in network.subtasks:
        for argument in subtask.task[1:]:
            visit(argument)
    if network.constraints is not None:
        visit(network.constraints)
    return found


def _add_root_task(context: _Context, problem: Problem, key: str) -> None:
    """T9: la red inicial con variables pasa a ser la de un método de una tarea auxiliar,
    ``hddl_root_<problema>``, cuyos parámetros son los objetos que usa. SIADEX no propaga a
    las demás apariciones la ligadura de una variable de la red objetivo (ni la de una inline,
    ni la de la precondición de un método sobre los parámetros de su tarea); sí la de las
    variables de un método en su precondición, que llegan ya ligadas a sus subtareas."""
    network = problem.htn
    assert network is not None
    where = f"{key}: :htn"
    base = AUXILIARY_PREFIX + "root_" + re.sub(r"[^0-9A-Za-z_\-]", "_", key)
    name = context.fresh_name(base)
    types = {o.name: o.type for o in problem.objects}
    taken = {p.name for p in network.parameters}
    renames: dict[str, str] = {}
    parameters: list[TypedName] = []
    for number, obj in enumerate(_root_arguments(problem), start=1):
        variable = f"?o{number}"
        if variable in taken:
            variable = _fresh_variable(variable, taken)
        taken.add(variable)
        if not isinstance(types[obj], str):
            raise TranslationError(
                _("{where}: un objeto con tipo 'either' en la red inicial", where=where)
            )
        renames[obj] = variable
        parameters.append(TypedName(variable, types[obj], 0))

    def replaced(node: SExpr) -> SExpr:
        if isinstance(node, str):
            return renames.get(node, node)
        return _slist(replaced(child) for child in node)

    subnetwork = TaskNetwork(
        subtasks=[
            Subtask(t.id, _slist(replaced(a) for a in t.task), t.offset) for t in network.subtasks
        ],
        ordering=list(network.ordering),
        ordered=network.ordered,
        constraints=None if network.constraints is None else replaced(network.constraints),
    )
    signature = Signature(name, tuple(parameters), None, 0)
    method = Method(
        name=name,
        parameters=[*network.parameters, *parameters],
        task=_slist([name, *(p.name for p in parameters)]),
        network=subnetwork,
        precondition=None,
        node=SList(0),
    )
    context.roots.append((signature, method))
    context.mapping.auxiliary_tasks.append(name)
    context.mapping.problems[key] = {
        **context.mapping.problems.get(key, {}),
        "root_task": name,
        "root_arguments": list(renames),
    }


def translate_problem(
    problem: Problem | str,
    domain: Domain | str,
    mapping: TranslationMap,
    *,
    name: str | None = None,
) -> str:
    """Traduce un problema HDDL a HPDL con el mapa de :func:`translate_domain` (que tiene que
    haberlo recibido si su red inicial tiene variables). ``name`` es la clave del problema en el
    mapa (por defecto, su nombre)."""
    prepared = _prepare_domain(domain)
    context = _Context(prepared, mapping.options, mapping, frozen=True)
    parsed, spelled, renames = _prepare_problem(prepared, problem)
    _record_renames(mapping, renames, {o.name: "object" for o in parsed.objects})
    if 10 ** _time_decimals(prepared.model, parsed) > mapping.time_scale:
        raise TranslationError(
            _(
                "{name}: tiene tiempos con más decimales de los que admite el dominio traducido: "
                "traduzca el dominio con este problema",
                name=name or parsed.name,
            )
        )
    return _write_problem(context, parsed, spelled, name or parsed.name)


@dataclass
class CollectionTranslation:
    """Una colección traducida: los ficheros (nombre → texto) y el mapa."""

    files: dict[str, str]
    mapping: TranslationMap


def translate_files(
    problems: Sequence[tuple[str, str, str, str]],
    options: HPDLOptions | None = None,
    *,
    collection: str | None = None,
    catalog: str | None = None,
) -> CollectionTranslation:
    """Traduce un conjunto de problemas con sus dominios: tuplas (nombre del problema, nombre
    del fichero de dominio, texto del dominio, texto del problema). Los problemas que comparten
    fichero de dominio comparten su traducción (``domain.hpdl``); si cada uno tiene el suyo
    (``domain-p01.hddl``), cada uno tiene el suyo (``domain-p01.hpdl``)."""
    options = options or HPDLOptions()
    mapping = TranslationMap(collection=collection, catalog=catalog, options=options)
    files: dict[str, str] = {}
    by_domain: dict[str, list[tuple[str, str, str]]] = {}
    for problem_name, domain_file, domain_text, problem_text in problems:
        by_domain.setdefault(domain_file, []).append((problem_name, domain_text, problem_text))
    for domain_file, entries in by_domain.items():
        output = domain_file.rsplit(".", 1)[0] + ".hpdl"
        domain_text = entries[0][1]
        try:
            text, _map = translate_domain(
                domain_text, options, problems={e[0]: e[2] for e in entries}, mapping=mapping
            )
        except TranslationError as error:
            raise TranslationError(f"{domain_file}: {error}") from error
        files[output] = text
        for problem_name, _domain, problem_text in entries:
            try:
                files[f"{problem_name}.hpdl"] = translate_problem(
                    problem_text, domain_text, mapping, name=problem_name
                )
            except TranslationError as error:
                raise TranslationError(f"{problem_name}: {error}") from error
            if len(by_domain) > 1:
                mapping.problems[problem_name]["domain"] = output
    return CollectionTranslation(files, mapping)


def plan_to_hddl(
    plan: "HTNPlan", mapping: TranslationMap, *, spelling: Mapping[str, str] | None = None
) -> "HTNPlan":
    """Un plan jerárquico escrito con los nombres del HPDL traducido, sobre el HDDL original:
    cada nombre vuelve a ser el original (sin distinguir mayúsculas, como HPDL) y las tareas
    auxiliares del traductor (las raíces de T9) se empalman: sus subtareas pasan a su padre o
    a ``root``. Con ``spelling`` (de cada nombre en minúsculas, su grafía en el HDDL), los
    nombres se escriben con la grafía del HDDL, que pandaPIparser sí distingue."""
    from pddldomains.htn import Decomposition, HTNPlan

    original = mapping.original_names()

    def name(word: str) -> str:
        lowered = word.lower()
        if lowered in original:
            return original[lowered]
        return spelling.get(lowered, word) if spelling else word

    def restore(atom: Sequence[str]) -> tuple[str, ...]:
        return tuple(name(word) for word in atom)

    auxiliary = {task.lower() for task in mapping.auxiliary_tasks}
    by_id = {d.id: d for d in plan.decompositions}
    spliced = {d.id for d in plan.decompositions if d.task and d.task[0].lower() in auxiliary}

    def expand(identifiers: Iterable[int]) -> list[int]:
        result: list[int] = []
        for identifier in identifiers:
            if identifier in spliced:
                result.extend(expand(by_id[identifier].subtasks))
            else:
                result.append(identifier)
        return result

    return HTNPlan(
        [(identifier, restore(task)) for identifier, task in plan.actions],
        expand(plan.root),
        [
            Decomposition(d.id, restore(d.task), name(d.method), tuple(expand(d.subtasks)))
            for d in plan.decompositions
            if d.id not in spliced
        ],
        plan.final,
    )


def spelling_of(*texts: str) -> dict[str, str]:
    """De cada nombre de unos textos (HDDL) en minúsculas, su grafía: para
    :func:`plan_to_hddl`."""
    return _spellings(*texts)


def translate_tasks(
    tasks: Sequence["Task"],
    options: HPDLOptions | None = None,
    *,
    collection: str | None = None,
    catalog: str | None = None,
) -> CollectionTranslation:
    """Traduce problemas del catálogo (de una misma colección) con su dominio."""
    items = [(t.name, t.domain.name, read_text(t.domain), read_text(t.problem)) for t in tasks]
    return translate_files(items, options, collection=collection, catalog=catalog)


def write_translation(translation: CollectionTranslation, directory: Path) -> list[Path]:
    """Escribe los ficheros traducidos y el mapa (:data:`MAP_FILE`) en ``directory``; devuelve
    los ficheros escritos."""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in sorted(translation.files.items()):
        path = directory / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    path = directory / MAP_FILE
    path.write_text(translation.mapping.dumps(), encoding="utf-8")
    return [*written, path]


def catalog_version(directory: Path) -> str | None:
    """La versión del catálogo que hay en ``directory`` (``git describe``), si es un
    repositorio de git."""
    try:
        result = subprocess.run(
            ["git", "-C", str(directory), "describe", "--tags", "--always", "--dirty"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def _record_renames(
    mapping: TranslationMap, renames: Mapping[str, str], kinds: Mapping[str, str]
) -> None:
    for old, new in renames.items():
        kind = kinds.get(new.lower())
        if kind is not None:
            previous = mapping.renamed[kind].get(old)
            if previous is not None and previous != new:
                raise TranslationError(_("'{name}' se renombra de dos formas distintas", name=old))
            mapping.renamed[kind][old] = new


# --- Dominio ----------------------------------------------------------------------------------


def _domain_names(domain: Domain) -> dict[str, str]:
    """Los nombres del dominio (en minúsculas) con su clase."""
    names: dict[str, str] = {}
    for typed in domain.types:
        names[typed.name] = "type"
        for parent in _names_of(typed.type):
            names.setdefault(parent, "type")
    names.update({c.name: "constant" for c in domain.constants})
    names.update({p.name: "predicate" for p in domain.predicates})
    names.update({f.name: "function" for f in domain.functions})
    names.update({t.name: "task" for t in domain.tasks})
    names.update({o.name: "action" for o in domain.operators})
    names.update({m.name: "method" for m in domain.methods})
    names.pop("object", None)
    return names


def _check_supported(domain: Domain) -> None:
    """Lo que no se sabe traducir (T12)."""
    for operator in domain.operators:
        if operator.kind not in ("action", "durative-action"):
            raise TranslationError(
                _("{name}: los procesos y los eventos (PDDL+) no se traducen", name=operator.name)
            )
    for method in domain.methods:
        if method.kind != "method":
            raise TranslationError(
                _(
                    "{name}: los métodos durativos de HDDL 2.1 no se pueden escribir en HPDL",
                    name=method.name,
                )
            )
    for issue in domain.issues:
        if issue.code == "invalid-network":
            # Entre otras cosas, los órdenes temporales de HDDL 2.1 ((< (end t1) (start t2))).
            raise TranslationError(
                _("{message}: no se sabe traducir a HPDL", message=issue.message)
            )


def _requirements(context: _Context) -> list[str]:
    """T1: los requisitos traducidos, más los que exige lo que se ha escrito."""
    result: list[str] = []
    for requirement in context.domain.model.requirements:
        if requirement in _DROPPED_REQUIREMENTS:
            continue
        if requirement in (":numeric-fluents", ":fluents", ":action-costs"):
            translated = ":fluents"
        elif requirement in _SAME_REQUIREMENTS:
            translated = requirement
        else:
            raise TranslationError(
                _("el requisito '{requirement}' no se sabe traducir", requirement=requirement)
            )
        if translated not in result:
            result.append(translated)
    for requirement in (":typing", ":htn-expansion", *sorted(context.flags)):
        if requirement not in result and not (requirement in _ADL and ":adl" in result):
            result.append(requirement)
    return result


#: Lo que incluye ``:adl``.
_ADL = {
    ":strips", ":typing", ":negative-preconditions", ":disjunctive-preconditions", ":equality",
    ":existential-preconditions", ":universal-preconditions", ":quantified-preconditions",
    ":conditional-effects",
}  # fmt: skip


def _write_domain(context: _Context) -> str:
    prepared = context.domain
    domain = prepared.model
    writer = _Writer(prepared.spelled)
    # Primero las acciones y las tareas: deciden los predicados de tipo y los requisitos.
    actions = [_write_action(context, writer, operator) for operator in domain.operators]
    tasks = [_write_task(context, writer, task) for task in domain.tasks]
    tasks += [_write_root(context, writer, task, method) for task, method in context.roots]
    for warning in context.warnings:
        if warning not in context.mapping.warnings:
            context.mapping.warnings.append(warning)
    name = writer.word(domain.name)
    if not _SIADEX_NAME.fullmatch(name):
        raise TranslationError(
            _("el nombre del dominio '{name}' no es válido en SIADEX", name=name)
        )
    derived = []
    for head, condition in domain.derived:
        rewritten, changed = _without_not_exists(condition)
        if changed:
            context.flags.add(":universal-preconditions")
        derived.append(f"  (:derived {writer.text(head)}\n    {writer.formula(rewritten, '    ')})")
    lines = [f"(define (domain {name})"]
    lines.append("  (:requirements " + " ".join(_requirements(context)) + ")")
    declared = {t.name for t in domain.types}
    types = list(domain.types)
    for typed in domain.types:  # los supertipos que no se declaran, como subtipos de object
        for parent in _names_of(typed.type):
            if parent != "object" and parent not in declared:
                declared.add(parent)
                types.append(TypedName(parent, "object", 0))
    if types:
        # Un tipo con varios supertipos (herencia múltiple) se declara una vez, con either:
        # declarado varias veces, SIADEX avisa por cada una.
        parents: dict[str, list[str]] = {}
        for typed in types:
            for parent in _names_of(typed.type):
                if parent not in parents.setdefault(typed.name, []):
                    parents[typed.name].append(parent)
        lines.append("  (:types")
        for type_name, supertypes in parents.items():
            parent_type: _Type = supertypes[0] if len(supertypes) == 1 else tuple(supertypes)
            lines.append(f"    {writer.typed([TypedName(type_name, parent_type, 0)])}")
        lines.append("  )")
    if domain.constants:
        lines.append("  (:constants")
        lines.extend(f"    {writer.typed([c])}" for c in domain.constants)
        lines.append("  )")
    lines.append("  (:predicates")
    lines.extend(f"    {_signature_text(writer, p)}" for p in domain.predicates)
    auxiliary = sorted(context.mapping.type_predicates.values())
    if context.never:
        auxiliary.append(context.never)
    lines.extend(
        f"    ({name} ?x - object)" for name in sorted(context.mapping.type_predicates.values())
    )
    if context.never:
        lines.append(f"    ({context.never})")
    lines.append("  )")
    context.mapping.auxiliary = sorted(set(context.mapping.auxiliary) | set(auxiliary))
    if domain.functions:
        lines.append("  (:functions")
        lines.extend(f"    {_signature_text(writer, f)}" for f in domain.functions)
        lines.append("  )")
    lines.extend(derived)
    lines.extend(actions)
    lines.extend(tasks)
    lines.append(")")
    return "\n".join(lines) + "\n"


def _signature_text(writer: _Writer, signature: Signature) -> str:
    parameters = writer.typed(signature.parameters)
    return f"({writer.word(signature.name)}{' ' + parameters if parameters else ''})"


def _write_action(context: _Context, writer: _Writer, operator: Any) -> str:
    if operator.kind == "durative-action":
        return _write_durative(context, writer, operator)
    precondition, changed = _without_not_exists(operator.fields.get(":precondition", SList(0)))
    effect, effect_changed = _effect_conditions(operator.fields.get(":effect", SList(0)))
    if changed or effect_changed:
        context.flags.add(":universal-preconditions")
    effect, guarded = _guarded_effect(effect, precondition)
    if guarded:
        context.flags.add(":conditional-effects")
        _note_flags(context, effect)
    return (
        f"  (:action {writer.word(operator.name)}\n"
        f"    :parameters ({writer.typed(operator.parameters)})\n"
        f"    :precondition {writer.formula(precondition, '    ')}\n"
        f"    :effect {writer.formula(effect, '    ')}\n"
        f"  )"
    )


_TIME_SPECIFIERS = {("at", "start"), ("at", "end"), ("over", "all")}


def _write_durative(context: _Context, writer: _Writer, operator: Any) -> str:
    """Una acción durativa (fase 3). Las condiciones ``at end`` se refuerzan con ``over all``:
    SIADEX las comprueba al empezar la acción. Los efectos condicionales no caben en la
    gramática de SIADEX, y el rodeo de T4 (que los usa) no se puede aplicar."""
    where = writer.word(operator.name)
    duration = operator.fields.get(":duration", SList(0))
    for constraint in _conjuncts(duration):
        if not (
            isinstance(constraint, list)
            and len(constraint) == 3
            and constraint[0] in ("=", "<=", ">=", "<", ">")
            and constraint[1] == "?duration"
        ):
            raise TranslationError(_("{where}: duración que no se sabe traducir", where=where))
    conditions: list[SExpr] = []
    for item in _conjuncts(operator.fields.get(":condition", SList(0))):
        if not (
            isinstance(item, list) and len(item) == 3 and (item[0], item[1]) in _TIME_SPECIFIERS
        ):
            raise TranslationError(
                _(
                    "{where}: solo se traducen condiciones 'at start', 'at end' y 'over all' "
                    "(SIADEX no lee 'at <número>')",
                    where=where,
                )
            )
        body, changed = _without_not_exists(item[2])
        if changed:
            context.flags.add(":universal-preconditions")
        conditions.append(_slist([item[0], item[1], body]))
        if (item[0], item[1]) == ("at", "end"):
            conditions.append(_slist(["over", "all", body]))
            context.warnings.append(
                _(
                    "{where}: una condición 'at end' se refuerza con 'over all', porque SIADEX la "
                    "comprueba al empezar la acción: se pierden los planes en los que se cumple "
                    "después",
                    where=where,
                )
            )
    effects: list[SExpr] = []
    for item in _conjuncts(operator.fields.get(":effect", SList(0))):
        if not (
            isinstance(item, list)
            and len(item) == 3
            and (item[0], item[1]) in (("at", "start"), ("at", "end"))
        ):
            raise TranslationError(
                _("{where}: solo se traducen efectos 'at start' y 'at end'", where=where)
            )
        for effect in _conjuncts(item[2]):
            if isinstance(effect, list) and effect and effect[0] in ("when", "forall"):
                raise TranslationError(
                    _(
                        "{where}: SIADEX no admite efectos condicionales ni universales en las "
                        "acciones durativas",
                        where=where,
                    )
                )
            effects.append(_slist([item[0], item[1], effect]))
    scale = context.mapping.time_scale
    if scale != 1:
        only = _duration_functions(context.domain.model)
        scaled = [
            _slist([c[0], c[1], _scaled_time(c[2], scale, only)])
            for c in _conjuncts(duration)
            if isinstance(c, list)
        ]
        duration = scaled[0] if len(scaled) == 1 else _slist(["and", *scaled])
    condition = writer.formula(_slist(["and", *conditions]) if conditions else None, "    ")
    effect = writer.formula(_slist(["and", *effects]) if effects else None, "    ")
    return (
        f"  (:durative-action {where}\n"
        f"    :parameters ({writer.typed(operator.parameters)})\n"
        f"    :duration {writer.formula(duration, '    ')}\n"
        f"    :condition {condition}\n"
        f"    :effect {effect}\n"
        f"  )"
    )


def _scaled_number(value: str, scale: int) -> str:
    result = decimal.Decimal(value) * scale
    integral = result.to_integral_value()
    return str(integral) if result == integral else str(result.normalize())


def _scaled_time(value: SExpr, scale: int, scaled: set[str]) -> SExpr:
    """``value`` (una duración) por ``scale``: un número se multiplica aquí; una función de
    ``scaled`` (las que solo salen en duraciones) ya tiene sus valores multiplicados en el
    estado inicial; una suma o una resta, término a término; un producto o un cociente, por su
    primer factor. Lo demás, con ``(* scale …)``: SIADEX aborta (en lugar de descartar la
    rama) si dentro de una operación hay una función sin valor."""
    if isinstance(value, str):
        if is_number(value):
            return _scaled_number(value, scale)
        return _slist(["*", str(scale), value])
    if value and value[0] in scaled:
        return value
    if len(value) == 3 and value[0] in ("+", "-"):
        return _slist(
            [value[0], _scaled_time(value[1], scale, scaled), _scaled_time(value[2], scale, scaled)]
        )
    if len(value) == 3 and value[0] in ("*", "/"):
        return _slist([value[0], _scaled_time(value[1], scale, scaled), value[2]])
    return _slist(["*", str(scale), value])


def _duration_functions(domain: Domain) -> set[str]:
    """Las funciones que solo salen en las duraciones: sus valores se pueden escalar en el
    estado inicial."""
    in_durations: set[str] = set()
    elsewhere: set[str] = set()

    def heads(node: SExpr, found: set[str]) -> None:
        if isinstance(node, list) and node:
            if isinstance(node[0], str):
                found.add(node[0])
            for child in node[1:]:
                heads(child, found)

    for operator in domain.operators:
        for key, value in operator.fields.items():
            heads(value, in_durations if key == ":duration" else elsewhere)
    for method in domain.methods:
        heads(method.precondition or SList(0), elsewhere)
    names = {f.name for f in domain.functions}
    return (in_durations - elsewhere) & names


def _timed_literal(fact: SExpr) -> tuple[float, SList, bool] | None:
    """``(at t lit)`` del estado inicial: el tiempo, el átomo y si se hace cierto."""
    if (
        isinstance(fact, list)
        and len(fact) == 3
        and fact[0] == "at"
        and is_number(fact[1])
        and isinstance(fact[2], SList)
        and fact[2]
    ):
        literal = fact[2]
        if literal[0] == "not" and len(literal) == 2 and isinstance(literal[1], SList):
            return float(str(fact[1])), literal[1], False
        return float(str(fact[1])), literal, True
    return None


def _initial_facts(
    context: _Context, writer: _Writer, init: Sequence[SExpr], key: str
) -> list[str]:
    """El estado inicial. Los literales temporizados (``(at t lit)``), que SIADEX no lee, pasan
    a ventanas ``(between a and b lit)`` en las que el átomo es cierto. SIADEX usa tiempos
    enteros y con una ventana [a, b] deja empezar en a…b-1 y acabar en b como mucho, como
    un intervalo [a, b) de PDDL: los extremos no enteros se redondean hacia dentro."""
    events: dict[tuple[str, ...], list[tuple[float, bool]]] = {}
    atoms: dict[tuple[str, ...], SList] = {}
    plain: list[SExpr] = []
    for fact in init:
        timed = _timed_literal(fact)
        if timed is None:
            plain.append(fact)
            continue
        time, atom, positive = timed
        atom_key = tuple(str(t) for t in atom)
        atoms[atom_key] = atom
        events.setdefault(atom_key, []).append((time, positive))
    lines = []
    scaled = _duration_functions(context.domain.model) if context.mapping.time_scale != 1 else set()
    for fact in plain:
        if isinstance(fact, list) and tuple(str(t) for t in fact) in events:
            continue  # su ventana empieza en 0
        if (
            isinstance(fact, list)
            and len(fact) == 3
            and fact[0] == "="
            and isinstance(fact[1], list)
            and fact[1]
            and fact[1][0] in scaled
            and isinstance(fact[2], str)
            and is_number(fact[2])
        ):
            fact = _slist(["=", fact[1], _scaled_number(fact[2], context.mapping.time_scale)])
        lines.append(f"    {writer.text(fact)}")
    fractional = False
    for atom_key, timeline in events.items():
        true = any(isinstance(f, list) and tuple(str(t) for t in f) == atom_key for f in plain)
        start: float | None = 0.0 if true else None
        windows: list[tuple[float, float | None]] = []
        for time, positive in sorted(timeline, key=lambda event: event[0]):
            if positive and start is None:
                start = time
            elif not positive and start is not None:
                windows.append((start, time))
                start = None
        if start is not None:
            windows.append((start, None))
        scale = context.mapping.time_scale
        for begin, end in windows:
            low = math.ceil(begin * scale)
            high = HORIZON * scale if end is None else math.floor(end * scale)
            fractional = (
                fractional or low != begin * scale or (end is not None and high != end * scale)
            )
            if high > low:
                text = writer.text(atoms[atom_key])
                lines.append(f"    (between {low} and {high} {text})")
    if fractional:
        warning = _(
            "{key}: los literales temporizados con tiempos no enteros se redondean hacia dentro "
            "(SIADEX usa tiempos enteros)",
            key=key,
        )
        if warning not in context.mapping.warnings:
            context.mapping.warnings.append(warning)
    return lines


def _note_flags(context: _Context, node: SExpr | None) -> None:
    """Los requisitos que exige una fórmula que escribe el traductor."""
    if isinstance(node, list) and node:
        if node[0] == "=":
            context.flags.add(":equality")
        elif node[0] == "not":
            context.flags.add(":negative-preconditions")
        elif node[0] == "forall":
            context.flags.add(":universal-preconditions")
        for child in node:
            _note_flags(context, child)


def _write_task(context: _Context, writer: _Writer, task: Signature) -> str:
    methods = [m for m in context.domain.model.methods if m.task and m.task[0] == task.name]
    lines = [
        f"  (:task {writer.word(task.name)}",
        f"    :parameters ({writer.typed(task.parameters)})",
    ]
    if not methods:
        # HPDL exige algún método: uno que nunca se aplica, porque no se puede descomponer.
        if not context.never:
            context.never = context.fresh_name(AUXILIARY_PREFIX + "never")
        lines.append(
            f"    (:method {context.never}\n      :precondition ({context.never})\n"
            "      :tasks ()\n    )"
        )
    for method in methods:
        lines.append(_write_method(context, writer, task, method))
    lines.append("  )")
    return "\n".join(lines)


def _write_root(context: _Context, writer: _Writer, task: Signature, method: Method) -> str:
    return (
        f"  (:task {task.name}\n"
        f"    :parameters ({writer.typed(task.parameters)})\n"
        f"{_write_method(context, writer, task, method)}\n"
        f"  )"
    )


def _is_equality(item: SExpr) -> bool:
    return isinstance(item, list) and len(item) == 3 and item[0] == "="


def _is_inequality(item: SExpr) -> bool:
    return isinstance(item, list) and len(item) == 2 and item[0] == "not" and _is_equality(item[1])


def _write_method(context: _Context, writer: _Writer, task: Signature, method: Method) -> str:
    """T5–T8: un método dentro de su tarea."""
    domain = context.domain
    where = writer.word(method.name)
    assert method.task is not None
    head = method.task
    parameters = [p.name for p in task.parameters]
    if len(head) - 1 != len(parameters):
        raise TranslationError(
            _("{where}: la tarea del método no tiene la aridad de su declaración", where=where)
        )
    types: dict[str, _Type] = {p.name: p.type for p in method.parameters}
    task_types: dict[str, _Type] = {p.name: p.type for p in task.parameters}
    # T5.1-3: la cabecera, a comprobaciones sobre los parámetros de la tarea.
    sigma: dict[str, SExpr] = {}
    checks: list[SExpr] = []
    header_types: dict[str, list[_Type]] = {}  # parámetro de la tarea → tipos del método
    for argument, parameter in zip(head[1:], parameters, strict=True):
        assert isinstance(argument, str)
        if not _is_variable(argument):
            checks.append(_slist(["=", parameter, argument]))
        elif argument in sigma:
            checks.append(_slist(["=", parameter, sigma[argument]]))
        else:
            sigma[argument] = parameter
            header_types.setdefault(parameter, []).append(types.get(argument, "object"))
    # T5.2: las demás variables, renombradas si chocan con los parámetros de la tarea.
    taken = set(parameters) | set(types)
    free: dict[str, _Type] = {}
    for typed in method.parameters:
        if typed.name in sigma:
            continue
        name = typed.name
        if name in parameters:
            name = _fresh_variable(name, taken)
            taken.add(name)
            sigma[typed.name] = name
        free[name] = typed.type
    constants = {c.name: c.type for c in domain.model.constants}

    def type_of(term: SExpr) -> _Type:
        if isinstance(term, str):
            if term in free:
                return free[term]
            if term in task_types:
                return task_types[term]
            if term in constants:
                return constants[term]
        return "object"

    # T7 (y las igualdades del primer nivel de la precondición): se elimina la variable libre.
    precondition = _substitute(method.precondition or SList(0), sigma, set(taken))
    constraints = _substitute(method.network.constraints or SList(0), sigma, set(taken))
    eliminated: dict[str, SExpr] = {}

    def resolve(term: SExpr) -> SExpr:
        while isinstance(term, str) and term in eliminated:
            term = eliminated[term]
        return term

    def eliminate(left: SExpr, right: SExpr) -> bool:
        left, right = resolve(left), resolve(right)
        if left == right:
            return True
        for gone, kept in ((right, left), (left, right)):
            if isinstance(gone, str) and gone in free:
                eliminated[gone] = kept
                if not domain.types.subtype(type_of(kept), free[gone]):
                    checks.append(_slist([context.type_predicate(free[gone], where), kept]))
                return True
        return False

    constraint_checks: list[SExpr] = []
    for item in _conjuncts(constraints):
        if _is_equality(item):
            assert isinstance(item, list)
            if not eliminate(item[1], item[2]):
                constraint_checks.append(item)
        elif _is_inequality(item):
            constraint_checks.append(item)
        else:
            raise TranslationError(
                _(
                    "{where}: solo se saben traducir restricciones '=' y 'not =' (hay {item})",
                    where=where,
                    item=writer.text(item),
                )
            )
    conjuncts: list[SExpr] = []
    for item in _conjuncts(precondition):
        if _is_equality(item):
            assert isinstance(item, list)
            if eliminate(item[1], item[2]):
                continue
        conjuncts.append(item)
    final = {variable: resolve(variable) for variable in eliminated}

    def substituted(items: Iterable[SExpr]) -> list[SExpr]:
        return [_substitute(item, final, set(taken)) for item in items] if final else list(items)

    conjuncts, checks, constraint_checks = (
        substituted(conjuncts),
        substituted(checks),
        substituted(constraint_checks),
    )
    remaining = [variable for variable in free if variable not in eliminated]
    # El tipo efectivo de cada variable: el más estrecho de los que le piden su declaración
    # (en el método y, para los parámetros, en la tarea) y cada posición de subtarea en que
    # aparece. Con otro valor, la subtarea quedaría mal tipada y el plan no sería válido; y
    # SIADEX comprueba los tipos de las subtareas al leer el dominio, así que hay que dárselo
    # (T5.3: los parámetros de la tarea se estrechan con su predicado de tipo, anotado). Si no
    # hay un tipo más estrecho que todos (con herencia múltiple), se deja el declarado.
    signatures: dict[str, Sequence[TypedName]] = {t.name: t.parameters for t in domain.model.tasks}
    signatures.update({o.name: o.parameters for o in domain.model.operators})
    uses: dict[str, list[_Type]] = {}
    for subtask in method.network.subtasks:
        task_name = subtask.task[0] if subtask.task else ""
        arguments = [resolve(_substitute(a, sigma, set(taken))) for a in subtask.task[1:]]
        for argument, typed in zip(arguments, signatures.get(str(task_name), ()), strict=False):
            if isinstance(argument, str) and _is_variable(argument):
                uses.setdefault(argument, []).append(typed.type)

    def narrowest(candidates: Sequence[_Type]) -> _Type | None:
        for candidate in candidates:
            if all(domain.types.subtype(candidate, other) for other in candidates):
                return candidate
        return None

    for variable in remaining:
        found = narrowest([free[variable], *uses.get(variable, [])])
        if found is not None:
            free[variable] = found
    parameter_types: dict[str, _Type] = dict(task_types)
    for parameter in parameters:
        required = [task_types[parameter], *header_types.get(parameter, [])]
        found = narrowest([*required, *uses.get(parameter, [])]) or narrowest(required)
        if found is None:
            found = header_types.get(parameter, [task_types[parameter]])[0]
        if not domain.types.subtype(task_types[parameter], found):
            if not isinstance(found, str):
                raise TranslationError(
                    _(
                        "{where}: un tipo 'either' en una variable de método no se sabe traducir",
                        where=where,
                    )
                )
            parameter_types[parameter] = found
            checks.insert(0, _slist([context.type_predicate(found, where), parameter, "-", found]))
    # T6: primero los literales positivos (ligan), después los predicados de tipo de las
    # variables que no ligan, el resto de la precondición y las comprobaciones.
    rewritten = []
    for item in conjuncts:
        new, changed = _without_not_exists(item)
        if changed:
            context.flags.add(":universal-preconditions")
        rewritten.append(new)
    predicates = {p.name: p for p in domain.model.predicates}
    derived = {h[0] for h, _body in domain.model.derived if h}
    positive = [
        item
        for item in rewritten
        if isinstance(item, list)
        and item
        and isinstance(item[0], str)
        and (item[0] in predicates or item[0] in derived)
    ]
    rest = [item for item in rewritten if not any(item is p for p in positive)]
    # SIADEX deduce el tipo de una variable del literal que la liga. Si una variable libre
    # tiene un tipo más estrecho que el de su posición, se anota (?y - T). Una anotación en un
    # literal vale también para las variables anteriores sin tipo (como en una lista con tipos
    # de PDDL), así que en ese literal se anotan todas.
    bound: set[str] = set()
    ordered: list[SExpr] = []
    late_checks: list[SExpr] = []

    def own_type(term: str) -> _Type:
        return free[term] if term in free else parameter_types.get(term, "object")

    for literal in positive:
        assert isinstance(literal, list) and isinstance(literal[0], str)
        signature = predicates.get(literal[0])

        def declared_at(position: int, signature: Signature | None = signature) -> _Type:
            if signature is not None and position < len(signature.parameters):
                return signature.parameters[position].type
            return "object"

        terms = literal[1:]
        first = {
            position
            for position, term in enumerate(terms)
            if isinstance(term, str)
            and term in free
            and term not in eliminated
            and term not in bound
            and terms.index(term) == position
        }
        narrower = any(
            not domain.types.subtype(declared_at(position), own_type(str(terms[position])))
            for position in first
        )
        annotated = _slist([literal[0]])
        for position, term in enumerate(terms):
            annotated.append(term)
            if not (isinstance(term, str) and _is_variable(term)) or not narrower:
                continue
            own, declared = own_type(term), declared_at(position)
            if isinstance(own, str) and domain.types.subtype(own, declared):
                annotated.extend(["-", own])
            elif isinstance(declared, str):
                annotated.extend(["-", declared])
                if position in first and not domain.types.subtype(declared, own):
                    late_checks.append(_slist([context.type_predicate(own, where), term]))
            else:
                raise TranslationError(
                    _(
                        "{where}: un tipo 'either' en una variable de método no se sabe traducir",
                        where=where,
                    )
                )
        bound.update(str(terms[position]) for position in first)
        ordered.append(annotated)
    for variable in remaining:
        if variable not in bound:
            predicate = context.type_predicate(free[variable], where)
            ordered.append(_slist([predicate, variable, "-", str(free[variable])]))
    ordered.extend(rest)
    ordered.extend(checks)
    ordered.extend(late_checks)
    ordered.extend(constraint_checks)
    for item in ordered:
        _note_flags(context, item)
    # T8: la red.
    subtasks = substituted(
        _substitute(subtask.task, sigma, set(taken)) for subtask in method.network.subtasks
    )
    tree, warnings = _network_tree(method.network, subtasks, context.options, where)
    context.warnings.extend(warnings)
    precondition_text = writer.formula(_slist(["and", *ordered]) if ordered else None, "      ")
    return (
        f"    (:method {where}\n"
        f"      :precondition {precondition_text}\n"
        f"      :tasks {_network_text(tree, writer, context.options)}\n"
        f"    )"
    )


# --- Problemas --------------------------------------------------------------------------------


def _write_problem(context: _Context, problem: Problem, spelled: dict[str, str], key: str) -> str:
    """T9–T11: un problema."""
    writer = _Writer(spelled)
    domain = context.domain
    info: dict[str, Any] = {"goal_check": False, "root_task": None}
    name = writer.word(problem.name)
    lines = [f"(define (problem {name}) (:domain {writer.word(domain.model.name)})"]
    lines.append("  (:objects")
    lines.extend(f"    {writer.typed([o])}" for o in problem.objects)
    lines.append("  )")
    lines.append("  (:init")
    lines.extend(_initial_facts(context, writer, problem.init or [], key))
    # Los hechos de tipo: SIADEX prueba las ligaduras en el orden de :init, así que los objetos
    # de la red inicial van al final (como acaban en la traducción de pandaPIparser, que los
    # pasa a constantes del dominio). Solo cambia el orden de la búsqueda: con un método
    # recursivo por la izquierda, probar antes el destino de una tarea suele meter a SIADEX,
    # que no detecta ciclos, en una recursión sin fin.
    network_objects = {
        argument
        for subtask in (problem.htn.subtasks if problem.htn else [])
        for argument in subtask.task[1:]
        if isinstance(argument, str)
    }
    declared = sorted(
        [*domain.model.constants, *problem.objects], key=lambda o: o.name in network_objects
    )
    predicates = context.mapping.type_predicates
    for type_name, predicate in sorted(predicates.items(), key=lambda item: item[1]):
        if type_name not in domain.names and type_name != "object":
            continue  # de otro dominio de la colección
        for item in declared:
            if domain.types.subtype(item.type, type_name):
                lines.append(f"    ({predicate} {writer.word(item.name)})")
    lines.append("  )")
    network = problem.htn or TaskNetwork()
    where = f"{key}: :htn"
    if network.parameters:
        # T9: la red es la del método de la tarea raíz, que crea el dominio.
        known = context.mapping.problems.get(key, {})
        root = known.get("root_task")
        if not root:
            raise TranslationError(
                _(
                    "{where}: la red inicial tiene variables, y su tarea raíz la crea el "
                    "dominio: traduzca el dominio con este problema",
                    where=where,
                )
            )
        if known.get("root_arguments") != _root_arguments(problem):
            raise TranslationError(
                _("{where}: el dominio se tradujo con otra versión de este problema", where=where)
            )
        call = Subtask(None, _slist([root, *_root_arguments(problem)]), 0)
        network = TaskNetwork(subtasks=[call], ordered=True)
        info["root_task"] = root
    elif _conjuncts(network.constraints):
        raise TranslationError(
            _("{where}: restricciones sin variables en la red inicial", where=where)
        )
    last = ""
    if problem.goal is not None and _conjuncts(problem.goal):
        goal, _changed = _without_not_exists(problem.goal)
        last = f"(:inline {writer.formula(goal, '      ')} ())"
        info["goal_check"] = True
    tasks = [subtask.task for subtask in network.subtasks]
    tree, warnings = _network_tree(network, tasks, context.options, where)
    for warning in warnings:
        if warning not in context.mapping.warnings:
            context.mapping.warnings.append(warning)
    lines.append("  (:tasks-goal")
    lines.append(f"    :tasks {_network_text(tree, writer, context.options, last)}")
    lines.append("  )")
    lines.append(")")
    context.mapping.problems[key] = {**context.mapping.problems.get(key, {}), **info}
    return "\n".join(lines) + "\n"
