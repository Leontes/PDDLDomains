"""Descomposición de redes de tareas HTN: buscar al azar un plan jerárquico.

:class:`Decomposer` descompone una red de tareas desde un estado aplicando métodos elegidos al
azar, con vuelta atrás, y ejecuta las acciones con :class:`pddldomains.simulator.Simulator`.
No es un planificador completo: sirve para generar problemas que tienen solución (la
descomposición que encuentra, :class:`HTNPlan`) y para comprobar si una red se puede
descomponer desde un estado.

* Las tareas se descomponen en orden: cuando una tarea abstracta se descompone, sus
  subtareas ocupan su lugar en la agenda. Las subtareas de un método de orden parcial se
  ordenan al azar respetando sus restricciones de orden; las subtareas de métodos distintos
  no se entrelazan. Así se encuentra una parte de las soluciones (la de los planes sin
  entrelazado), que basta para generar problemas.
* Las variables de un método que no fija la tarea se eligen al azar con
  :meth:`pddldomains.simulator.Simulator.bindings`, que las saca de los hechos que encajan
  con su precondición y sus restricciones. Se prueban como mucho :data:`METHOD_BINDINGS`
  asignaciones por método.
* La precondición de un método se evalúa en el estado en que se aplica, antes de su primera
  subtarea.
* Una tarea no se descompone si ya se está descomponiendo en el mismo estado, sin acciones de
  por medio (es su primera subtarea, o la de su primera subtarea…): así se cortan las
  recursiones por la izquierda (llegar a ``l3`` es llegar antes a ``l2`` y conducir).
* La búsqueda se hace en profundidad, con profundización iterativa (primero con pocas tareas
  anidadas y después con más, hasta ``max_depth``) y con reinicios: tras
  :data:`RESTART_BUDGET` expansiones vuelve a empezar con otras elecciones al azar y el doble
  de expansiones, porque una búsqueda en profundidad al azar a veces se atasca en un subárbol
  sin salida. Se para tras ``budget`` expansiones en total o con más de ``max_actions``
  acciones.

El plan se escribe en el formato de las IPC de 2020 y 2023 (:meth:`HTNPlan.text`), el que
valida pandaPIparser, y se lee con :func:`read_plan`. :meth:`Decomposer.verify` comprueba un
plan jerárquico sin pandaPIparser (ver su documentación).
"""

import random
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from itertools import count, islice

from pddldomains.i18n import _
from pddldomains.pddl import Domain, Method, Problem, TaskNetwork
from pddldomains.sexpr import SExpr, SList
from pddldomains.simulator import Binding, SimulationError, Simulator, State

#: Asignaciones como mucho que se prueban para cada método al descomponer una tarea.
METHOD_BINDINGS = 12
#: Expansiones como mucho de una búsqueda (por defecto).
BUDGET = 100_000
#: Tareas anidadas como mucho (por defecto).
MAX_DEPTH = 150
#: Acciones como mucho de un plan (por defecto).
MAX_ACTIONS = 2_000
#: Expansiones del primer intento de una búsqueda; cada reinicio tiene el doble.
RESTART_BUDGET = 2_000
#: Asignaciones como mucho que se prueban para las variables de una red inicial.
NETWORK_BINDINGS = 200
#: La tarea con la que se descompone una red inicial con variables (no sale en el plan).
_TOP = "__top__"

type Task = tuple[str, ...]


@dataclass(frozen=True)
class Decomposition:
    """Una tarea abstracta descompuesta: su identificador, la tarea, el método y los
    identificadores de sus subtareas, en un orden que respeta los órdenes del método (en el
    que se ejecutan, en los planes que encuentra :class:`Decomposer`)."""

    id: int
    task: Task
    method: str
    subtasks: tuple[int, ...]


