"""Rover (IPC 2020, HTN de orden total, versión de GTOHP), portado de ``rovgen.cc``.

El original es ``total-order/Rover-GTOHP/other/rovgen.cc`` de panda-planner-dev/ipc2020-domains
(commit ``9e31324``): el generador de rovers de la IPC 2002 (Derek Long y Maria Fox),
adaptado para escribir la red de tareas. No declara licencia; la traducción se incluye con
esta atribución (ver ``LICENCIAS.md``). Solo se ha portado la versión con tipos y sin tiempo
ni números, la de la colección.

Es una traducción literal: con la misma semilla da exactamente el mismo problema, porque
reproduce ``srandom``/``random`` de glibc y el orden en que el original lo llama, incluidas
sus rarezas, que también tienen los problemas de la IPC:

* ``visible_from`` da, para cada objetivo, los puntos ``waypoint0``, ``waypoint1``… hasta
  tantos como puntos desde los que se ve, no esos puntos;
* algunas funciones reciben el mapa por valor y lo que cambian se pierde, pero sortean igual;
* con menos de 3 puntos, un rover puede quedarse sin recorridos y el original lee fuera de un
  vector: el port exige al menos 3.

Lo comprueban los tests con salidas del original guardadas en ``tests/datos/htn/rover/``.

Después se le aplican las erratas de la colección: el dominio es ``rover-gtohp`` y los tipos
van en minúscula (el original los escribe con mayúscula, como en la IPC 2002).
"""

from dataclasses import dataclass, field
from typing import Any

from pddldomains.generators.base import Param, rename_types, set_domain_name
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.generators.rng import RAND_MAX, GlibcRandom


@dataclass
class _Rover:
    location: int
    soil: bool = False
    rock: bool = False
    image: bool = False
    travs: list[tuple[int, int]] = field(default_factory=list)
    cams: list[int] = field(default_factory=list)


@dataclass
class _Camera:
    target: int
    onboard: int
    colour: bool
    high_res: bool
    low_res: bool


