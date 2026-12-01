"""Lector de HPDL (HTN-PDDL), el lenguaje del planificador SIADEX, y su modelo.

HPDL extiende PDDL con tareas compuestas que llevan sus métodos dentro, redes de tareas en
árbol y construcciones para controlar la búsqueda de SIADEX. El modelo recoge lo que el de
HDDL (:mod:`pddldomains.pddl`) no tiene:

* las redes como árboles de secuencias ``( )``, paralelos ``[ ]``, permutaciones ``< >``,
  tareas inmediatas (``! t``), inlines (``(:inline φ ε)`` y ``(:!inline φ ε)``) y tareas, cada
  nodo con sus restricciones temporales (``(= ?start 10)``…);
* los cortes (``(! φ)`` en una precondición y ``(! (:method …) …)`` en una tarea), ``:random``,
  ``:sortby``, ``bind`` y ``:print``, que quedan en las fórmulas tal cual;
* las funciones y los derivados con código Python (``{ … }``) y ``:PyInit``;
* ``:customization``, ``:meta`` y ``:tag``, las acciones durativas y los literales
  temporizados del estado inicial (``(between 10 and 20 and every 5 (p))``).

El léxico es el de SIADEX: ``[``, ``]``, ``{`` y ``}`` son tokens; el código entre llaves se
toma como texto hasta la llave que cierra (contando el anidamiento fuera de las cadenas y de
los comentarios de Python); las cadenas van entre comillas; ``;`` empieza un comentario. ``<``
y ``>`` son comparaciones dentro de las expresiones y abren o cierran un bloque cuando van
sueltos en una red. Los nombres conservan su grafía (SIADEX no distingue mayúsculas en ASCII:
eso lo resuelve quien usa el modelo).
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

from pddldomains.i18n import _
from pddldomains.pddl import Issue, Signature, TypedName, typed_list
from pddldomains.sexpr import LineIndex, SExpr, SList

#: Las comparaciones de HPDL (``!=`` y ``<>`` son la desigualdad).
COMPARISONS = {"=", "<", ">", "<=", ">=", "!=", "<>"}
#: Las variables de tiempo de las restricciones de una red.
TIME_VARIABLES = {"?start", "?end", "?duration"}
_DELIMITERS = set(" \t\r\n\f\v()[]{};\"'")


class HPDLError(ValueError):
    """Un texto que no es HPDL válido, con la línea donde está el problema."""


class _Fail(Exception):
    def __init__(self, message: str, offset: int) -> None:
        super().__init__(message)
        self.offset = offset


class Code(str):
    """El código Python de unas llaves, sin ellas."""

    __slots__ = ()


class Text(str):
    """Una cadena entre comillas, sin ellas."""

    __slots__ = ()


class Bracket(SList):
    """Una lista entre corchetes (un bloque paralelo de una red)."""

    __slots__ = ()


def word(node: SExpr | None) -> str | None:
    """``node`` en minúsculas si es una palabra (ni lista, ni cadena, ni código)."""
    return node.lower() if type(node) is str else None


# --- Léxico y árbol ---------------------------------------------------------------------------


def _code_end(text: str, start: int) -> int:
    """La posición de la llave que cierra el código que empieza en ``start`` (después de
    ``{``), contando el anidamiento fuera de las cadenas y de los comentarios de Python."""
    depth = 1
    index = start
    while index < len(text):
        char = text[index]
        if char in "\"'":
            quote = char * 3 if text.startswith(char * 3, index) else char
            index += len(quote)
            while index < len(text) and not text.startswith(quote, index):
                index += 2 if text[index] == "\\" else 1
            index += len(quote)
            continue
        if char == "#":
            newline = text.find("\n", index)
            index = len(text) if newline < 0 else newline
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise _Fail(_("código entre llaves sin cerrar"), start - 1)


def tokens(text: str) -> Iterator[tuple[str, int]]:
    """Los tokens de un texto HPDL con su posición: ``(``, ``)``, ``[``, ``]``, ``!``, las
    palabras, :class:`Code` y :class:`Text`."""
    index = 0
    while index < len(text):
        char = text[index]
        if char.isspace():
            index += 1
        elif char == ";":
            newline = text.find("\n", index)
            index = len(text) if newline < 0 else newline
        elif char in "()[]":
            yield char, index
            index += 1
        elif char == "{":
            end = _code_end(text, index + 1)
            yield Code(text[index + 1 : end]), index
            index = end + 1
        elif char == "}":
            raise _Fail(_("llave de cierre sin abrir"), index)
        elif char in "\"'":
            end = text.find(char, index + 1)
            if end < 0:
                raise _Fail(_("cadena sin cerrar"), index)
            yield Text(text[index + 1 : end]), index
            index = end + 1
        elif char == "!" and not text.startswith("!=", index):
            yield "!", index
            index += 1
        else:
            start = index
            while index < len(text) and text[index] not in _DELIMITERS:
                index += 1
            yield text[start:index], start


def parse(text: str) -> list[SExpr]:
    """El árbol de un texto HPDL: :class:`SList` para ``( )``, :class:`Bracket` para
    ``[ ]`` y, como átomos, las palabras (con su grafía), ``!``, :class:`Code` y
    :class:`Text`."""
    try:
        return _parse(text)
    except _Fail as error:
        raise _error(text, error) from None


def _parse(text: str) -> list[SExpr]:
    top: list[SExpr] = []
    stack: list[SList] = []
    current: list[SExpr] = top
    for token, offset in tokens(text):
        if token in ("(", "[") and type(token) is str:
            node: SList = SList(offset) if token == "(" else Bracket(offset)
            current.append(node)
            stack.append(node)
            current = node
        elif token in (")", "]") and type(token) is str:
            if not stack:
                raise _Fail(_("'{token}' sin abrir", token=token), offset)
            opened = stack.pop()
            if isinstance(opened, Bracket) != (token == "]"):
                raise _Fail(_("'{token}' no cierra lo que se abrió", token=token), offset)
            current = stack[-1] if stack else top
        else:
            current.append(token)
    if stack:
        raise _Fail(
            _("'{token}' sin cerrar", token="[" if isinstance(stack[-1], Bracket) else "("),
            stack[-1].offset,
        )
    return top


def _error(text: str, error: _Fail) -> HPDLError:
    line = LineIndex(text).line(error.offset)
    return HPDLError(_("línea {line}: {message}", line=line, message=str(error)))


def to_text(node: SExpr) -> str:
    """``node`` escrito en HPDL, en una línea."""
    if isinstance(node, Code):
        return "{" + node + "}"
    if isinstance(node, Text):
        return '"' + node + '"'
    if isinstance(node, str):
        return node
    open_, close = ("[", "]") if isinstance(node, Bracket) else ("(", ")")
    return open_ + " ".join(to_text(child) for child in node) + close


# --- Modelo -----------------------------------------------------------------------------------


@dataclass
class Node:
    """Un nodo de una red de tareas.

    Attributes:
        kind: ``task``, ``sequence``, ``parallel`` (``[ ]``), ``permutation`` (``< >``),
            ``inline`` o ``achieve``.
        task: en una tarea, la tarea con sus argumentos.
        children: en un bloque, sus nodos.
        constraints: las restricciones temporales de un bloque (``(= ?start 10)``…), que valen
            para cada uno de sus nodos.
        immediate: si va detrás de ``!`` (empieza justo al acabar la anterior).
        condition: la condición de una inline (o la de ``:achieve``).
        effect: el efecto de una inline.
        cut: si la inline es ``:!inline``.
        offset: su posición en el texto.
    """

    kind: str
    task: SList | None = None
    children: list["Node"] = field(default_factory=list)
    constraints: list[SList] = field(default_factory=list)
    immediate: bool = False
    condition: SExpr | None = None
    effect: SExpr | None = None
    cut: bool = False
    offset: int = 0

    def leaves(self) -> Iterator["Node"]:
        """Las tareas, inlines y ``:achieve`` del árbol, en orden."""
        if self.kind in ("task", "inline", "achieve"):
            yield self
        for child in self.children:
            yield from child.leaves()

    def nodes(self) -> Iterator["Node"]:
        """Todos los nodos del árbol, en orden."""
        yield self
        for child in self.children:
            yield from child.nodes()


@dataclass
class HMethod:
    """Un método de una tarea compuesta."""

    name: str
    precondition: SExpr | None
    network: Node
    meta: list[tuple[str, str]] = field(default_factory=list)
    offset: int = 0


@dataclass
class HTask:
    """Una tarea compuesta, con sus métodos.

    Attributes:
        cut: si los métodos van en un corte (``(! (:method …) …)``): el primero que se cumple
            descarta los demás.
        random: si se prueban en orden aleatorio (``:random``).
    """

    name: str
    parameters: list[TypedName]
    methods: list[HMethod]
    cut: bool = False
    random: bool = False
    meta: list[tuple[str, str]] = field(default_factory=list)
    offset: int = 0


@dataclass
class HAction:
    """Una acción (o una acción durativa, con su duración y su condición)."""

    name: str
    parameters: list[TypedName]
    precondition: SExpr | None
    effect: SExpr | None
    durative: bool = False
    duration: SExpr | None = None
    meta: list[tuple[str, str]] = field(default_factory=list)
    offset: int = 0


@dataclass
class HFunction:
    """Una función: numérica (``number``) o de objeto, y quizá con código Python."""

    name: str
    parameters: list[TypedName]
    type: str | tuple[str, ...] = "number"
    code: str | None = None
    offset: int = 0


@dataclass
class HDerived:
    """Un predicado derivado: con una fórmula o con código Python."""

    name: str
    parameters: list[TypedName]
    body: SExpr | None = None
    code: str | None = None
    offset: int = 0


@dataclass
class HPDLDomain:
    """Un dominio HPDL."""

    name: str
    requirements: list[str] = field(default_factory=list)
    customization: list[SExpr] = field(default_factory=list)
    pyinit: str | None = None
    types: list[TypedName] = field(default_factory=list)
    constants: list[TypedName] = field(default_factory=list)
    predicates: list[Signature] = field(default_factory=list)
    functions: list[HFunction] = field(default_factory=list)
    actions: list[HAction] = field(default_factory=list)
    tasks: list[HTask] = field(default_factory=list)
    derived: list[HDerived] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    offset: int = 0


@dataclass
class HPDLProblem:
    """Un problema HPDL: el estado inicial y una red objetivo (``:tasks-goal``) o, en
    PDDL, un objetivo (``:goal``)."""

    name: str
    domain_name: str
    requirements: list[str] = field(default_factory=list)
    customization: list[SExpr] = field(default_factory=list)
    pyinit: str | None = None
    objects: list[TypedName] = field(default_factory=list)
    init: list[SExpr] = field(default_factory=list)
    goal: SExpr | None = None
    tasks_goal: Node | None = None
    meta: list[tuple[str, str]] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    offset: int = 0


# --- Construcción del modelo ------------------------------------------------------------------


def read_hpdl_domain(text: str) -> HPDLDomain:
    """Lee un dominio HPDL. Da :class:`HPDLError` si no es válido."""
    try:
        return _domain(text)
    except _Fail as error:
        raise _error(text, error) from None


def read_hpdl_problem(text: str) -> HPDLProblem:
    """Lee un problema HPDL. Da :class:`HPDLError` si no es válido."""
    try:
        return _problem(text)
    except _Fail as error:
        raise _error(text, error) from None


def _define(text: str, kind: str) -> tuple[str, SList]:
    """El nombre y la definición ``(define (kind nombre) …)``."""
    top = _parse(text)
    if len(top) != 1 or not isinstance(top[0], SList) or isinstance(top[0], Bracket):
        raise _Fail(_("se esperaba un solo '(define ({kind} …) …)'", kind=kind), 0)
    node = top[0]
    header = node[1] if len(node) > 1 else None
    if (
        word(node[0] if node else None) != "define"
        or not isinstance(header, SList)
        or len(header) != 2
        or word(header[0]) != kind
        or word(header[1]) is None
    ):
        raise _Fail(_("se esperaba '(define ({kind} <nombre>) …)'", kind=kind), node.offset)
    return str(header[1]), node


def _section(item: SExpr, owner: str) -> tuple[str, SList]:
    if not isinstance(item, SList) or isinstance(item, Bracket) or not item:
        raise _Fail(_("sección no válida en {owner}", owner=owner), _offset(item, 0))
    key = word(item[0])
    if key is None or not key.startswith(":"):
        raise _Fail(_("sección no válida en {owner}", owner=owner), item.offset)
    return key, item


def _offset(node: SExpr | None, default: int) -> int:
    return node.offset if isinstance(node, SList) else default


def _names(items: list[SExpr], where: str, offset: int) -> list[str]:
    result = []
    for item in items:
        name = word(item)
        if name is None:
            raise _Fail(_("{where}: se esperaba un nombre", where=where), _offset(item, offset))
        result.append(str(item))
    return result


def _typed(items: list[SExpr], issues: list[Issue], offset: int, where: str) -> list[TypedName]:
    for item in items:
        if type(item) is not str and not (
            isinstance(item, SList) and item and word(item[0]) == "either"
        ):
            raise _Fail(_("{where}: lista con tipos no válida", where=where), _offset(item, offset))
    either = [
        _either(item) if isinstance(item, SList) else item for item in items
    ]  # (EITHER a b) → (either a b)
    return typed_list(either, issues, offset)


def _either(node: SList) -> SList:
    result = SList(node.offset)
    result.extend(["either", *node[1:]])
    return result


def _domain(text: str) -> HPDLDomain:
    name, node = _define(text, "domain")
    domain = HPDLDomain(name, offset=node.offset)
    for item in node[2:]:
        key, section = _section(item, _("el dominio"))
        values = list(section[1:])
        if key == ":requirements":
            domain.requirements = [r.lower() for r in _names(values, key, section.offset)]
        elif key == ":customization":
            domain.customization = values
        elif key == ":pyinit":
            domain.pyinit = _code(values, section)
        elif key == ":types":
            domain.types = _typed(values, domain.issues, section.offset, key)
        elif key == ":constants":
            domain.constants = _typed(values, domain.issues, section.offset, key)
        elif key == ":predicates":
            domain.predicates = [_signature(v, domain.issues, key) for v in values]
        elif key == ":functions":
            domain.functions = _functions(values, domain.issues, section.offset)
        elif key in (":action", ":durative-action"):
            domain.actions.append(_action(section, domain.issues, durative=key != ":action"))
        elif key == ":derived":
            domain.derived.append(_derived(section, domain.issues))
        elif key == ":task":
            domain.tasks.append(_task(section, domain.issues))
        else:
            raise _Fail(_("sección desconocida '{key}'", key=str(section[0])), section.offset)
    return domain


def _code(values: list[SExpr], section: SList) -> str:
    if len(values) != 1 or not isinstance(values[0], Code):
        raise _Fail(_("':PyInit' necesita el código entre llaves"), section.offset)
    return str(values[0])


def _signature(node: SExpr, issues: list[Issue], where: str) -> Signature:
    if not isinstance(node, SList) or not node or word(node[0]) is None:
        raise _Fail(_("{where}: declaración no válida", where=where), _offset(node, 0))
    return Signature(
        str(node[0]), tuple(_typed(list(node[1:]), issues, node.offset, where)), None, node.offset
    )


def _functions(values: list[SExpr], issues: list[Issue], offset: int) -> list[HFunction]:
    result = []
    index = 0
    while index < len(values):
        head = values[index]
        signature = _signature(head, issues, ":functions")
        function = HFunction(signature.name, list(signature.parameters), offset=signature.offset)
        index += 1
        if index < len(values) and word(values[index]) == "-":
            if index + 1 >= len(values):
                raise _Fail(_(":functions: guion sin tipo"), signature.offset)
            type_ = values[index + 1]
            if isinstance(type_, SList) and type_ and word(type_[0]) == "either":
                function.type = tuple(str(t) for t in type_[1:])
            elif word(type_) is not None:
                function.type = str(type_)
            else:
                raise _Fail(_(":functions: tipo no válido"), signature.offset)
            index += 2
        if index < len(values) and isinstance(values[index], Code):
            function.code = str(values[index])
            index += 1
        result.append(function)
    return result


def _meta(node: SExpr, where: str) -> list[tuple[str, str]]:
    if not isinstance(node, SList):
        raise _Fail(_("{where}: ':meta' necesita una lista", where=where), 0)
    result = []
    for tag in node:
        if (
            not isinstance(tag, SList)
            or len(tag) != 3
            or word(tag[0]) != ":tag"
            or word(tag[1]) is None
            or not isinstance(tag[2], Text)
        ):
            raise _Fail(
                _('{where}: se esperaba (:tag nombre "texto")', where=where),
                _offset(tag, node.offset),
            )
        result.append((str(tag[1]), str(tag[2])))
    return result


def _fields(items: list[SExpr], owner: str, offset: int) -> dict[str, SExpr]:
    """Los campos ``:clave valor`` de una definición."""
    fields: dict[str, SExpr] = {}
    index = 0
    while index < len(items):
        key = word(items[index])
        if key is None or not key.startswith(":"):
            raise _Fail(
                _("{owner}: se esperaba un campo ':clave'", owner=owner),
                _offset(items[index], offset),
            )
        if index + 1 >= len(items):
            raise _Fail(_("{owner}: '{key}' sin valor", owner=owner, key=key), offset)
        if key in fields:
            raise _Fail(_("{owner}: '{key}' repetido", owner=owner, key=key), offset)
        fields[key] = items[index + 1]
        index += 2
    return fields


def _action(section: SList, issues: list[Issue], *, durative: bool) -> HAction:
    if len(section) < 2 or word(section[1]) is None:
        raise _Fail(_("acción sin nombre"), section.offset)
    name = str(section[1])
    fields = _fields(list(section[2:]), name, section.offset)
    allowed = {":parameters", ":meta", ":precondition", ":effect"}
    if durative:
        allowed = {":parameters", ":meta", ":duration", ":condition", ":effect"}
    unknown = set(fields) - allowed
    if unknown:
        raise _Fail(
            _("{owner}: campo desconocido '{key}'", owner=name, key=sorted(unknown)[0]),
            section.offset,
        )
    parameters = fields.get(":parameters", SList(section.offset))
    if not isinstance(parameters, SList):
        raise _Fail(_("{owner}: ':parameters' necesita una lista", owner=name), section.offset)
    return HAction(
        name,
        _typed(list(parameters), issues, section.offset, name),
        _formula(fields.get(":condition" if durative else ":precondition")),
        _formula(fields.get(":effect")),
        durative=durative,
        duration=fields.get(":duration"),
        meta=_meta(fields[":meta"], name) if ":meta" in fields else [],
        offset=section.offset,
    )


def _formula(node: SExpr | None) -> SExpr | None:
    """Una precondición o un efecto; ``()`` es ``None``."""
    if isinstance(node, SList) and not node:
        return None
    return node


def _derived(section: SList, issues: list[Issue]) -> HDerived:
    if len(section) != 3:
        raise _Fail(_(":derived: se esperaba (:derived (p ?x …) fórmula)"), section.offset)
    signature = _signature(section[1], issues, ":derived")
    body = section[2]
    derived = HDerived(signature.name, list(signature.parameters), offset=section.offset)
    if isinstance(body, Code):
        derived.code = str(body)
    else:
        derived.body = _formula(body)
    return derived


def _task(section: SList, issues: list[Issue]) -> HTask:
    if len(section) < 4 or word(section[1]) is None or word(section[2]) != ":parameters":
        raise _Fail(_("se esperaba (:task nombre :parameters (…) métodos)"), section.offset)
    name = str(section[1])
    if not isinstance(section[3], SList) or isinstance(section[3], Bracket):
        raise _Fail(_("{owner}: ':parameters' necesita una lista", owner=name), section.offset)
    task = HTask(
        name, _typed(list(section[3]), issues, section.offset, name), [], offset=section.offset
    )
    rest = list(section[4:])
    if len(rest) >= 2 and word(rest[0]) == ":meta":
        task.meta = _meta(rest[1], name)
        rest = rest[2:]
    for item in rest:
        if isinstance(item, SList) and item and word(item[0]) in ("!", ":random"):
            flags = []
            index = 1
            flags.append(word(item[0]))
            while index < len(item) and word(item[index]) in ("!", ":random"):
                flags.append(word(item[index]))
                index += 1
            task.cut = task.cut or "!" in flags
            task.random = task.random or ":random" in flags
            task.methods.extend(_method(m, name) for m in item[index:])
        else:
            task.methods.append(_method(item, name))
    return task


def _method(node: SExpr, task: str) -> HMethod:
    if (
        not isinstance(node, SList)
        or len(node) < 2
        or word(node[0]) != ":method"
        or word(node[1]) is None
    ):
        raise _Fail(_("{owner}: se esperaba (:method nombre …)", owner=task), _offset(node, 0))
    name = str(node[1])
    items = list(node[2:])
    keys = [word(item) for item in items]
    if ":tasks" not in keys:
        raise _Fail(
            _("{owner}: el método '{name}' no tiene ':tasks'", owner=task, name=name), node.offset
        )
    split = keys.index(":tasks")
    fields = _fields(items[:split], name, node.offset)
    unknown = set(fields) - {":meta", ":precondition"}
    if unknown:
        raise _Fail(
            _("{owner}: campo desconocido '{key}'", owner=name, key=sorted(unknown)[0]), node.offset
        )
    return HMethod(
        name,
        _formula(fields.get(":precondition")),
        _network(items[split + 1 :], name, node.offset),
        _meta(fields[":meta"], name) if ":meta" in fields else [],
        node.offset,
    )


def _network(items: list[SExpr], owner: str, offset: int) -> Node:
    """La red de ``:tasks``: un elemento (que puede ser ``! (t)`` o ``< … >``)."""
    if not items:
        raise _Fail(_("{owner}: ':tasks' sin red", owner=owner), offset)
    if len(items) == 1 and isinstance(items[0], SList) and not isinstance(items[0], Bracket):
        if not items[0]:
            return Node("sequence", offset=items[0].offset)
        if _is_task_list(items[0]):
            constraints, children = _elements(list(items[0]), owner, items[0].offset)
            return Node(
                "sequence", children=children, constraints=constraints, offset=items[0].offset
            )
    constraints, children = _elements(items, owner, offset)
    if constraints or len(children) != 1:
        raise _Fail(_("{owner}: ':tasks' tiene que ser una sola red", owner=owner), offset)
    return children[0]


def _is_task_list(node: SList) -> bool:
    """Si una lista es una secuencia de elementos de red (y no una tarea ni una inline)."""
    head = node[0]
    return not (type(head) is str and head not in ("!", "<"))


def is_constraint(node: SExpr) -> bool:
    """Si ``node`` es una restricción temporal de una red (``(= ?start 10)``, ``(and …)``)."""
    if not isinstance(node, SList) or isinstance(node, Bracket) or not node:
        return False
    head = word(node[0])
    if head == "and":
        return len(node) > 1 and all(is_constraint(child) for child in node[1:])
    return head in COMPARISONS and len(node) == 3 and word(node[1]) in TIME_VARIABLES


def _elements(items: list[SExpr], owner: str, offset: int) -> tuple[list[SList], list[Node]]:
    """Las restricciones (al principio) y los nodos de un bloque."""
    constraints: list[SList] = []
    nodes: list[Node] = []
    index = 0
    while index < len(items):
        item = items[index]
        position = _offset(item, offset)
        if type(item) is str and item == "!":
            if index + 1 >= len(items):
                raise _Fail(_("{owner}: '!' sin tarea detrás", owner=owner), position)
            node = _element(items[index + 1], owner, position)
            if node.kind not in ("task", "inline", "achieve"):
                raise _Fail(
                    _("{owner}: '!' solo puede ir delante de una tarea", owner=owner), position
                )
            node.immediate = True
            nodes.append(node)
            index += 2
            continue
        if type(item) is str and item == "<":
            depth = 0
            for end in range(index, len(items)):
                token = items[end]
                depth += {"<": 1, ">": -1}.get(token, 0) if isinstance(token, str) else 0
                if depth == 0:
                    break
            else:
                raise _Fail(_("{owner}: '<' sin su '>'", owner=owner), position)
            inner, children = _elements(items[index + 1 : end], owner, position)
            nodes.append(Node("permutation", children=children, constraints=inner, offset=position))
            index = end + 1
            continue
        if is_constraint(item):
            assert isinstance(item, SList)
            if nodes:
                raise _Fail(
                    _(
                        "{owner}: una restricción temporal solo puede ir al principio de un bloque",
                        owner=owner,
                    ),
                    position,
                )
            constraints.append(item)
            index += 1
            continue
        nodes.append(_element(item, owner, position))
        index += 1
    return constraints, nodes


def _element(item: SExpr, owner: str, offset: int) -> Node:
    if isinstance(item, Bracket):
        constraints, children = _elements(list(item), owner, item.offset)
        return Node("parallel", children=children, constraints=constraints, offset=item.offset)
    if isinstance(item, SList):
        if not item:
            return Node("sequence", offset=item.offset)
        head = word(item[0])
        if head in (":inline", ":!inline"):
            if len(item) != 3:
                raise _Fail(
                    _("{owner}: se esperaba ({head} condición efecto)", owner=owner, head=head),
                    item.offset,
                )
            return Node(
                "inline",
                condition=_formula(item[1]),
                effect=_formula(item[2]),
                cut=head == ":!inline",
                offset=item.offset,
            )
        if head == ":achieve":
            if len(item) != 2:
                raise _Fail(
                    _("{owner}: se esperaba (:achieve condición)", owner=owner), item.offset
                )
            return Node("achieve", condition=item[1], offset=item.offset)
        if not _is_task_list(item):
            if head is not None and head.startswith(":"):
                raise _Fail(
                    _("{owner}: '{head}' no puede ir en una red", owner=owner, head=str(item[0])),
                    item.offset,
                )
            return Node("task", task=item, offset=item.offset)
        constraints, children = _elements(list(item), owner, item.offset)
        return Node("sequence", children=children, constraints=constraints, offset=item.offset)
    raise _Fail(_("{owner}: se esperaba una tarea o un bloque", owner=owner), offset)


def _problem(text: str) -> HPDLProblem:
    name, node = _define(text, "problem")
    problem = HPDLProblem(name, "", offset=node.offset)
    for item in node[2:]:
        key, section = _section(item, _("el problema"))
        values = list(section[1:])
        if key == ":domain":
            problem.domain_name = " ".join(_names(values, key, section.offset))
        elif key == ":requirements":
            problem.requirements = [r.lower() for r in _names(values, key, section.offset)]
        elif key == ":customization":
            problem.customization = values
        elif key == ":pyinit":
            problem.pyinit = _code(values, section)
        elif key == ":objects":
            problem.objects = _typed(values, problem.issues, section.offset, key)
        elif key == ":init":
            problem.init = values
        elif key == ":goal":
            if len(values) != 1:
                raise _Fail(_("':goal' necesita una fórmula"), section.offset)
            problem.goal = _formula(values[0])
        elif key == ":tasks-goal":
            keys = [word(v) for v in values]
            if ":tasks" not in keys:
                raise _Fail(_("':tasks-goal' sin ':tasks'"), section.offset)
            split = keys.index(":tasks")
            fields = _fields(values[:split], key, section.offset)
            if set(fields) - {":meta"}:
                raise _Fail(
                    _("{owner}: campo desconocido '{key}'", owner=key, key=sorted(fields)[0]),
                    section.offset,
                )
            if ":meta" in fields:
                problem.meta = _meta(fields[":meta"], key)
            problem.tasks_goal = _network(values[split + 1 :], key, section.offset)
        else:
            raise _Fail(_("sección desconocida '{key}'", key=str(section[0])), section.offset)
    if not problem.domain_name:
        raise _Fail(_("el problema no dice su dominio (':domain')"), node.offset)
    return problem