@dataclass
class HTNPlan:
    """Un plan jerárquico: las acciones (con su identificador), las tareas de la red inicial y
    cada tarea abstracta con su método.

    Attributes:
        actions: las acciones, en orden, con su identificador.
        root: los identificadores de las tareas de la red inicial.
        decompositions: las tareas abstractas descompuestas.
        final: el estado al que lleva.
    """

    actions: list[tuple[int, Task]]
    root: list[int]
    decompositions: list[Decomposition]
    final: State

    def extend(self, other: "HTNPlan") -> "HTNPlan":
        """Este plan seguido de ``other`` (que empieza donde acaba este)."""
        return HTNPlan(
            self.actions + other.actions,
            self.root + other.root,
            self.decompositions + other.decompositions,
            other.final,
        )

    def text(self, spell: Callable[[str], str] = str) -> str:
        """El plan en el formato de las IPC: ``==>``, las acciones, ``root`` y las tareas
        abstractas, ``<==``. Los identificadores se renumeran: las acciones, de 0 en adelante
        en orden; después, las tareas abstractas. ``spell`` escribe cada nombre (para
        devolverle sus mayúsculas)."""
        numbers: dict[int, int] = {}
        for identifier, _task in self.actions:
            numbers[identifier] = len(numbers)
        for decomposition in self.decompositions:
            numbers[decomposition.id] = len(numbers)

        def words(task: Task) -> str:
            return " ".join(spell(word) for word in task)

        lines = ["==>"]
        lines += [f"{numbers[identifier]} {words(task)}" for identifier, task in self.actions]
        lines.append(" ".join(["root", *(str(numbers[r]) for r in self.root)]))
        for d in sorted(self.decompositions, key=lambda d: numbers[d.id]):
            subtasks = " ".join(str(numbers[s]) for s in d.subtasks)
            lines.append(
                f"{numbers[d.id]} {words(d.task)} -> {spell(d.method)} {subtasks}".rstrip()
            )
        lines.append("<==")
        return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class _Item:
    id: int
    task: Task
    depth: int
    #: Las tareas que se están descomponiendo en el mismo estado que esta (sus antecesoras de
    #: las que es la primera subtarea).
    pending: frozenset[Task] = frozenset()


# Una lista enlazada inmutable: (cabeza, resto), o None. Añadir por delante no copia nada, así
# que cada punto de vuelta atrás guarda su agenda y su plan sin copiarlos.
type _Cons[T] = tuple[T, "_Cons[T]"] | None


def _to_list[T](cons: "_Cons[T]") -> list[T]:
    items = []
    while cons is not None:
        item, cons = cons
        items.append(item)
    return items


@dataclass(frozen=True)
class _Node:
    state: State
    agenda: "_Cons[_Item]"
    plan: "_Cons[tuple[int, Task]]"
    decompositions: "_Cons[Decomposition]"
    length: int