class _Rovgen:
    """El estado y los sorteos de ``RoverDom`` (el constructor del original)."""

    def __init__(
        self, seed: int, rovers: int, waypoints: int, objectives: int, cameras: int, goals: int
    ) -> None:
        self.seed = seed
        self.rng = GlibcRandom(seed)
        self.n = waypoints
        self.path = self._map(waypoints)
        self.lander = self.rnd(waypoints)
        self.rovers: list[_Rover] = []
        for _rover in range(rovers):
            rover = self._rover(waypoints)
            self._make_visible(rover)
            self.rovers.append(rover)
        self.cameras: list[_Camera] = []
        for _camera in range(cameras):
            camera = self._camera(rovers, objectives)
            self.rovers[camera.onboard].image = True
            self.cameras.append(camera)
        for i, rover in enumerate(self.rovers):
            if rover.image:
                rover.cams += [j for j, c in enumerate(self.cameras) if c.onboard == i]
                if not rover.cams:
                    self.cameras.append(self._camera(rovers, objectives, i))
                    rover.cams.append(len(self.cameras) - 1)
        self.visible_from: list[list[int]] = []
        for _objective in range(objectives):
            self.visible_from.append([self.rnd(waypoints) for _i in range(self.rnd1(waypoints))])
        self.soil_sample: list[bool] = []
        self.rock_sample: list[bool] = []
        self.sunny: list[bool] = []
        for _waypoint in range(waypoints):
            self.soil_sample.append(self.rnd(waypoints) % 2 == 0)
            self.rock_sample.append(self.rnd(waypoints) % 2 == 0)
            self.sunny.append(self.rnd(10) < 3)
        for rover in self.rovers:
            if not any(self.sunny[a] for a, _b in rover.travs):
                self.sunny[rover.travs[self.rnd(len(rover.travs))][0]] = True
        self.goals: list[str] = []
        self.tasks: list[str] = []
        self._goals(goals)

    def rnd(self, limit: int) -> int:
        return int((float(limit) * self.rng.random()) / (RAND_MAX + 1.0))

    def rnd1(self, limit: int) -> int:
        return 1 + self.rnd(limit)

    def _map(self, size: int) -> dict[int, set[int]]:
        path: dict[int, set[int]] = {}
        for _i in range(size):
            for _j in range(5):
                f, t = self.rnd(size), self.rnd(size)
                if f == t:
                    continue
                if f not in path.setdefault(t, set()):
                    path.setdefault(f, set()).add(t)
        # connect(): une las componentes, desde un punto al azar, con el menor punto que
        # falta.
        reached: set[int] = set()
        start = self.rnd(size)
        self._explore(path, start, reached)
        while len(reached) != size:
            following = next(i for i in range(size) if i not in reached)
            path.setdefault(start, set()).add(following)
            start = following
            self._explore(path, start, reached)
        return path

    @staticmethod
    def _explore(path: dict[int, set[int]], start: int, reached: set[int]) -> None:
        queue = [start]
        reached.add(start)
        while queue:
            location = queue.pop(0)
            for i in sorted(path.setdefault(location, set())):
                if i not in reached:
                    queue.append(i)
                    reached.add(i)

    def _linked(self, a: int, b: int) -> bool:
        return b in self.path.get(a, ()) or a in self.path.get(b, ())

    def _rover(self, locs: int) -> _Rover:
        rover = _Rover(self.rnd(locs))
        self.rnd1(10)  # la velocidad de recarga (solo en la versión temporal)
        x = self.rnd(7)
        rover.soil, rover.rock, rover.image = x % 2 == 0, (x // 2) % 2 == 0, (x // 4) % 2 == 0
        radius = locs // 3 + self.rnd(locs)
        reachables = [rover.location]
        while radius and reachables:
            here = reachables.pop(0)
            for i in range(locs):
                if self._linked(here, i) and all(t[1] != i for t in rover.travs):
                    y = self.rnd(10)
                    if y > 2 or not rover.travs:
                        rover.travs += [(here, i), (i, here)]
                        reachables.append(i)
            radius -= 1
        return rover

    def _make_visible(self, rover: _Rover) -> None:
        # El original cambia una copia del mapa: solo cuenta el sorteo.
        lander = self.lander
        if not any(
            lander in self.path.get(a, ()) or lander in self.path.get(b, ()) for a, b in rover.travs
        ):
            self.rnd(len(rover.travs))

    def _camera(self, rovers: int, objectives: int, onboard: int | None = None) -> _Camera:
        target = self.rnd(objectives)
        if onboard is None:
            onboard = self.rnd(rovers)
        x = self.rnd(7)
        return _Camera(target, onboard, x % 2 == 0, (x // 2) % 2 == 0, (x // 4) % 2 == 0)

    def _mode(self, camera: _Camera) -> int:
        """``getmode()``: 3 (colour), 1 (high_res) o 2 (low_res)."""
        tmode = self.rnd1(camera.colour + camera.high_res + camera.low_res)
        mode = 0
        if camera.colour and tmode:
            tmode -= 1
            mode = 3
        if camera.high_res and tmode:
            tmode -= 1
            mode = 1
        if camera.low_res and tmode:
            mode = 2
        return mode

    def _sites(self, kind: str) -> list[int]:
        """Los puntos con muestras de ``kind`` a los que llega un rover que puede analizarlas,
        ordenados por (rover, punto), como el ``set`` del original."""
        samples = self.soil_sample if kind == "soil" else self.rock_sample
        pairs: set[tuple[int, int]] = set()
        for k, rover in enumerate(self.rovers):
            equipped = rover.soil if kind == "soil" else rover.rock
            for v in range(self.n):
                if equipped and samples[v] and any(v in trav for trav in rover.travs):
                    pairs.add((k, v))
        return [v for _k, v in sorted(pairs)]

    def _goals(self, goals: int) -> None:
        soil_goals = self.rnd1(goals) + goals // 3
        rock_goals = self.rnd1(goals) + goals // 3
        image_goals = self.rnd1(goals) + goals // 3
        sites = self._sites("soil")
        soil_goals = min(soil_goals, len(set(sites)))
        visited: set[int] = set()
        i = 0
        while sites and i < soil_goals:
            s = sites[self.rnd(len(sites))]
            if s not in visited:
                self.goals.append(f"(communicated_soil_data waypoint{s})")
                self.tasks.append(f"(task{i} (get_soil_data waypoint{s}))")
                visited.add(s)
                i += 1
        sites = self._sites("rock")
        rock_goals = min(rock_goals, len(set(sites)))
        visited = set()
        i = 0
        while sites and i < rock_goals:
            s = sites[self.rnd(len(sites))]
            if s not in visited:
                self.goals.append(f"(communicated_rock_data waypoint{s})")
                self.tasks.append(f"(task{i + soil_goals} (get_rock_data waypoint{s}))")
                visited.add(s)
                i += 1
        suitable = [
            (v, k)
            for k, rover in enumerate(self.rovers)
            for v, points in enumerate(self.visible_from)
            for w in points
            for trav in rover.travs
            if w in trav and rover.cams
        ]
        image_goals = min(len(suitable), image_goals)
        requests: dict[int, list[int]] = {}
        for i in range(image_goals):
            w, k = suitable[self.rnd(len(suitable))]
            cams = self.rovers[k].cams
            mode = self._mode(self.cameras[cams[self.rnd(len(cams))]])
            mode = mode if mode in (1, 2) else 3
            name = {1: "high_res", 2: "low_res", 3: "colour"}[mode]
            if mode not in requests.setdefault(w, []):
                task = i + rock_goals + soil_goals
                self.goals.append(f"(communicated_image_data objective{w} {name})")
                self.tasks.append(f"(task{task} (get_image_data objective{w} {name}))")
                requests[w].append(mode)

    def write(self) -> str:
        out = [f"(define (problem roverprob{self.seed}) (:domain Rover)\n(:objects\n\t"]
        out.append("general - Lander\n\t")
        out.append("colour high_res low_res - Mode\n\t")
        rovers = range(len(self.rovers))
        out.append("".join(f"rover{i} " for i in rovers) + "- Rover\n\t")
        out.append("".join(f"rover{i}store " for i in rovers) + "- Store\n\t")
        out.append("".join(f"waypoint{i} " for i in range(self.n)) + "- Waypoint\n\t")
        out.append("".join(f"camera{i} " for i in range(len(self.cameras))) + "- Camera\n\t")
        objectives = range(len(self.visible_from))
        out.append("".join(f"objective{i} " for i in objectives) + "- Objective\n\t")
        out.append(")\n\n(:htn :parameters () :ordered-subtasks (and\n")
        out.extend(f"{task}\n" for task in self.tasks)
        out.append("))\n(:init\n")
        for a in sorted(self.path):
            for b in sorted(self.path[a]):
                if a == b or (a in self.path.get(b, ()) and b < a):
                    continue
                out.append(f"\t(visible waypoint{a} waypoint{b})\n")
                out.append(f"\t(visible waypoint{b} waypoint{a})\n")
        for i in range(self.n):
            if self.soil_sample[i]:
                out.append(f"\t(at_soil_sample waypoint{i})\n")
            if self.rock_sample[i]:
                out.append(f"\t(at_rock_sample waypoint{i})\n")
        out.append(f"\t(at_lander general waypoint{self.lander})\n")
        out.append("\t(channel_free general)\n")
        for i, rover in enumerate(self.rovers):
            out.append(f"\t(at rover{i} waypoint{rover.location})\n")
            out.append(f"\t(available rover{i})\n")
            out.append(f"\t(store_of rover{i}store rover{i})\n")
            out.append(f"\t(empty rover{i}store)\n")
            for equipped, what in (
                (rover.soil, "soil_analysis"),
                (rover.rock, "rock_analysis"),
                (rover.image, "imaging"),
            ):
                if equipped:
                    out.append(f"\t(equipped_for_{what} rover{i})\n")
            for a, b in rover.travs:
                out.append(f"\t(can_traverse rover{i} waypoint{a} waypoint{b})\n")
        for i, camera in enumerate(self.cameras):
            out.append(f"\t(on_board camera{i} rover{camera.onboard})\n")
            out.append(f"\t(calibration_target camera{i} objective{camera.target})\n")
            for supported, mode in (
                (camera.colour, "colour"),
                (camera.high_res, "high_res"),
                (camera.low_res, "low_res"),
            ):
                if supported:
                    out.append(f"\t(supports camera{i} {mode})\n")
        for i, points in enumerate(self.visible_from):
            out.extend(f"\t(visible_from objective{i} waypoint{j})\n" for j in range(len(points)))
        out.append(")\n\n(:goal (and\n")
        out.extend(f"{goal}\n" for goal in self.goals)
        out.append("\t)\n)\n)\n")
        return "".join(out)


_TYPES = ("Lander", "Mode", "Rover", "Store", "Waypoint", "Camera", "Objective")


def rover_problem(
    seed: int, rovers: int, waypoints: int, objectives: int, cameras: int, goals: int
) -> str:
    """El problema que escribe ``rovgen seed rovers waypoints objectives cameras goals``."""
    return _Rovgen(seed, rovers, waypoints, objectives, cameras, goals).write()


class RoverGenerator(PortedGenerator):
    """Rover: rovers que toman muestras y fotos y las comunican al módulo de aterrizaje.

    El mapa es un grafo conexo al azar y cada rover recorre una parte. Los objetivos de
    muestras solo se piden en puntos con muestra a los que llega un rover equipado, y los de
    fotos, de objetivos que se ven desde un punto al que llega un rover con cámara (aunque,
    por la rareza de ``visible_from``, esto no basta para que siempre haya solución).
    """

    name = "htn-rover-gtohp"
    collection = "ipc-2020-htn-total-order/rover-gtohp"
    description = "rovers que analizan muestras y toman fotos"
    params = (
        Param("rovers", int, "1..3", "número de rovers", minimum=1),
        Param("waypoints", int, "4..10", "número de puntos de paso", minimum=3),
        Param("objectives", int, "1..3", "número de objetivos", minimum=1),
        Param("cameras", int, "1..3", "número de cámaras", minimum=1),
        Param(
            "goals", int, "1..4", "objetivos de cada clase (más un tercio, como mucho)", minimum=1
        ),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        return rover_problem(
            seed,
            params["rovers"],
            params["waypoints"],
            params["objectives"],
            params["cameras"],
            params["goals"],
        )

    def fix(self, text: str) -> str:
        # El dominio de la colección se llama rover-gtohp (la errata de la ficha) y sus tipos
        # van en minúscula: el original los escribe con mayúscula, como en la IPC 2002, y
        # para pandaPIparser serían otros tipos.
        types = {name: name.lower() for name in _TYPES}
        return rename_types(set_domain_name(text, "rover-gtohp"), types)
