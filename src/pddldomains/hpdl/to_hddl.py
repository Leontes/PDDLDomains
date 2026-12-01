"""Traducción de HPDL a HDDL (fase 2, reglas H1–H10).

La semántica es la del manual de HPDL o la de PDDL donde SIADEX tiene un fallo. El HDDL admite
todos los planes que encontraría SIADEX y, donde SIADEX poda la búsqueda (cortes, ``[ ]``,
``:sortby``), también otros: se avisa.

* **H1 métodos**: ``(:method m …)`` de la tarea ``t`` pasa a ``(:method t__m …)``, con los
  parámetros de ``t`` más las variables libres, con el tipo inferido de su anotación
  (``?x - T``) o de las firmas de los predicados, funciones y subtareas donde aparecen
  (``object`` si no se puede).
* **H2 redes**: una secuencia pasa a ``:ordered-subtasks``; con bloques sin orden, a
  ``:subtasks`` con ``:ordering``. ``[ ]`` admite en HDDL más órdenes que en SIADEX, que no
  vuelve atrás sobre él, y ``! t`` pierde la inmediatez: se avisa. Las restricciones temporales
  dan error.
* **H3 inlines**: ``(:inline φ ε)`` pasa a una acción ``hddl_inline_<k>`` con precondición φ,
  efecto ε y sus variables libres como parámetros; ``(:!inline φ ε)``, a una sin precondición y
  con efecto ``(when φ ε)`` (el manual dice que nunca falla). Una inline vacía se quita.
* **H4 control de la búsqueda**: los cortes ``!``, ``:random``, ``:sortby`` y ``:print`` se
  quitan, con aviso.
* **H5 ``bind``**: con un fluente de objeto ``f``, ``f`` pasa a un predicado ``(f args ?v)``;
  ``(assign (f args) x)``, a borrar el valor anterior y añadir el nuevo. Con un fluente numérico,
  error (solo se podría en HDDL 2.1).
* **H6 Python**: las funciones y los derivados con código, y ``:PyInit``, dan error.
* **H7 ``:maintain``**: ``(:maintain (P a))`` hace cierto ``(P a)`` y lo protege
  (``(hddl_protected_P a)``); las acciones que borran ``P`` exigen que no esté protegido.
  ``(not (:maintain (P a)))`` quita la protección.
* **H8 tiempo** (fase 3): las acciones durativas pasan a las de HDDL 2.1 (una condición sin
  momento es ``at start``; ``(between at start and at end φ)``, ``over all``), y las ventanas
  ``(between a and b lit)`` del estado inicial, a literales temporizados. Las ventanas
  periódicas (``and every``), las restricciones temporales de las redes y ``:customization``
  (salvo el horizonte, que se quita) dan error: HDDL 2.1 no los puede escribir.
* **H9 problema**: ``:tasks-goal`` pasa a ``:htn``, con sus variables en ``:parameters``.
* **H10 requisitos**: al revés que en T1, más los que exige lo que se escribe.

Los nombres de HPDL no distinguen mayúsculas en ASCII: cada uno se escribe como se declaró, y
las variables, en minúsculas. Un nombre que HDDL no admite (con letras no ASCII, por ejemplo)
es un error.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pddldomains.hpdl.reader import (
    COMPARISONS,
    Code,
    HAction,
    HMethod,
    HPDLDomain,
    HPDLProblem,
    HTask,
    Node,
    Text,
    read_hpdl_domain,
    read_hpdl_problem,
    to_text,
    word,
)
from pddldomains.hpdl.to_hpdl import TranslationError, _substitute
from pddldomains.htn import Decomposition, HTNPlan, read_plan
from pddldomains.i18n import _
from pddldomains.pddl import Signature, TypedName
from pddldomains.sexpr import SExpr, SList, is_number

#: Versión del formato del mapa de HPDL a HDDL.
REVERSE_MAP_FORMAT = 1
#: Prefijos de lo que crea la traducción.
INLINE_PREFIX = "hddl_inline_"
PROTECTED_PREFIX = "hddl_protected_"
#: Separador entre la tarea y el método en los nombres de los métodos (H1).
METHOD_SEPARATOR = "__"

_HDDL_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
_NUMERIC_EFFECTS = {"assign", "increase", "decrease", "scale-up", "scale-down"}


def _is_timed(node: SList) -> bool:
    """Si ``node`` es una condición, un efecto o un hecho temporizado: ``(at start φ)``,
    ``(at end φ)``, ``(at <número> φ)``, ``(over all φ)`` o ``(between …)``. Fuera de eso,
    ``at`` y ``over`` pueden ser nombres de predicados."""
    head = word(node[0]) if node else None
    if head == "between":
        return True
    if head == "at" and len(node) == 3:
        return word(node[1]) in ("start", "end") or is_number(node[1])
    return head == "over" and len(node) == 3 and word(node[1]) == "all"


#: Requisitos que pasan igual (H10).
_SAME = {
    ":strips", ":typing", ":negative-preconditions", ":disjunctive-preconditions", ":equality",
    ":existential-preconditions", ":universal-preconditions", ":quantified-preconditions",
    ":conditional-effects", ":adl", ":durative-actions", ":timed-initial-literals",
}  # fmt: skip
#: Requisitos de HPDL que no pasan (o que, si se usa lo suyo, dan error en otro sitio).
_DROPPED = {
    ":htn-expansion",
    ":fluents",
    ":metatags",
    ":derived-predicates",
}


@dataclass
class HDDLMap:
    """Lo que hace falta para volver de un plan del HDDL traducido al HPDL original.

    Attributes:
        source: el fichero o la colección de origen, si se sabe.
        methods: de cada método HDDL, su tarea y su nombre en HPDL.
        inline_actions: las acciones de las inlines (H3), que no son del HPDL.
        auxiliary_predicates: los predicados que crea la traducción (H7).
        fluents: los fluentes de objeto que pasan a predicados (H5).
        problems: por problema, sus acciones de inline (``inline_actions``) y los tipos de las
            variables de su red (``parameters``).
        warnings: los avisos (planes que el HDDL admite y SIADEX no encontraría, y lo que se
            pierde).
    """

    source: str | None = None
    methods: dict[str, list[str]] = field(default_factory=dict)
    inline_actions: list[str] = field(default_factory=list)
    auxiliary_predicates: list[str] = field(default_factory=list)
    fluents: list[str] = field(default_factory=list)
    problems: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "format": REVERSE_MAP_FORMAT,
            "from": "hpdl",
            "to": "hddl",
            "source": self.source,
            "methods": dict(sorted(self.methods.items())),
            "auxiliary": {
                "actions": list(self.inline_actions),
                "predicates": sorted(self.auxiliary_predicates),
            },
            "fluents": sorted(self.fluents),
            "problems": {name: self.problems[name] for name in sorted(self.problems)},
            "warnings": self.warnings,
        }

    def dumps(self) -> str:
        return json.dumps(self.to_json(), ensure_ascii=False, indent=2) + "\n"

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "HDDLMap":
        if data.get("format") != REVERSE_MAP_FORMAT or data.get("from") != "hpdl":
            raise TranslationError(_("no es un mapa de traducción de HPDL a HDDL"))
        auxiliary = data.get("auxiliary", {})
        return cls(
            source=data.get("source"),
            methods={k: list(v) for k, v in data.get("methods", {}).items()},
            inline_actions=list(auxiliary.get("actions", [])),
            auxiliary_predicates=list(auxiliary.get("predicates", [])),
            fluents=list(data.get("fluents", [])),
            problems=dict(data.get("problems", {})),
            warnings=list(data.get("warnings", [])),
        )

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


# --- Nombres y tipos --------------------------------------------------------------------------


class _Names:
    """La grafía de cada nombre: la de su declaración (SIADEX no distingue mayúsculas en
    ASCII)."""

    def __init__(self) -> None:
        self.spelling: dict[str, str] = {}

    def declare(self, name: str, where: str) -> str:
        _check_name(name, where)
        return self.spelling.setdefault(name.lower(), name)

    def __call__(self, name: str) -> str:
        return self.spelling.get(name.lower(), name)

    def known(self, name: str) -> bool:
        return name.lower() in self.spelling


def _check_name(name: str, where: str) -> None:
    bare = name[1:] if name.startswith("?") else name
    if not _HDDL_NAME.fullmatch(bare):
        raise TranslationError(
            _("{where}: el nombre '{name}' no se puede escribir en HDDL", where=where, name=name)
        )


def _variable(name: str, where: str) -> str:
    _check_name(name, where)
    return name.lower()


type _Type = str | tuple[str, ...]


class _Types:
    def __init__(self, declared: Sequence[TypedName]) -> None:
        self.parents: dict[str, set[str]] = {}
        for typed in declared:
            names = typed.type if isinstance(typed.type, tuple) else (typed.type,)
            self.parents.setdefault(typed.name.lower(), set()).update(n.lower() for n in names)

    def ancestors(self, name: str) -> set[str]:
        seen = {name.lower(), "object"}
        pending = [name.lower()]
        while pending:
            for parent in self.parents.get(pending.pop(), ()):
                if parent not in seen:
                    seen.add(parent)
                    pending.append(parent)
        return seen

    def subtype(self, inner: _Type, outer: _Type) -> bool:
        inners = inner if isinstance(inner, tuple) else (inner,)
        outers = {o.lower() for o in (outer if isinstance(outer, tuple) else (outer,))}
        return all(self.ancestors(i) & outers for i in inners)

    def narrowest(self, candidates: Sequence[_Type]) -> _Type | None:
        for candidate in candidates:
            if all(self.subtype(candidate, other) for other in candidates):
                return candidate
        return None


# --- El contexto ------------------------------------------------------------------------------


@dataclass
class _Scope:
    """Las variables de una acción, un método o una red inicial, con lo que se sabe de su tipo."""

    fixed: dict[str, _Type] = field(default_factory=dict)  # parámetros con tipo declarado
    order: list[str] = field(default_factory=list)  # variables libres, por orden de aparición
    annotations: dict[str, list[_Type]] = field(default_factory=dict)
    uses: dict[str, list[_Type]] = field(default_factory=dict)  # firmas donde aparece
    subtask_uses: dict[str, list[_Type]] = field(default_factory=dict)
    quantified: list[set[str]] = field(default_factory=list)

    def see(self, variable: str) -> None:
        if any(variable in level for level in self.quantified):
            return
        if variable not in self.fixed and variable not in self.order:
            self.order.append(variable)

    def bound(self, variable: str) -> bool:
        return any(variable in level for level in self.quantified)


class _Context:
    def __init__(self, domain: HPDLDomain, mapping: HDDLMap) -> None:
        self.domain = domain
        self.mapping = mapping
        self.names = _Names()
        self.types = _Types(domain.types)
        self.flags: set[str] = set()
        self.predicates: dict[str, Signature] = {}
        self.numeric: dict[str, Signature] = {}  # funciones numéricas
        self.fluents: dict[str, tuple[Signature, _Type]] = {}  # fluentes de objeto (H5)
        self.tasks: dict[str, Sequence[TypedName]] = {}
        self.actions: dict[str, Sequence[TypedName]] = {}
        self.protected: dict[str, Signature] = {}  # H7: predicado → su firma
        # Los derivados (sin código), que se sustituyen por su definición donde se usan.
        self.derived: dict[str, tuple[Signature, SExpr | None]] = {}
        self.expanding: list[str] = []
        self.inline_actions: list[tuple[str, list[TypedName], SExpr | None, SExpr | None]] = []
        self.frozen = False
        self.where = ""

    def warn(self, message: str) -> None:
        self.mapping.warn(message)

    def error(self, message: str) -> TranslationError:
        return TranslationError(f"{self.where}: {message}" if self.where else message)


# --- Fórmulas ---------------------------------------------------------------------------------


def _slist(items: Iterable[SExpr]) -> SList:
    result = SList(0)
    result.extend(items)
    return result


def _strip_annotations(items: Sequence[SExpr]) -> tuple[list[SExpr], dict[int, _Type]]:
    """Los términos sin las anotaciones ``?x - T``, y el tipo anotado de cada posición."""
    terms: list[SExpr] = []
    annotated: dict[int, _Type] = {}
    index = 0
    while index < len(items):
        item = items[index]
        if word(item) == "-" and terms and index + 1 < len(items):
            annotated[len(terms) - 1] = _type_of(items[index + 1])
            index += 2
            continue
        terms.append(item)
        index += 1
    return terms, annotated


def _type_of(node: SExpr) -> _Type:
    if isinstance(node, SList) and node and word(node[0]) == "either":
        return tuple(str(t) for t in node[1:])
    return str(node)


def _term(
    ctx: _Context, scope: _Scope, term: SExpr, expected: _Type | None, *, subtask: bool = False
) -> SExpr:
    """Un argumento: una variable (en minúsculas), una constante o un número."""
    if isinstance(term, (Code, Text)):
        raise ctx.error(_("código o texto donde se esperaba un término"))
    if isinstance(term, SList):
        raise ctx.error(
            _("un término compuesto ({expression}) no se sabe traducir", expression=to_text(term))
        )
    if term.startswith("?"):
        variable = _variable(term, ctx.where)
        scope.see(variable)
        if expected is not None and not scope.bound(variable):
            (scope.subtask_uses if subtask else scope.uses).setdefault(variable, []).append(
                expected
            )
        return variable
    if is_number(term):
        return term
    _check_name(term, ctx.where)
    return ctx.names(term)


def _atom(ctx: _Context, scope: _Scope, node: SList) -> SList:
    """Un literal atómico ``(p args)``, sin anotaciones."""
    name = str(node[0])
    key = name.lower()
    if key in ctx.fluents or key in ctx.numeric:
        raise ctx.error(_("la función '{name}' se usa como predicado", name=name))
    if key in ctx.derived:
        raise ctx.error(
            _("el derivado '{name}' no puede ir en un efecto ni en el estado inicial", name=name)
        )
    if key not in ctx.predicates:
        if any(f.name.lower() == key and f.code for f in ctx.domain.functions):
            raise ctx.error(_("la función Python '{name}' no se traduce (H6)", name=name))
        raise ctx.error(_("el predicado '{name}' no está declarado", name=name))
    signature = ctx.predicates[key]
    terms, annotated = _strip_annotations(node[1:])
    if len(terms) != len(signature.parameters):
        raise ctx.error(_("'{name}' con {count} argumentos", name=name, count=len(terms)))
    result = _slist([signature.name])
    for position, term in enumerate(terms):
        written = _term(ctx, scope, term, signature.parameters[position].type)
        if position in annotated and isinstance(written, str) and written.startswith("?"):
            scope.annotations.setdefault(written, []).append(annotated[position])
        result.append(written)
    return result


def _expression(ctx: _Context, scope: _Scope, node: SExpr) -> SExpr:
    """Una expresión numérica."""
    if isinstance(node, (Code, Text)):
        raise ctx.error(_("código o texto en una expresión"))
    if isinstance(node, str):
        return _term(ctx, scope, node, None)
    if not node:
        raise ctx.error(_("expresión vacía"))
    head = word(node[0])
    if head in ("+", "-", "*", "/") and len(node) in (2, 3):
        return _slist([head, *(_expression(ctx, scope, child) for child in node[1:])])
    if head in (":pow", ":abs", ":sqrt"):
        raise ctx.error(_("'{head}' no existe en HDDL", head=str(node[0])))
    name = str(node[0])
    key = name.lower()
    if key in ctx.fluents:
        raise ctx.error(
            _("el fluente de objeto '{name}' solo se traduce en bind, '=' y assign (H5)", name=name)
        )
    function = next(
        (
            f
            for f in ctx.domain.functions
            if f.name.lower() == key and len(f.parameters) == len(node) - 1
        ),
        None,
    )
    if function is None:
        raise ctx.error(_("la función '{name}' no está declarada", name=name))
    if function.code is not None:
        raise ctx.error(_("la función Python '{name}' no se traduce (H6)", name=name))
    ctx.flags.add(":numeric-fluents")
    signature = ctx.numeric[key]
    return _slist(
        [
            signature.name,
            *(
                _term(ctx, scope, t, p.type)
                for t, p in zip(node[1:], signature.parameters, strict=True)
            ),
        ]
    )


def _fluent_term(ctx: _Context, node: SExpr) -> tuple[Signature, _Type] | None:
    if isinstance(node, SList) and node and word(node[0]) is not None:
        found = ctx.fluents.get(str(node[0]).lower())
        if found is not None and len(node) == len(found[0].parameters):  # el último es el valor
            return found
    return None


def _fluent_atom(ctx: _Context, scope: _Scope, fluent: SList, value: SExpr) -> SList:
    """H5: ``(f args)`` con valor ``value`` pasa a ``(f args value)``."""
    signature, value_type = ctx.fluents[str(fluent[0]).lower()]
    result = _slist([signature.name])
    result.extend(
        _term(ctx, scope, t, p.type) for t, p in zip(fluent[1:], signature.parameters, strict=False)
    )
    if isinstance(value, SList):
        raise ctx.error(
            _("el valor de un fluente de objeto tiene que ser una variable o una constante")
        )
    result.append(_term(ctx, scope, value, value_type))
    return result


def _condition(ctx: _Context, scope: _Scope, node: SExpr | None) -> SExpr | None:
    """Una condición (precondición, condición de una inline, de un ``when`` o el objetivo);
    ``None`` si no queda nada."""
    if node is None:
        return None
    if isinstance(node, str):
        raise ctx.error(_("'{expression}' no es una condición", expression=to_text(node)))
    if not node:
        return None
    head = word(node[0])
    if head == "and":
        parts = [c for c in (_condition(ctx, scope, child) for child in node[1:]) if c is not None]
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else _slist(["and", *parts])
    if head == "or" or head == "imply":
        ctx.flags.add(":disjunctive-preconditions")
        parts = [_condition(ctx, scope, child) or _slist(["and"]) for child in node[1:]]
        return _slist([head, *parts])
    if head == "not":
        if len(node) != 2:
            raise ctx.error(_("'not' con {count} argumentos", count=len(node) - 1))
        ctx.flags.add(":negative-preconditions")
        return _slist(["not", _condition(ctx, scope, node[1]) or _slist(["and"])])
    if head in ("exists", "forall"):
        ctx.flags.add(
            ":existential-preconditions" if head == "exists" else ":universal-preconditions"
        )
        return _quantified(ctx, scope, node, _condition)
    if head == "!":
        ctx.warn(_("los cortes '(! φ)' se quitan (H4): el HDDL admite más planes que SIADEX"))
        return _condition(ctx, scope, node[1] if len(node) == 2 else _slist(["and", *node[1:]]))
    if head == ":sortby":
        ctx.warn(_("':sortby' se quita (H4): solo cambia el orden de la búsqueda"))
        return _condition(ctx, scope, node[-1])
    if head == ":print":
        ctx.warn(_("':print' se quita (H4)"))
        return None
    if head == "bind":
        return _bind(ctx, scope, node)
    if head in COMPARISONS:
        return _comparison(ctx, scope, node)
    if _is_timed(node):
        raise ctx.error(_("una condición temporal solo puede ir en una acción durativa (H8)"))
    if head is None or head.startswith(":"):
        raise ctx.error(_("'{expression}' no es una condición", expression=to_text(node)))
    if head in ctx.derived:
        return _expand_derived(ctx, scope, node)
    return _atom(ctx, scope, node)


def _expand_derived(ctx: _Context, scope: _Scope, node: SList) -> SExpr:
    """Un predicado derivado, sustituido por su definición (HDDL no tiene derivados): sus
    parámetros, por los argumentos, y sus otras variables, cuantificadas con ``exists``."""
    name = str(node[0])
    key = name.lower()
    signature, body = ctx.derived[key]
    if key in ctx.expanding:
        raise ctx.error(
            _("el derivado '{name}' es recursivo: no se puede traducir a HDDL", name=name)
        )
    terms, annotated = _strip_annotations(node[1:])
    if len(terms) != len(signature.parameters):
        raise ctx.error(_("'{name}' con {count} argumentos", name=name, count=len(terms)))
    arguments: list[SExpr] = []
    for position, (term, parameter) in enumerate(zip(terms, signature.parameters, strict=True)):
        written = _term(ctx, scope, term, parameter.type)
        if position in annotated and isinstance(written, str) and written.startswith("?"):
            scope.annotations.setdefault(written, []).append(annotated[position])
        arguments.append(written)
    inner = _Scope(fixed={p.name: p.type for p in signature.parameters})
    ctx.expanding.append(key)
    try:
        expanded = _condition(ctx, inner, body) or _slist(["and"])
    finally:
        ctx.expanding.pop()
    avoid = set(scope.fixed) | set(scope.order) | {v for level in scope.quantified for v in level}
    avoid |= {a for a in arguments if isinstance(a, str) and a.startswith("?")}
    renames: dict[str, SExpr] = {
        p.name: a for p, a in zip(signature.parameters, arguments, strict=True)
    }
    types = _infer(ctx, inner)
    fresh: list[tuple[str, str]] = []
    for variable in inner.order:
        new = variable
        while new in avoid or new in {f for _v, f in fresh}:
            new += "_"
        renames[variable] = new
        fresh.append((variable, new))
    expanded = _substitute(expanded, renames, avoid | {f for _v, f in fresh})
    if fresh:
        ctx.flags.add(":existential-preconditions")
        typed = [part for v, f in fresh for part in (f, "-", _type_name(ctx, types[v]))]
        expanded = _slist(["exists", _slist(typed), expanded])
    return expanded


def _quantified(ctx: _Context, scope: _Scope, node: SList, inner: Any) -> SList:
    if len(node) != 3 or not isinstance(node[1], SList):
        raise ctx.error(_("'{head}' mal formado", head=str(node[0])))
    variables, annotated = _strip_annotations(list(node[1]))
    typed: list[SExpr] = []
    names = set()
    for position, item in enumerate(variables):
        variable = _variable(str(item), ctx.where)
        names.add(variable)
        typed.extend([variable, "-", _type_name(ctx, annotated.get(position, "object"))])
    scope.quantified.append(names)
    try:
        body = inner(ctx, scope, node[2]) or _slist(["and"])
    finally:
        scope.quantified.pop()
    return _slist([str(node[0]).lower(), _slist(typed), body])


def _type_name(ctx: _Context, type_: _Type) -> str:
    if isinstance(type_, tuple):
        return "(either " + " ".join(ctx.names(t) for t in type_) + ")"
    return ctx.names(type_)


def _bind(ctx: _Context, scope: _Scope, node: SList) -> SExpr:
    """H5: ``(bind ?v (f args))``."""
    if len(node) != 3 or not isinstance(node[1], str) or not node[1].startswith("?"):
        raise ctx.error(_("se esperaba (bind ?v expresión)"))
    if _fluent_term(ctx, node[2]) is not None:
        assert isinstance(node[2], SList)
        return _fluent_atom(ctx, scope, node[2], node[1])
    raise ctx.error(_("'bind' con un valor numérico solo se podría traducir a HDDL 2.1 (H5)"))


def _comparison(ctx: _Context, scope: _Scope, node: SList) -> SExpr:
    head = word(node[0])
    if len(node) != 3:
        raise ctx.error(
            _("'{head}' con {count} argumentos", head=str(node[0]), count=len(node) - 1)
        )
    left, right = node[1], node[2]
    if head in ("=", "!=", "<>"):
        for fluent, value in ((left, right), (right, left)):
            if _fluent_term(ctx, fluent) is not None:
                assert isinstance(fluent, SList)
                atom = _fluent_atom(ctx, scope, fluent, value)
                if head == "=":
                    return atom
                ctx.flags.add(":negative-preconditions")
                return _slist(["not", atom])
        if (
            not isinstance(left, SList)
            and not isinstance(right, SList)
            and not (is_number(left) and is_number(right))
        ):
            ctx.flags.add(":equality")
            equality = _slist(["=", _term(ctx, scope, left, None), _term(ctx, scope, right, None)])
            if head == "=":
                return equality
            ctx.flags.add(":negative-preconditions")
            return _slist(["not", equality])
    for side in (left, right):
        if isinstance(side, SList) and _fluent_term(ctx, side) is not None:
            raise ctx.error(
                _(
                    "el fluente de objeto '{name}' solo se traduce en bind, '=' y assign (H5)",
                    name=str(side[0]),
                )
            )
    ctx.flags.add(":numeric-fluents")
    comparison = _slist(
        [
            "=" if head in ("!=", "<>") else str(head),
            _expression(ctx, scope, left),
            _expression(ctx, scope, right),
        ]
    )
    if head in ("!=", "<>"):
        return _slist(["not", comparison])
    return comparison


def _effect(ctx: _Context, scope: _Scope, node: SExpr | None) -> SExpr | None:
    """Un efecto; ``None`` si no queda nada."""
    if node is None:
        return None
    if not isinstance(node, SList) or isinstance(node, (Code, Text)):
        raise ctx.error(_("'{expression}' no es un efecto", expression=to_text(node)))
    if not node:
        return None
    head = word(node[0])
    if head == "and":
        parts = [e for e in (_effect(ctx, scope, child) for child in node[1:]) if e is not None]
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else _slist(["and", *parts])
    if head == "forall":
        ctx.flags.add(":conditional-effects")
        return _quantified(ctx, scope, node, _effect)
    if head == "when":
        if len(node) != 3:
            raise ctx.error(_("'when' mal formado"))
        ctx.flags.add(":conditional-effects")
        condition = _condition(ctx, scope, node[1])
        effect = _effect(ctx, scope, node[2])
        if effect is None:
            return None
        return effect if condition is None else _slist(["when", condition, effect])
    if head == "not":
        inner = node[1] if len(node) == 2 else None
        if isinstance(inner, SList) and inner and word(inner[0]) == ":maintain":
            return _slist(["not", _protection(ctx, scope, inner)])
        if not isinstance(inner, SList) or not inner:
            raise ctx.error(_("'not' mal formado en un efecto"))
        return _slist(["not", _atom(ctx, scope, inner)])
    if head == ":maintain":
        protection = _protection(ctx, scope, node)
        literal = _atom(ctx, scope, node[1])  # type: ignore[arg-type]
        return _slist(["and", literal, protection])
    if head in _NUMERIC_EFFECTS:
        return _numeric_effect(ctx, scope, node)
    if _is_timed(node):
        raise ctx.error(_("un efecto temporal solo puede ir en una acción durativa (H8)"))
    if head is None or head.startswith(":"):
        raise ctx.error(_("'{expression}' no es un efecto", expression=to_text(node)))
    return _atom(ctx, scope, node)


def _protection(ctx: _Context, scope: _Scope, node: SList) -> SList:
    """H7: el literal de protección de ``(:maintain (P args))``."""
    if len(node) != 2 or not isinstance(node[1], SList) or not node[1]:
        raise ctx.error(_("se esperaba (:maintain (p …))"))
    atom = _atom(ctx, scope, node[1])
    key = str(atom[0]).lower()
    if key not in ctx.protected:
        if ctx.frozen:
            raise ctx.error(_("':maintain' que el dominio no tenía"))
        signature = ctx.predicates[key]
        ctx.protected[key] = Signature(
            PROTECTED_PREFIX + signature.name, signature.parameters, None, 0
        )
    return _slist([ctx.protected[key].name, *atom[1:]])


def _numeric_effect(ctx: _Context, scope: _Scope, node: SList) -> SExpr:
    head = word(node[0])
    if len(node) != 3:
        raise ctx.error(_("'{head}' mal formado", head=str(node[0])))
    if _fluent_term(ctx, node[1]) is not None:
        if head != "assign":
            raise ctx.error(_("'{head}' sobre un fluente de objeto", head=str(node[0])))
        assert isinstance(node[1], SList)
        # H5: se borra el valor anterior (cualquiera) y se añade el nuevo.
        signature, value_type = ctx.fluents[str(node[1][0]).lower()]
        added = _fluent_atom(ctx, scope, node[1], node[2])
        taken = (
            set(scope.fixed) | set(scope.order) | {v for level in scope.quantified for v in level}
        )
        old = "?hddl_old"
        while old in taken:
            old += "_"
        deleted = _slist([*added[:-1], old])
        ctx.flags.update({":conditional-effects", ":negative-preconditions"})
        clear = _slist(
            [
                "forall",
                _slist([old, "-", _type_name(ctx, value_type)]),
                _slist(["when", deleted, _slist(["not", deleted])]),
            ]
        )
        return _slist(["and", clear, added])
    ctx.flags.add(":numeric-fluents")
    target = node[1]
    if not isinstance(target, SList):
        raise ctx.error(_("'{head}' necesita un fluente", head=str(node[0])))
    return _slist([str(head), _expression(ctx, scope, target), _expression(ctx, scope, node[2])])


# --- Redes ------------------------------------------------------------------------------------


@dataclass
class _Network:
    subtasks: list[SList]
    ordering: list[tuple[int, int]]
    total: bool


def _network(
    ctx: _Context, scope: _Scope, root: Node, inline_names: list[str] | None
) -> tuple[_Network, list[tuple[Node, str]]]:
    """H2–H3: las subtareas (con las inlines como acciones) y los órdenes de una red. Con
    ``inline_names``, las acciones de las inlines ya tienen nombre (en orden)."""
    pending_inlines: list[tuple[Node, str]] = []
    subtasks: list[SList] = []
    index_of: dict[int, int] = {}
    warned_parallel = False
    for node in root.nodes():
        if node.constraints:
            raise ctx.error(
                _(
                    "las restricciones temporales de las redes no se pueden escribir en HDDL 2.1 "
                    "(H8)"
                )
            )
        if node.immediate:
            ctx.warn(_("'! t' se traduce como un orden normal (H2): se pierde la inmediatez"))
        if (
            node.kind == "parallel"
            and len([c for c in node.children if any(True for _l in c.leaves())]) > 1
            and not warned_parallel
        ):
            ctx.warn(
                _("'[ ]' pasa a un orden parcial (H2): el HDDL admite órdenes que SIADEX no prueba")
            )
            warned_parallel = True
    for leaf in root.leaves():
        if leaf.kind == "achieve":
            raise ctx.error(_("':achieve' no se traduce (SIADEX no lo implementa)"))
        if leaf.kind == "inline":
            if leaf.condition is None and leaf.effect is None:
                continue  # una inline vacía no hace nada
            if leaf.cut and leaf.effect is None:
                continue  # :!inline sin efecto: nunca falla y no cambia nada
            if inline_names is None:
                name = f"{INLINE_PREFIX}{len(ctx.inline_actions) + len(pending_inlines) + 1}"
            else:
                if not inline_names:
                    raise ctx.error(_("la red no casa con la del dominio traducido"))
                name = inline_names.pop(0)
            pending_inlines.append((leaf, name))
            index_of[id(leaf)] = len(subtasks)
            subtasks.append(_slist([name]))  # los argumentos, cuando se sepan las variables
            continue
        assert leaf.task is not None
        index_of[id(leaf)] = len(subtasks)
        subtasks.append(_subtask(ctx, scope, leaf.task))
    ordering: set[tuple[int, int]] = set()

    def ends(node: Node, last: bool) -> list[int]:
        if node.kind in ("task", "inline", "achieve"):
            return [index_of[id(node)]] if id(node) in index_of else []
        children = [c for c in node.children if any(id(leaf) in index_of for leaf in c.leaves())]
        if not children:
            return []
        if node.kind == "sequence":
            return ends(children[-1] if last else children[0], last)
        return [i for child in children for i in ends(child, last)]

    for node in root.nodes():
        if node.kind != "sequence":
            continue
        children = [c for c in node.children if any(id(leaf) in index_of for leaf in c.leaves())]
        for before, after in zip(children, children[1:], strict=False):
            ordering.update((a, b) for a in ends(before, True) for b in ends(after, False))
    size = len(subtasks)
    closure: list[set[int]] = [set() for _i in range(size)]
    for a, b in ordering:
        closure[a].add(b)
    for k in range(size):
        for i in range(size):
            if k in closure[i]:
                closure[i] |= closure[k]
    total = all(j in closure[i] for i in range(size) for j in range(i + 1, size))
    return _Network(subtasks, sorted(ordering), total), pending_inlines


def _subtask(ctx: _Context, scope: _Scope, task: SList) -> SList:
    name = str(task[0])
    key = name.lower()
    if key in ctx.tasks:
        parameters = ctx.tasks[key]
    elif key in ctx.actions:
        parameters = ctx.actions[key]
    else:
        raise ctx.error(_("la tarea '{name}' no está declarada", name=name))
    terms, annotated = _strip_annotations(task[1:])
    if len(terms) != len(parameters):
        raise ctx.error(_("'{name}' con {count} argumentos", name=name, count=len(terms)))
    result = _slist([ctx.names(name)])
    for position, term in enumerate(terms):
        written = _term(ctx, scope, term, parameters[position].type, subtask=True)
        if position in annotated and isinstance(written, str) and written.startswith("?"):
            scope.annotations.setdefault(written, []).append(annotated[position])
        result.append(written)
    return result


def _infer(ctx: _Context, scope: _Scope) -> dict[str, _Type]:
    """H1: el tipo de cada variable libre: el más estrecho de sus anotaciones o, si no tiene,
    de las firmas donde aparece (las de las subtareas primero, si no hay uno más estrecho)."""
    result: dict[str, _Type] = {}
    for variable, declared in scope.fixed.items():
        found = ctx.types.narrowest([declared, *scope.annotations.get(variable, [])])
        result[variable] = found if found is not None else declared
    for variable in scope.order:
        annotations = scope.annotations.get(variable, [])
        uses = scope.subtask_uses.get(variable, []) + scope.uses.get(variable, [])
        candidates = annotations or uses
        found = ctx.types.narrowest(candidates) if candidates else "object"
        if found is None:
            found = (scope.subtask_uses.get(variable) or candidates)[0]
        result[variable] = found
    return result


def _inline_action(
    ctx: _Context,
    leaf: Node,
    types: dict[str, _Type],
    objects: Mapping[str, tuple[str, _Type]] | None = None,
) -> tuple[list[TypedName], list[str], SExpr | None, SExpr | None]:
    """H3: los parámetros, los argumentos, la precondición y el efecto de la acción de una
    inline. En la red objetivo, los objetos del problema (``objects``: de cada nombre en
    minúsculas, su grafía y su tipo) también pasan a parámetros: el dominio no los conoce."""
    inner = _Scope(fixed=dict(types))
    condition = _condition(ctx, inner, leaf.condition)
    effect = _effect(ctx, inner, leaf.effect)
    variables: list[str] = []
    for node in (condition, effect):
        for variable in _free_variables(node):
            if variable not in variables:
                variables.append(variable)
    parameters = [TypedName(v, types.get(v, "object"), 0) for v in variables]
    arguments = list(variables)
    if objects:
        renames: dict[str, str] = {}
        for node in (condition, effect):
            for atom in _atoms_in(node):
                if atom.lower() in objects and atom.lower() not in renames:
                    variable = "?" + atom.lower()
                    while variable in variables or variable in renames.values():
                        variable += "_"
                    renames[atom.lower()] = variable
                    spelling, type_ = objects[atom.lower()]
                    parameters.append(TypedName(variable, type_, 0))
                    arguments.append(spelling)
        condition, effect = _rename_atoms(condition, renames), _rename_atoms(effect, renames)
    if leaf.cut:
        ctx.flags.add(":conditional-effects")
        if effect is not None and condition is not None:
            effect = _slist(["when", condition, effect])
        condition = None
    return parameters, arguments, condition, effect


def _atoms_in(node: SExpr | None) -> list[str]:
    if node is None:
        return []
    if isinstance(node, str):
        return [] if node.startswith("?") or is_number(node) else [node]
    return [atom for child in node[1:] for atom in _atoms_in(child)] if node else []


def _rename_atoms(node: SExpr | None, renames: Mapping[str, str]) -> SExpr | None:
    if node is None or not renames:
        return node
    if isinstance(node, str):
        return renames.get(node.lower(), node)
    if not node:
        return node
    return _slist([node[0], *(_rename_atoms(child, renames) or _slist([]) for child in node[1:])])


def _free_variables(node: SExpr | None, bound: frozenset[str] = frozenset()) -> list[str]:
    if node is None:
        return []
    if isinstance(node, str):
        return [node] if node.startswith("?") and node not in bound else []
    if (
        node
        and word(node[0]) in ("forall", "exists")
        and len(node) == 3
        and isinstance(node[1], SList)
    ):
        inner = bound | {v for v in node[1] if isinstance(v, str) and v.startswith("?")}
        return _free_variables(node[2], frozenset(inner))
    result: list[str] = []
    for child in node:
        for variable in _free_variables(child, bound):
            if variable not in result:
                result.append(variable)
    return result


# --- Dominio ----------------------------------------------------------------------------------


def _prepare(domain: HPDLDomain | str) -> HPDLDomain:
    return read_hpdl_domain(domain) if isinstance(domain, str) else domain


def translate_hpdl_domain(
    domain: HPDLDomain | str,
    *,
    problems: Sequence[HPDLProblem | str] | Mapping[str, HPDLProblem | str] = (),
    mapping: HDDLMap | None = None,
) -> tuple[str, HDDLMap]:
    """Traduce un dominio HPDL a HDDL; devuelve el texto y el mapa. ``problems`` son los
    problemas que lo van a usar (una lista o un diccionario con su clave en el mapa; por
    defecto, su nombre): las inlines de sus redes son acciones del dominio (H3)."""
    model = _prepare(domain)
    result = mapping or HDDLMap()
    ctx = _Context(model, result)
    _declare(ctx)
    actions = [_write_action(ctx, action) for action in model.actions]
    tasks = [_write_task(ctx, task) for task in model.tasks]
    named = (
        list(problems.items()) if isinstance(problems, Mapping) else [(None, p) for p in problems]
    )
    for key, problem in named:
        parsed = read_hpdl_problem(problem) if isinstance(problem, str) else problem
        _problem_network(ctx, parsed, key or parsed.name)
    inline = [_write_inline(ctx, *entry) for entry in ctx.inline_actions]
    result.inline_actions = [entry[0] for entry in ctx.inline_actions]
    # H7: las acciones que borran un predicado protegido exigen que no lo esté.
    if ctx.protected:
        actions = [_write_action(ctx, action) for action in model.actions]
        inline = [_write_inline(ctx, *entry) for entry in ctx.inline_actions]
    result.auxiliary_predicates = sorted(s.name for s in ctx.protected.values())
    result.fluents = sorted(signature.name for signature, _t in ctx.fluents.values())
    return _write_domain(ctx, actions + inline, tasks), result


def _declare(ctx: _Context) -> None:
    model = ctx.domain
    if model.pyinit is not None:
        raise TranslationError(_("':PyInit' no se traduce (H6)"))
    _customization(ctx, model.customization)
    names = ctx.names
    names.declare(model.name, _("el dominio"))
    for typed in model.types:
        names.declare(typed.name, ":types")
        for parent in typed.type if isinstance(typed.type, tuple) else (typed.type,):
            names.declare(parent, ":types")
    for constant in model.constants:
        names.declare(constant.name, ":constants")
    for predicate in model.predicates:
        ctx.predicates[names.declare(predicate.name, ":predicates").lower()] = Signature(
            names(predicate.name), _typed(ctx, predicate.parameters), None, predicate.offset
        )
    for derived in model.derived:
        if derived.code is not None:
            raise TranslationError(
                _("{name}: los derivados con código Python no se traducen (H6)", name=derived.name)
            )
        # HDDL no tiene derivados: se sustituyen por su definición donde se usan (y no se
        # declaran como predicados, aunque el HPDL lo haga, como en PDDL).
        key = names.declare(derived.name, ":derived").lower()
        ctx.predicates.pop(key, None)
        ctx.derived[key] = (
            Signature(names(derived.name), _typed(ctx, derived.parameters), None, derived.offset),
            derived.body,
        )
    for function in model.functions:
        if function.code is not None:
            raise TranslationError(
                _("{name}: las funciones con código Python no se traducen (H6)", name=function.name)
            )
        key = names.declare(function.name, ":functions").lower()
        signature = Signature(
            names(function.name), _typed(ctx, function.parameters), None, function.offset
        )
        if function.type == "number":
            ctx.numeric[key] = signature
        else:
            # H5: el fluente de objeto pasa a un predicado con el valor como último argumento.
            value = TypedName("?value", function.type, 0)
            ctx.fluents[key] = (
                Signature(signature.name, (*signature.parameters, value), None, 0),
                function.type,
            )
            ctx.predicates[key] = ctx.fluents[key][0]
    for action in model.actions:
        ctx.actions[names.declare(action.name, ":action").lower()] = _typed(ctx, action.parameters)
    for task in model.tasks:
        ctx.tasks[names.declare(task.name, ":task").lower()] = _typed(ctx, task.parameters)


def _typed(ctx: _Context, items: Sequence[TypedName]) -> tuple[TypedName, ...]:
    return tuple(
        TypedName(
            _variable(t.name, ctx.where) if t.name.startswith("?") else t.name, t.type, t.offset
        )
        for t in items
    )


_HORIZON_KEYS = {":time-horizon-limit", ":time-horizon-relative"}


def _customization(ctx: _Context, items: Sequence[SExpr]) -> None:
    """``:customization``: el horizonte solo limita la búsqueda de SIADEX y se quita, con un
    aviso; lo demás (la unidad de tiempo, su origen y el formato de las fechas) cambia el
    significado de los números y da error."""
    for item in items:
        key = word(item[1]) if isinstance(item, SList) and len(item) == 3 else None
        if key not in _HORIZON_KEYS:
            raise TranslationError(
                _(
                    "':customization' con '{key}' no se traduce: cambia el significado de los "
                    "tiempos (H8)",
                    key=to_text(item),
                )
            )
        ctx.warn(_("el horizonte de ':customization' se quita (H8): solo limita la búsqueda"))


def _write_durative(ctx: _Context, action: HAction) -> str:
    """Fase 3: una acción durativa. Una condición sin tiempo es ``at start``; ``(between at
    start and at end φ)`` es ``over all``."""
    ctx.where = action.name
    parameters = ctx.actions[action.name.lower()]
    scope = _Scope(fixed={p.name: p.type for p in parameters})
    durations: list[SExpr] = []
    for constraint in _conjuncts_of(action.duration):
        if not (
            isinstance(constraint, SList)
            and len(constraint) == 3
            and word(constraint[0]) in ("=", "<=", ">=", "<", ">")
            and word(constraint[1]) == "?duration"
        ):
            raise ctx.error(_("duración que no se sabe traducir"))
        durations.append(
            _slist([str(constraint[0]), "?duration", _expression(ctx, scope, constraint[2])])
        )
    conditions: list[SExpr] = []
    for item in _conjuncts_of(action.precondition):
        when, body = _time_of(ctx, item, condition=True)
        translated = _condition(ctx, scope, body)
        if translated is not None:
            conditions.append(_slist([*when, translated]))
    effects: list[SExpr] = []
    for item in _conjuncts_of(action.effect):
        when, body = _time_of(ctx, item, condition=False)
        translated = _effect(ctx, scope, body)
        if translated is None:
            continue
        for part in _conjuncts_of(translated):
            if isinstance(part, SList) and part and part[0] in ("when", "forall"):
                raise ctx.error(_("efectos condicionales en una acción durativa"))
            if (
                ctx.protected
                and isinstance(part, SList)
                and part[:1] == ["not"]
                and str(part[1][0]).lower() in ctx.protected
            ):
                raise ctx.error(
                    _("una acción durativa que borra un predicado con ':maintain' (H7)")
                )
            effects.append(_slist([*when, part]))
    free = [v for v in scope.order if v not in scope.fixed]
    if free:
        raise ctx.error(
            _("la variable '{name}' no es un parámetro de la acción durativa", name=free[0])
        )
    ctx.flags.add(":durative-actions")
    ctx.where = ""
    name = ctx.names(action.name)
    lines = [f"  (:durative-action {name}", f"    :parameters ({_typed_text(ctx, parameters)})"]
    duration = durations[0] if len(durations) == 1 else _slist(["and", *durations])
    lines.append(f"    :duration {_text(duration) if durations else '()'}")
    if conditions:
        condition = conditions[0] if len(conditions) == 1 else _slist(["and", *conditions])
        lines.append(f"    :condition {_formula_text(condition, '    ')}")
    effect = effects[0] if len(effects) == 1 else _slist(["and", *effects])
    lines.append(f"    :effect {_formula_text(effect if effects else _slist(['and']), '    ')}")
    lines.append("  )")
    return "\n".join(lines)


def _conjuncts_of(node: SExpr | None) -> list[SExpr]:
    if node is None or (isinstance(node, SList) and not node):
        return []
    if isinstance(node, SList) and word(node[0]) == "and":
        return [c for child in node[1:] for c in _conjuncts_of(child)]
    return [node]


def _time_of(ctx: _Context, item: SExpr, *, condition: bool) -> tuple[list[str], SExpr]:
    """El momento de una condición o un efecto de una acción durativa y su cuerpo."""
    if isinstance(item, SList) and item:
        head = word(item[0])
        if head == "at" and len(item) == 3 and word(item[1]) in ("start", "end"):
            return ["at", str(item[1]).lower()], item[2]
        if condition and head == "over" and len(item) == 3 and word(item[1]) == "all":
            return ["over", "all"], item[2]
        words = [word(w) for w in item[1:6]]
        if (
            condition
            and head == "between"
            and len(item) == 7
            and words == ["at", "start", "and", "at", "end"]
        ):
            return ["over", "all"], item[6]
        if _is_timed(item):
            raise ctx.error(
                _("'{expression}': ese momento no se sabe traducir", expression=to_text(item))
            )
    if condition:
        return ["at", "start"], item
    raise ctx.error(_("un efecto sin momento ('at start' o 'at end') en una acción durativa"))


def _write_action(ctx: _Context, action: HAction) -> str:
    if action.durative:
        return _write_durative(ctx, action)
    ctx.where = action.name
    parameters = ctx.actions[action.name.lower()]
    scope = _Scope(fixed={p.name: p.type for p in parameters})
    precondition = _condition(ctx, scope, action.precondition)
    effect = _unguarded(_effect(ctx, scope, action.effect))
    precondition = _protect(ctx, precondition, effect)
    free = [v for v in scope.order if v not in scope.fixed]
    if free:
        used_in_effect = set(_free_variables(effect)) & set(free)
        if used_in_effect:
            raise ctx.error(
                _(
                    "la variable '{name}' se liga en la precondición y se usa en el efecto: en "
                    "HDDL "
                    "tendría que ser un parámetro",
                    name=sorted(used_in_effect)[0],
                )
            )
        types = _infer(ctx, scope)
        typed = _slist([part for v in free for part in (v, "-", _type_name(ctx, types[v]))])
        ctx.flags.add(":existential-preconditions")
        precondition = _slist(["exists", typed, precondition or _slist(["and"])])
    ctx.where = ""
    return _action_text(ctx, ctx.names(action.name), parameters, precondition, effect)


def _unguarded(effect: SExpr | None) -> SExpr | None:
    """Deshace el rodeo de T4 (que la traducción a HPDL pone por un fallo de SIADEX), que en
    PDDL no cambia nada y que pandaPIparser no lee (``=`` en la condición de un ``when``):
    ``(when (not L) L)`` pasa a ``L``, y un borrado condicionado a no ser el hecho de una
    adición incondicional del mismo predicado, ``(when (not (= t u)) (not (p t)))``, a
    ``(not (p t))`` (en PDDL, la adición gana)."""
    if not isinstance(effect, SList) or not effect:
        return effect
    items = list(effect[1:]) if effect[0] == "and" else [effect]

    def atom(node: SExpr) -> bool:
        return (
            isinstance(node, SList)
            and bool(node)
            and node[0] not in ("and", "not", "when", "forall")
        )

    result: list[SExpr] = []
    for item in items:
        if (
            isinstance(item, SList)
            and len(item) == 3
            and item[0] == "when"
            and atom(item[2])
            and item[1] == _slist(["not", item[2]])
        ):
            item = item[2]
        result.append(item)
    adds = {tuple(item) for item in result if isinstance(item, SList) and atom(item)}

    def guards_an_add(guard: SExpr, target: SList) -> bool:
        """Si ``guard`` es ``(not (= t u))`` (o con un ``and`` de igualdades) y el borrado,
        con t por u, es una de las adiciones."""
        if not (isinstance(guard, SList) and len(guard) == 2 and guard[0] == "not"):
            return False
        inner = guard[1]
        equalities = (
            list(inner[1:]) if isinstance(inner, SList) and inner[:1] == ["and"] else [inner]
        )
        substitution: dict[str, SExpr] = {}
        for equality in equalities:
            if not (isinstance(equality, SList) and len(equality) == 3 and equality[0] == "="):
                return False
            substitution[str(equality[1])] = equality[2]
        replaced = tuple(substitution.get(t, t) if isinstance(t, str) else t for t in target)
        return replaced in adds

    for index, item in enumerate(result):
        if not (isinstance(item, SList) and len(item) == 3 and item[0] == "when"):
            continue
        condition, deleted = item[1], item[2]
        if not (isinstance(deleted, SList) and len(deleted) == 2 and deleted[0] == "not"):
            continue
        target = deleted[1]
        if not (isinstance(target, SList) and atom(target)):
            continue
        guards = (
            list(condition[1:])
            if isinstance(condition, SList) and condition[:1] == ["and"]
            else [condition]
        )
        if all(guards_an_add(guard, target) for guard in guards):
            result[index] = deleted
    return result[0] if len(result) == 1 else _slist(["and", *result])


def _protect(ctx: _Context, precondition: SExpr | None, effect: SExpr | None) -> SExpr | None:
    """H7: un borrado de un predicado protegido exige que el hecho no esté protegido."""
    if not ctx.protected or effect is None:
        return precondition
    extra: list[SExpr] = []

    def visit(node: SExpr, conditional: bool) -> None:
        if not isinstance(node, SList) or not node:
            return
        head = word(node[0])
        if head == "and":
            for child in node[1:]:
                visit(child, conditional)
        elif head in ("when", "forall"):
            visit(node[2], True)
        elif head == "not" and isinstance(node[1], SList) and node[1]:
            atom = node[1]
            key = str(atom[0]).lower()
            if key in ctx.protected:
                if conditional:
                    raise ctx.error(
                        _(
                            "un borrado condicional de un predicado con ':maintain' no se sabe "
                            "traducir (H7)"
                        )
                    )
                extra.append(_slist(["not", _slist([ctx.protected[key].name, *atom[1:]])]))

    visit(effect, False)
    if not extra:
        return precondition
    ctx.flags.add(":negative-preconditions")
    parts = [*([precondition] if precondition is not None else []), *extra]
    return parts[0] if len(parts) == 1 else _slist(["and", *parts])


def _write_inline(
    ctx: _Context,
    name: str,
    parameters: list[TypedName],
    condition: SExpr | None,
    effect: SExpr | None,
) -> str:
    ctx.where = name
    effect = _unguarded(effect)
    condition = _protect(ctx, condition, effect)
    ctx.where = ""
    return _action_text(ctx, name, parameters, condition, effect)


def _action_text(
    ctx: _Context,
    name: str,
    parameters: Sequence[TypedName],
    precondition: SExpr | None,
    effect: SExpr | None,
) -> str:
    lines = [f"  (:action {name}", f"    :parameters ({_typed_text(ctx, parameters)})"]
    if precondition is not None:
        lines.append(f"    :precondition {_formula_text(precondition, '    ')}")
    lines.append(
        f"    :effect {_formula_text(effect if effect is not None else _slist(['and']), '    ')}"
    )
    lines.append("  )")
    return "\n".join(lines)


def _write_task(ctx: _Context, task: HTask) -> list[str]:
    """H1: los métodos de una tarea (la declaración de la tarea va aparte)."""
    if task.cut:
        ctx.warn(
            _("el corte de los métodos '(! …)' se quita (H4): el HDDL admite más planes que SIADEX")
        )
    if task.random:
        ctx.warn(_("':random' se quita (H4): los métodos se prueban en cualquier orden"))
    taken: set[str] = set()
    return [_write_method(ctx, task, method, taken) for method in task.methods]


def _write_method(ctx: _Context, task: HTask, method: HMethod, taken: set[str]) -> str:
    task_name = ctx.names(task.name)
    base = f"{task_name}{METHOD_SEPARATOR}{method.name}"
    _check_name(base, task_name)
    name = base
    number = 2
    while name.lower() in taken:
        name = f"{base}_{number}"
        number += 1
    taken.add(name.lower())
    ctx.mapping.methods[name] = [task_name, method.name]
    ctx.where = f"{task_name}/{method.name}"
    parameters = ctx.tasks[task.name.lower()]
    scope = _Scope(fixed={p.name: p.type for p in parameters})
    precondition = _condition(ctx, scope, method.precondition)
    network, inlines = _network(ctx, scope, method.network, None)
    # Las variables de las inlines también son del método.
    for leaf, _name in inlines:
        probe = _Scope(
            fixed=dict(scope.fixed),
            order=scope.order,
            annotations=scope.annotations,
            uses=scope.uses,
            subtask_uses=scope.subtask_uses,
        )
        _condition(ctx, probe, leaf.condition)
        _effect(ctx, probe, leaf.effect)
    types = _infer(ctx, scope)
    for leaf, inline_name in inlines:
        inline_parameters, arguments, condition, effect = _inline_action(ctx, leaf, types)
        ctx.inline_actions.append((inline_name, inline_parameters, condition, effect))
        _fill_inline(network, inline_name, arguments)
    if precondition is not None:
        ctx.flags.add(":method-preconditions")
    variables = [TypedName(p.name, types[p.name], 0) for p in parameters]
    variables += [TypedName(v, types[v], 0) for v in scope.order]
    lines = [
        f"  (:method {name}",
        f"    :parameters ({_typed_text(ctx, variables)})",
        f"    :task ({' '.join([task_name, *(p.name for p in parameters)])})",
    ]
    if precondition is not None:
        lines.append(f"    :precondition {_formula_text(precondition, '    ')}")
    lines.extend(_network_lines(network, "    "))
    lines.append("  )")
    ctx.where = ""
    return "\n".join(lines)


def _fill_inline(network: _Network, name: str, arguments: Sequence[str]) -> None:
    for subtask in network.subtasks:
        if len(subtask) == 1 and subtask[0] == name:
            subtask.extend(arguments)
            return


def _network_lines(network: _Network, indent: str) -> list[str]:
    if not network.subtasks:
        return [f"{indent}:subtasks ()"]
    if network.total:
        body = " ".join(_text(s) for s in network.subtasks)
        return [f"{indent}:ordered-subtasks (and {body})"]
    subtasks = " ".join(f"(task{i} {_text(s)})" for i, s in enumerate(network.subtasks))
    lines = [f"{indent}:subtasks (and {subtasks})"]
    if network.ordering:
        pairs = " ".join(f"(< task{a} task{b})" for a, b in network.ordering)
        lines.append(f"{indent}:ordering (and {pairs})")
    return lines


def _text(node: SExpr) -> str:
    return node if isinstance(node, str) else "(" + " ".join(_text(c) for c in node) + ")"


def _formula_text(node: SExpr, indent: str) -> str:
    if isinstance(node, SList) and len(node) > 2 and node[0] == "and":
        inner = indent + "  "
        return "(and\n" + "\n".join(inner + _text(c) for c in node[1:]) + "\n" + indent + ")"
    return _text(node)


def _typed_text(ctx: _Context, items: Sequence[TypedName]) -> str:
    return " ".join(f"{t.name} - {_type_name(ctx, t.type)}" for t in items)


def _requirements(ctx: _Context) -> list[str]:
    """H10: los requisitos de HPDL que pasan, más los que exige lo escrito."""
    result: list[str] = [":hierarchy"]
    for requirement in ctx.domain.requirements:
        if requirement in _DROPPED:
            continue
        if requirement not in _SAME:
            raise TranslationError(
                _("el requisito '{requirement}' no se sabe traducir", requirement=requirement)
            )
        if requirement not in result:
            result.append(requirement)
    if ctx.domain.types:
        ctx.flags.add(":typing")
    if ctx.numeric:
        ctx.flags.add(":numeric-fluents")
    for flag in sorted(ctx.flags):
        if flag not in result:
            result.append(flag)
    return result


def _write_domain(ctx: _Context, actions: list[str], tasks: list[list[str]]) -> str:
    model = ctx.domain
    names = ctx.names
    lines = [
        f"(define (domain {names(model.name)})",
        "  (:requirements " + " ".join(_requirements(ctx)) + ")",
    ]
    if model.types:
        lines.append("  (:types")
        declared = {t.name.lower() for t in model.types}
        for typed in model.types:
            for parent in typed.type if isinstance(typed.type, tuple) else (typed.type,):
                lines.append(f"    {names(typed.name)} - {names(parent)}")
        for typed in model.types:  # los supertipos que no se declaran, como subtipos de object
            for parent in typed.type if isinstance(typed.type, tuple) else (typed.type,):
                if parent.lower() not in declared and parent.lower() != "object":
                    declared.add(parent.lower())
                    lines.append(f"    {names(parent)} - object")
        lines.append("  )")
    if model.constants:
        lines.append("  (:constants")
        lines.extend(f"    {names(c.name)} - {_type_name(ctx, c.type)}" for c in model.constants)
        lines.append("  )")
    predicates = [*ctx.predicates.values(), *ctx.protected.values()]
    lines.append("  (:predicates")
    for signature in predicates:
        parameters = _typed_text(ctx, signature.parameters)
        lines.append(f"    ({signature.name}{' ' + parameters if parameters else ''})")
    lines.append("  )")
    if ctx.numeric:
        lines.append("  (:functions")
        for signature in ctx.numeric.values():
            parameters = _typed_text(ctx, signature.parameters)
            lines.append(f"    ({signature.name}{' ' + parameters if parameters else ''}) - number")
        lines.append("  )")
    for task in model.tasks:
        parameters = _typed_text(ctx, ctx.tasks[task.name.lower()])
        lines.append(f"  (:task {names(task.name)} :parameters ({parameters}))")
    for methods in tasks:
        lines.extend(methods)
    lines.extend(actions)
    lines.append(")")
    return "\n".join(lines) + "\n"


# --- Problemas --------------------------------------------------------------------------------


def _problem_network(ctx: _Context, problem: HPDLProblem, key: str) -> None:
    """Las acciones de las inlines de la red objetivo, y los tipos de sus variables (y si el
    problema tiene ventanas temporales, que el dominio declara)."""
    for fact in problem.init:
        if (
            isinstance(fact, SList)
            and fact
            and (
                word(fact[0]) == "between"
                or (word(fact[0]) == "at" and len(fact) == 3 and is_number(fact[1]))
            )
        ):
            ctx.flags.update({":timed-initial-literals", ":durative-actions"})
    if problem.tasks_goal is None:
        return
    ctx.where = f"{key}: :tasks-goal"
    scope = _Scope()
    network, inlines = _network(ctx, scope, problem.tasks_goal, None)
    for leaf, _name in inlines:
        _condition(ctx, scope, leaf.condition)
        _effect(ctx, scope, leaf.effect)
    types = _infer(ctx, scope)
    names = []
    objects = {o.name.lower(): (o.name, o.type) for o in problem.objects}
    for leaf, inline_name in inlines:
        parameters, _arguments, condition, effect = _inline_action(ctx, leaf, types, objects)
        ctx.inline_actions.append((inline_name, parameters, condition, effect))
        names.append(inline_name)
    ctx.mapping.problems[key] = {
        "inline_actions": names,
        "parameters": {
            v: types[v] if isinstance(types[v], str) else list(types[v]) for v in scope.order
        },
    }
    ctx.where = ""


def translate_hpdl_problem(
    problem: HPDLProblem | str,
    domain: HPDLDomain | str,
    mapping: HDDLMap,
    *,
    name: str | None = None,
) -> str:
    """Traduce un problema HPDL a HDDL (H9) con el mapa de :func:`translate_hpdl_domain`, que
    tiene que haberlo recibido si su red tiene inlines. ``name`` es su clave en el mapa (por
    defecto, su nombre)."""
    model = _prepare(domain)
    parsed = read_hpdl_problem(problem) if isinstance(problem, str) else problem
    key = name or parsed.name
    ctx = _Context(model, HDDLMap())  # los avisos ya los dio el dominio
    ctx.frozen = True
    _declare(ctx)
    if parsed.pyinit is not None:
        raise TranslationError(_("':PyInit' no se traduce (H6)"))
    _customization(ctx, parsed.customization)
    names = ctx.names
    for obj in parsed.objects:
        names.declare(obj.name, ":objects")
    lines = [
        f"(define (problem {names.declare(parsed.name, key)}) (:domain {names(parsed.domain_name)})"
    ]
    if parsed.objects:
        lines.append("  (:objects")
        lines.extend(f"    {names(o.name)} - {_type_name(ctx, o.type)}" for o in parsed.objects)
        lines.append("  )")
    if parsed.tasks_goal is not None:
        info = mapping.problems.get(key)
        if info is None:
            raise TranslationError(
                _(
                    "{key}: el dominio no se tradujo con este problema (H3: sus inlines son "
                    "acciones del dominio)",
                    key=key,
                )
            )
        ctx.where = f"{key}: :tasks-goal"
        scope = _Scope()
        network, inlines = _network(
            ctx, scope, parsed.tasks_goal, list(info.get("inline_actions", []))
        )
        for leaf, _name in inlines:
            _condition(ctx, scope, leaf.condition)
            _effect(ctx, scope, leaf.effect)
        types = _infer(ctx, scope)
        objects = {o.name.lower(): (names(o.name), o.type) for o in parsed.objects}
        for leaf, inline_name in inlines:
            _p, arguments, _c, _e = _inline_action(ctx, leaf, types, objects)
            _fill_inline(network, inline_name, arguments)
        variables = [TypedName(v, types[v], 0) for v in scope.order]
        lines.append("  (:htn")
        lines.append(f"    :parameters ({_typed_text(ctx, variables)})")
        lines.extend(_network_lines(network, "    "))
        lines.append("  )")
        ctx.where = ""
    lines.append("  (:init")
    ctx.where = f"{key}: :init"
    for fact in parsed.init:
        for written in _init_facts(ctx, fact):
            lines.append(f"    {_text(written)}")
    ctx.where = ""
    lines.append("  )")
    if parsed.goal is not None:
        ctx.where = f"{key}: :goal"
        goal = _condition(ctx, _Scope(), parsed.goal)
        ctx.where = ""
        if goal is not None:
            lines.append(f"  (:goal {_formula_text(goal, '  ')})")
    lines.append(")")
    return "\n".join(lines) + "\n"


def _init_facts(ctx: _Context, fact: SExpr) -> list[SExpr]:
    """Un hecho del estado inicial. ``(between a and b lit)`` pasa a los literales
    temporizados ``(at a lit)`` y ``(at b (not lit))`` (o ``lit`` si a es 0): una ventana
    [a, b) de PDDL, que es como la usa SIADEX. ``and every`` (una ventana periódica) no se
    puede escribir con un número finito de literales."""
    if isinstance(fact, SList) and fact and word(fact[0]) == "between":
        words = [word(w) for w in fact]
        if len(fact) == 5 and words[2] == "and" and is_number(fact[1]) and is_number(fact[3]):
            literal = fact[4]
            if not isinstance(literal, SList):
                raise ctx.error(_("'{expression}' no es un hecho", expression=to_text(fact)))
            atom = _init_fact(ctx, literal)
            if atom is None:
                return []
            ctx.flags.add(":timed-initial-literals")
            start = [atom] if float(str(fact[1])) <= 0 else [_slist(["at", str(fact[1]), atom])]
            return [*start, _slist(["at", str(fact[3]), _slist(["not", atom])])]
        raise ctx.error(
            _(
                "'{expression}': una ventana periódica ('and every') no se traduce",
                expression=to_text(fact),
            )
        )
    if (
        isinstance(fact, SList)
        and len(fact) == 3
        and word(fact[0]) == "at"
        and is_number(fact[1])
        and isinstance(fact[2], SList)
    ):
        literal = fact[2]
        negative = bool(literal) and word(literal[0]) == "not" and len(literal) == 2
        inner = literal[1] if negative else literal
        atom = _init_fact(ctx, inner) if isinstance(inner, SList) else None
        if atom is None:
            raise ctx.error(_("'{expression}' no es un hecho", expression=to_text(fact)))
        ctx.flags.add(":timed-initial-literals")
        return [_slist(["at", str(fact[1]), _slist(["not", atom]) if negative else atom])]
    written = _init_fact(ctx, fact)
    return [] if written is None else [written]


def _init_fact(ctx: _Context, fact: SExpr) -> SExpr | None:
    if not isinstance(fact, SList) or not fact:
        raise ctx.error(_("'{expression}' no es un hecho", expression=to_text(fact)))
    head = word(fact[0])
    scope = _Scope()
    if head == "not":
        return None  # mundo cerrado
    if _is_timed(fact):
        raise ctx.error(_("'{expression}' no es un hecho", expression=to_text(fact)))
    if head == "=" and len(fact) == 3:
        if _fluent_term(ctx, fact[1]) is not None:
            assert isinstance(fact[1], SList)
            return _fluent_atom(ctx, scope, fact[1], fact[2])
        target = fact[1]
        if not isinstance(target, SList) or str(target[0]).lower() not in ctx.numeric:
            raise ctx.error(
                _("'{expression}' no es un valor de una función", expression=to_text(fact))
            )
        signature = ctx.numeric[str(target[0]).lower()]
        return _slist(
            ["=", _slist([signature.name, *(ctx.names(str(t)) for t in target[1:])]), str(fact[2])]
        )
    return _atom(ctx, scope, fact)


# --- Colecciones y planes ---------------------------------------------------------------------


@dataclass
class HDDLTranslation:
    """Un dominio HPDL con sus problemas, traducidos: los ficheros (nombre → texto) y el mapa."""

    files: dict[str, str]
    mapping: HDDLMap


def translate_hpdl_files(
    domain: tuple[str, str], problems: Sequence[tuple[str, str]], *, source: str | None = None
) -> HDDLTranslation:
    """Traduce un dominio HPDL (nombre del fichero, texto) y sus problemas (nombre, texto):
    ``domain.hddl`` y un ``<nombre>.hddl`` por problema."""
    domain_file, domain_text = domain
    model = read_hpdl_domain(domain_text)
    parsed = {name: read_hpdl_problem(text) for name, text in problems}
    text, mapping = translate_hpdl_domain(model, problems=parsed, mapping=HDDLMap(source=source))
    files = {domain_file.rsplit(".", 1)[0] + ".hddl": text}
    for name, problem in parsed.items():
        try:
            files[f"{name}.hddl"] = translate_hpdl_problem(problem, model, mapping, name=name)
        except TranslationError as error:
            message = str(error)
            if not message.startswith(f"{name}:"):
                message = f"{name}: {message}"
            raise TranslationError(message) from error
    return HDDLTranslation(files, mapping)


def hddl_plan_to_hpdl(plan_text: str, mapping: HDDLMap) -> HTNPlan:
    """Un plan del HDDL traducido, con los nombres del HPDL: sin las acciones de las inlines y
    con cada método con su nombre original."""
    plan = read_plan(plan_text)
    auxiliary = {name.lower() for name in mapping.inline_actions}
    dropped = {identifier for identifier, task in plan.actions if task[0].lower() in auxiliary}
    methods = {name.lower(): original for name, original in mapping.methods.items()}
    decompositions = [
        Decomposition(
            d.id,
            d.task,
            methods[d.method.lower()][1] if d.method.lower() in methods else d.method,
            tuple(s for s in d.subtasks if s not in dropped),
        )
        for d in plan.decompositions
    ]
    return HTNPlan(
        [(i, t) for i, t in plan.actions if i not in dropped],
        [r for r in plan.root if r not in dropped],
        decompositions,
        plan.final,
    )