class Decomposer(Simulator):
    """Descompone redes de tareas al azar (ver el módulo)."""

    def __init__(self, domain: Domain, problem: Problem) -> None:
        super().__init__(domain, problem)
        self.tasks = {task.name: task for task in domain.tasks}
        self.methods: dict[str, list[Method]] = {}
        for method in domain.methods:
            if method.task is not None and isinstance(method.task[0], str):
                self.methods.setdefault(method.task[0], []).append(method)
        self._typed: dict[str | tuple[str, ...], frozenset[str]] = {}

    def typed(self, type_: str | tuple[str, ...]) -> frozenset[str]:
        """Los objetos de un tipo, como conjunto."""
        if type_ not in self._typed:
            self._typed[type_] = frozenset(self.objects_of(type_))
        return self._typed[type_]

    # --- Búsqueda ------------------------------------------------------------------------

    def solve_network(
        self,
        network: TaskNetwork,
        state: State,
        rng: random.Random,
        *,
        goal: SExpr | None = None,
        ids: Iterator[int] | None = None,
        budget: int = BUDGET,
        max_depth: int = MAX_DEPTH,
        max_actions: int = MAX_ACTIONS,
    ) -> HTNPlan | None:
        """Como :meth:`solve`, con una red inicial (``:htn``) cuyas variables (``:parameters``)
        y restricciones se resuelven durante la búsqueda, como las de un método."""
        head = SList(0)
        head.append(_TOP)
        top = Method(_TOP, list(network.parameters), head, network, None, head)
        self.methods[_TOP] = [top]
        try:
            plan = self.solve(
                [(_TOP,)],
                state,
                rng,
                goal=goal,
                ids=ids,
                budget=budget,
                max_depth=max_depth + 1,
                max_actions=max_actions,
            )
        finally:
            del self.methods[_TOP]
        if plan is None:
            return None
        first = next(d for d in plan.decompositions if d.task == (_TOP,))
        plan.root = list(first.subtasks)
        plan.decompositions = [d for d in plan.decompositions if d is not first]
        return plan

    def solve(
        self,
        tasks: Sequence[Task],
        state: State,
        rng: random.Random,
        *,
        ordering: Sequence[tuple[int, int]] = (),
        ordered: bool = True,
        goal: SExpr | None = None,
        ids: Iterator[int] | None = None,
        budget: int = BUDGET,
        max_depth: int = MAX_DEPTH,
        max_actions: int = MAX_ACTIONS,
    ) -> HTNPlan | None:
        """Busca una descomposición de ``tasks`` desde ``state`` (con ``goal`` cierto al
        final, si se da); ``None`` si no la encuentra.

        ``ordering`` son pares de posiciones ``(antes, después)`` de ``tasks``; con
        ``ordered``, las tareas van en el orden dado. ``ids`` da los identificadores (para
        juntar varios planes sin repetirlos).
        """
        ids = ids if ids is not None else count()
        identifiers = [next(ids) for _task in tasks]
        linear = _linearize(len(tasks), ordering, ordered, rng)
        agenda: _Cons[_Item] = None
        for index in reversed(linear):
            agenda = (_Item(identifiers[index], tuple(tasks[index]), 0), agenda)
        root = [identifiers[index] for index in linear]  # en el orden en que se ejecutan
        spent = 0
        attempt = min(RESTART_BUDGET, budget)
        while spent < budget:
            limit = spent + min(attempt, budget - spent)
            depth = min(8, max_depth)
            while True:  # profundización iterativa dentro de cada intento
                plan, used = self._search(
                    _Node(state, agenda, None, None, 0),
                    root,
                    rng,
                    goal,
                    ids,
                    limit - spent,
                    depth,
                    max_actions,
                )
                spent += used
                if plan is not None:
                    return plan
                if depth >= max_depth or spent >= limit:
                    break
                depth = min(2 * depth, max_depth)
            attempt *= 2
        return None

    def _search(
        self,
        node: _Node,
        root: list[int],
        rng: random.Random,
        goal: SExpr | None,
        ids: Iterator[int],
        budget: int,
        max_depth: int,
        max_actions: int,
    ) -> tuple[HTNPlan | None, int]:
        """Una búsqueda en profundidad con ``max_depth`` tareas anidadas como mucho; devuelve
        el plan (o ``None``) y las expansiones gastadas."""
        stack: list[tuple[_Node, _Item, Iterator[tuple[Method, list[Task], list[int]]]]] = []
        expansions = 0
        while True:
            advanced, expansions = self._advance(node, expansions, max_actions)
            if advanced is not None:
                if advanced.agenda is None:
                    if goal is None or self.holds(goal, {}, advanced.state):
                        plan = HTNPlan(
                            list(reversed(_to_list(advanced.plan))),
                            root,
                            list(reversed(_to_list(advanced.decompositions))),
                            advanced.state,
                        )
                        return plan, expansions
                else:
                    item, rest = advanced.agenda
                    looping = item.task in item.pending
                    if not looping and item.depth < max_depth and item.task[0] in self.methods:
                        alternatives = self._alternatives(item, advanced.state, rng)
                        base = _Node(
                            advanced.state,
                            rest,
                            advanced.plan,
                            advanced.decompositions,
                            advanced.length,
                        )
                        stack.append((base, item, alternatives))
            # La siguiente alternativa del último punto de elección (con vuelta atrás).
            while True:
                if not stack or expansions > budget:
                    return None, expansions
                base, item, alternatives = stack[-1]
                expansions += 1
                choice = next(alternatives, None)
                if choice is None:
                    stack.pop()
                    continue
                method, subtasks, order = choice
                children = [next(ids) for _subtask in subtasks]
                agenda = base.agenda
                pending = item.pending | {item.task}
                for position, index in reversed(list(enumerate(order))):
                    first = pending if position == 0 else frozenset()
                    agenda = (
                        _Item(children[index], subtasks[index], item.depth + 1, first),
                        agenda,
                    )
                # Las subtareas, en el orden en que se ejecutan: pandaPIparser exige que el
                # plan las dé en un orden que respete los del método.
                decomposition = Decomposition(
                    item.id, item.task, method.name, tuple(children[index] for index in order)
                )
                node = _Node(
                    base.state,
                    agenda,
                    base.plan,
                    (decomposition, base.decompositions),
                    base.length,
                )
                break

    def _advance(self, node: _Node, expansions: int, max_actions: int) -> tuple[_Node | None, int]:
        """Ejecuta las acciones del principio de la agenda, hasta la primera tarea abstracta o
        el final; ``None`` si alguna no se puede ejecutar."""
        state, agenda, plan, length = node.state, node.agenda, node.plan, node.length
        while agenda is not None and agenda[0].task[0] in self.operators:
            item, agenda = agenda
            expansions += 1
            if length >= max_actions:
                return None, expansions
            try:
                operator, binding = self.action(item.task[0], list(item.task[1:]))
                if not self.applicable(operator, binding, state):
                    return None, expansions
                state = self.successor(operator, binding, state)
            except SimulationError:
                return None, expansions
            plan = ((item.id, item.task), plan)
            length += 1
        return _Node(state, agenda, plan, node.decompositions, length), expansions

    def _alternatives(
        self, item: _Item, state: State, rng: random.Random
    ) -> Iterator[tuple[Method, list[Task], list[int]]]:
        """Las formas de descomponer ``item`` en ``state``: método, subtareas y su orden."""
        methods = list(self.methods.get(item.task[0], ()))
        rng.shuffle(methods)
        for method in methods:
            binding = self._unify(method, item.task)
            if binding is None:
                continue
            condition = _conjunction(method.precondition, method.network.constraints)
            found = self.bindings(method.parameters, condition, state, rng, binding=binding)
            limit = NETWORK_BINDINGS if method.name == _TOP else METHOD_BINDINGS
            for complete in islice(found, limit):
                subtasks = [self.ground(s.task, complete) for s in method.network.subtasks]
                order = _linearize(
                    len(subtasks), _positions(method.network), method.network.ordered, rng
                )
                yield method, subtasks, order

    def _unify(self, method: Method, task: Task) -> Binding | None:
        """Los argumentos del método que fija la tarea (comprobando sus tipos), o ``None``."""
        head = method.task
        if head is None or len(head) != len(task):
            return None
        types = {p.name: p.type for p in method.parameters}
        binding: Binding = {}
        for term, value in zip(head[1:], task[1:], strict=True):
            if not isinstance(term, str):
                return None
            if term.startswith("?"):
                if binding.get(term, value) != value:
                    return None
                if term in types and value not in self.typed(types[term]):
                    return None
                binding[term] = value
            elif term != value:
                return None
        return binding

    # --- Verificación ----------------------------------------------------------------------

    def verify(self, plan: HTNPlan) -> list[str]:
        """Comprueba un plan jerárquico del problema; devuelve lo que falla (nada si es válido).

        Se comprueba que la descomposición es un árbol cuyas raíces son las tareas de la red
        inicial (con sus variables, restricciones y órdenes) y del que sale cada acción una
        vez; que cada método descompone su tarea en sus subtareas (con sus tipos y
        restricciones) y que su precondición se cumple antes de su primera acción; que las
        acciones respetan los órdenes de los métodos; y que el plan es ejecutable y alcanza el
        objetivo. La precondición de un método sin acciones no se comprueba.
        """
        problems: list[str] = []
        tasks: dict[int, Task] = {}
        decompositions: dict[int, Decomposition] = {}
        for identifier, task in [*plan.actions, *((d.id, d.task) for d in plan.decompositions)]:
            if identifier in tasks:
                problems.append(_("el identificador {id} se repite", id=identifier))
            tasks[identifier] = task
        decompositions = {d.id: d for d in plan.decompositions}
        parent: dict[int, int] = {}
        for d in plan.decompositions:
            for child in d.subtasks:
                if child not in tasks:
                    problems.append(
                        _("{id}: la subtarea {child} no está en el plan", id=d.id, child=child)
                    )
                elif child in parent or child in plan.root:
                    problems.append(_("la subtarea {child} sale dos veces", child=child))
                else:
                    parent[child] = d.id
        problems += [
            _("root: la tarea {id} no está en el plan", id=r) for r in plan.root if r not in tasks
        ]
        if problems:
            return problems
        reached: set[int] = set()
        pending = list(plan.root)
        while pending:
            identifier = pending.pop()
            if identifier not in reached:
                reached.add(identifier)
                if identifier in decompositions:
                    pending.extend(decompositions[identifier].subtasks)
        for identifier, task in tasks.items():
            name = task[0] if task else ""
            if identifier not in reached:
                problems.append(
                    _("{id} {task} no sale de la red inicial", id=identifier, task=_text(task))
                )
            elif identifier in decompositions and name not in self.tasks:
                problems.append(
                    _("{id}: '{name}' no es una tarea abstracta", id=identifier, name=name)
                )
            elif identifier not in decompositions and name not in self.operators:
                problems.append(
                    _("{id}: '{name}' no es una acción ni se descompone", id=identifier, name=name)
                )
        if problems:
            return problems
        states = [self.initial_state()]
        for index, (identifier, task) in enumerate(plan.actions):
            try:
                operator, binding = self.action(task[0], list(task[1:]))
                applicable = self.applicable(operator, binding, states[-1])
            except SimulationError as error:
                return [f"{identifier}: {error}"]
            if not applicable:
                return [
                    _(
                        "la acción {index} del plan, {task}, no es aplicable",
                        index=index,
                        task=_text(task),
                    )
                ]
            states.append(self.successor(operator, binding, states[-1]))
        if self.problem.goal is not None and not self.holds(self.problem.goal, {}, states[-1]):
            problems.append(_("el plan no alcanza el objetivo"))
        position = {identifier: i for i, (identifier, _task) in enumerate(plan.actions)}
        leaves: dict[int, list[int]] = {}

        def actions_of(identifier: int) -> list[int]:
            """Las posiciones de las acciones que salen de una tarea (sin recursión: hay
            descomposiciones de miles de niveles)."""
            if identifier in position:
                return [position[identifier]]
            pending = [identifier]
            while pending:
                current = pending[-1]
                children = [c for c in decompositions[current].subtasks if c not in position]
                missing = [c for c in children if c not in leaves]
                if missing:
                    pending.extend(missing)
                    continue
                pending.pop()
                if current not in leaves:
                    leaves[current] = sorted(
                        p
                        for child in decompositions[current].subtasks
                        for p in ([position[child]] if child in position else leaves[child])
                    )
            return leaves[identifier]

        for d in plan.decompositions:
            problems += self._check_decomposition(d, tasks, states, actions_of)
        problems += self._check_root(plan.root, tasks, states, actions_of)
        return problems

    def _check_decomposition(
        self,
        d: Decomposition,
        tasks: dict[int, Task],
        states: list[State],
        actions_of: Callable[[int], list[int]],
    ) -> list[str]:
        method = next((m for m in self.methods.get(d.task[0], []) if m.name == d.method), None)
        if method is None:
            return [
                _(
                    "{id}: '{task}' no tiene ningún método '{method}'",
                    id=d.id,
                    task=d.task[0],
                    method=d.method,
                )
            ]
        binding = self._unify(method, d.task)
        subtasks = method.network.subtasks
        if binding is None:
            return [
                _(
                    "{id}: el método '{method}' no descompone {task}",
                    id=d.id,
                    method=d.method,
                    task=_text(d.task),
                )
            ]
        if len(subtasks) != len(d.subtasks):
            return [
                _(
                    "{id}: el método '{method}' tiene {expected} subtareas y el plan le da {count}",
                    id=d.id,
                    method=d.method,
                    expected=len(subtasks),
                    count=len(d.subtasks),
                )
            ]
        positions = actions_of(d.id)
        condition = _conjunction(
            method.precondition if positions else None, method.network.constraints
        )
        state = states[positions[0]] if positions else states[0]
        problem = _(
            "{id}: las subtareas no encajan con el método '{method}' en un orden que respete "
            "los suyos",
            id=d.id,
            method=d.method,
        )
        for chosen, extended in self._matchings(method, d.subtasks, tasks, binding):
            found = self.bindings(
                method.parameters, condition, state, random.Random(0), binding=extended
            )
            if next(found, None) is None:
                problem = _(
                    "{id}: no se cumple la precondición o las restricciones de '{method}'",
                    id=d.id,
                    method=d.method,
                )
                continue
            unordered = _unordered(method.network, chosen, actions_of)
            if unordered is None:
                return []
            first, second = unordered
            problem = _(
                "{id}: '{method}' ordena {first} antes que {second}, y el plan no",
                id=d.id,
                method=d.method,
                first=first,
                second=second,
            )
        return [problem]

    def _matchings(
        self,
        method: Method,
        listed: Sequence[int],
        tasks: dict[int, Task],
        binding: Binding,
        budget: int = 100_000,
    ) -> Iterator[tuple[list[int], Binding]]:
        """Los emparejamientos de las subtareas de un método con las tareas ``listed`` del plan,
        como los busca pandaPIparser: cada tarea de la lista es una subtarea del método con el
        mismo nombre y argumentos compatibles (y de sus tipos), y la lista respeta los órdenes
        del método (cada una es una subtarea cuyas predecesoras ya están en la lista). Da el
        identificador de cada subtarea, en el orden del método, y las variables."""
        network = method.network
        subtasks = network.subtasks
        if len(listed) != len(subtasks):
            return
        if not subtasks:
            yield [], binding
            return
        types = {p.name: p.type for p in method.parameters}
        predecessors: list[set[int]] = [set() for _subtask in subtasks]
        for before, after in _order_pairs(network):
            predecessors[after].add(before)
        chosen = [0] * len(subtasks)

        def options(done: frozenset[int], binding: Binding) -> Iterator[tuple[int, Binding]]:
            task = tasks[listed[len(done)]]
            for index, subtask in enumerate(subtasks):
                if index not in done and predecessors[index] <= done:
                    extended = self._match(subtask.task, task, binding, types)
                    if extended is not None:
                        yield index, extended

        # En profundidad, con una pila: las redes iniciales pueden tener cientos de tareas.
        stack = [(frozenset[int](), options(frozenset(), binding))]
        while stack and budget > 0:
            budget -= 1
            done, alternatives = stack[-1]
            option = next(alternatives, None)
            if option is None:
                stack.pop()
                continue
            index, extended = option
            chosen[index] = listed[len(done)]
            now = done | {index}
            if len(now) == len(subtasks):
                yield list(chosen), extended
            else:
                stack.append((now, options(now, extended)))

    def _match(
        self,
        pattern: SList,
        task: Task,
        binding: Binding,
        types: dict[str, str | tuple[str, ...]],
    ) -> Binding | None:
        """``binding`` ampliado para que ``pattern`` (con variables) sea ``task``; ``None`` si
        no encaja (o algún valor no es del tipo de su variable)."""
        if len(pattern) != len(task) or pattern[0] != task[0]:
            return None
        extended = dict(binding)
        for term, value in zip(pattern[1:], task[1:], strict=True):
            if not isinstance(term, str):
                return None
            if term.startswith("?"):
                if extended.get(term, value) != value:
                    return None
                if term in types and value not in self.typed(types[term]):
                    return None
                extended[term] = value
            elif term != value:
                return None
        return extended

    def _check_root(
        self,
        root: list[int],
        tasks: dict[int, Task],
        states: list[State],
        actions_of: Callable[[int], list[int]],
    ) -> list[str]:
        """Que las tareas de ``root`` sean las de la red inicial (con sus restricciones y
        órdenes), en algún emparejamiento como los de los métodos."""
        network = self.problem.htn
        if network is None:
            return [] if not root else [_("el problema no tiene red inicial y el plan sí")]
        if len(network.subtasks) != len(root):
            return [
                _(
                    "la red inicial tiene {expected} tareas y root da {count}",
                    expected=len(network.subtasks),
                    count=len(root),
                )
            ]
        head = SList(0)
        head.append(_TOP)
        top = Method(_TOP, list(network.parameters), head, network, None, head)
        condition = network.constraints if network.constraints is not None else SList(0)
        for chosen, binding in self._matchings(top, root, tasks, {}):
            if _unordered(network, chosen, actions_of) is not None:
                continue
            found = self.bindings(
                network.parameters, condition, states[0], random.Random(0), binding=binding
            )
            if next(found, None) is not None:
                return []
        return [_("las tareas de root no encajan con la red inicial (o con sus órdenes)")]

    # --- Estados y tareas al azar ----------------------------------------------------------

    def random_task(self, name: str, rng: random.Random) -> Task | None:
        """Una instancia al azar de la tarea ``name`` (``None`` si algún tipo no tiene objetos)."""
        signature = self.tasks.get(name)
        if signature is None:
            return None
        arguments = []
        for parameter in signature.parameters:
            objects = self.objects_of(parameter.type)
            if not objects:
                return None
            arguments.append(rng.choice(objects))
        return (name, *arguments)

    def random_walk(self, state: State, steps: int, rng: random.Random) -> State:
        """El estado tras ``steps`` acciones al azar (prefiriendo estados nuevos)."""
        visited = {state.atoms}
        for _step in range(steps):
            operators = list(self.operators.values())
            rng.shuffle(operators)
            fallback = None
            chosen = None
            for operator in operators:
                precondition = operator.fields.get(":precondition", SList(0))
                binding = next(self.bindings(operator.parameters, precondition, state, rng), None)
                if binding is None:
                    continue
                successor = self.successor(operator, binding, state)
                if successor.atoms not in visited:
                    chosen = successor
                    break
                fallback = fallback or successor
            chosen = chosen or fallback
            if chosen is None:
                break
            state = chosen
            visited.add(state.atoms)
        return state

    def network_tasks(self, network: TaskNetwork, rng: random.Random) -> list[Task] | None:
        """Las tareas de una red inicial, con sus variables (``:parameters``) ligadas al azar
        cumpliendo sus restricciones; ``None`` si no hay ninguna forma."""
        condition = network.constraints if network.constraints is not None else SList(0)
        state = self.initial_state()
        binding = next(self.bindings(network.parameters, condition, state, rng), None)
        if binding is None:
            return None
        return [self.ground(subtask.task, binding) for subtask in network.subtasks]


def _conjunction(*parts: object) -> SList:
    result = SList(0)
    result.append("and")
    for part in parts:
        if isinstance(part, SList) and part:
            result.append(part)
    return result


def _text(task: Task) -> str:
    return "(" + " ".join(task) + ")"


def _order_pairs(network: TaskNetwork) -> list[tuple[int, int]]:
    """Los pares de posiciones (antes, después) que ordena una red."""
    if network.ordered:
        return [(i, i + 1) for i in range(len(network.subtasks) - 1)]
    return _positions(network)


def _unordered(
    network: TaskNetwork, chosen: list[int], actions_of: Callable[[int], list[int]]
) -> tuple[int, int] | None:
    """Dos subtareas (sus identificadores en el plan) que la red ordena y cuyas acciones no
    van en ese orden; ``None`` si las acciones respetan todos los órdenes."""
    for a, b in _order_pairs(network):
        before, after = actions_of(chosen[a]), actions_of(chosen[b])
        if before and after and max(before) > min(after):
            return chosen[a], chosen[b]
    return None


def _positions(network: TaskNetwork) -> list[tuple[int, int]]:
    """Las restricciones de orden de una red, por posición de las subtareas."""
    index = {s.id: i for i, s in enumerate(network.subtasks) if s.id is not None}
    return [(index[a], index[b]) for a, b in network.ordering if a in index and b in index]


def _linearize(
    size: int, ordering: Sequence[tuple[int, int]], ordered: bool, rng: random.Random
) -> list[int]:
    """Un orden de ``size`` elementos que respeta ``ordering`` (al azar entre los posibles);
    el dado si ``ordered``. Si hay ciclos, los que quedan van en su orden."""
    if ordered or size <= 1:
        return list(range(size))
    after: dict[int, set[int]] = {i: set() for i in range(size)}
    incoming = [0] * size
    for before, later in ordering:
        if later not in after[before]:
            after[before].add(later)
            incoming[later] += 1
    available = [i for i in range(size) if not incoming[i]]
    order: list[int] = []
    while available:
        chosen = available.pop(rng.randrange(len(available)))
        order.append(chosen)
        for later in sorted(after[chosen]):
            incoming[later] -= 1
            if not incoming[later]:
                available.append(later)
    order += [i for i in range(size) if i not in order]
    return order


class PlanFormatError(ValueError):
    """Un plan jerárquico que no está en el formato de las IPC."""


def read_plan(text: str, *, keep_case: bool = False) -> HTNPlan:
    """Lee un plan jerárquico en el formato de las IPC: las líneas entre ``==>`` y ``<==``
    (acciones ``id nombre args``, ``root ids`` y tareas ``id nombre args -> método ids``).
    Los nombres pasan a minúsculas, salvo con ``keep_case``. El estado final queda sin calcular
    (el inicial vacío)."""
    actions: list[tuple[int, Task]] = []
    root: list[int] = []
    decompositions: list[Decomposition] = []
    inside = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if line == "==>":
            inside = True
            continue
        if line == "<==":
            break
        if not inside or not line:
            continue
        words = (line if keep_case else line.lower()).split()
        try:
            if words[0].lower() == "root":
                root = [int(w) for w in words[1:]]
            elif "->" in words:
                arrow = words.index("->")
                identifier, *task = words[:arrow]
                method, *subtasks = words[arrow + 1 :]
                decompositions.append(
                    Decomposition(
                        int(identifier), tuple(task), method, tuple(int(w) for w in subtasks)
                    )
                )
            else:
                identifier, *task = words
                actions.append((int(identifier), tuple(task)))
        except (ValueError, IndexError):
            raise PlanFormatError(f"{number}: {raw.strip()}") from None
    if not inside:
        raise PlanFormatError("==>")
    return HTNPlan(actions, root, decompositions, State(frozenset(), frozenset(), {}))
