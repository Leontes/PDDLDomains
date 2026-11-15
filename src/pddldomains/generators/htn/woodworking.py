"""Woodworking (IPC 2020, HTN de orden total), portado de ``create_woodworking_instance.py``.

El original es ``total-order/Woodworking/other/create_woodworking_instance.py`` de
panda-planner-dev/ipc2020-domains (commit ``9e31324``), el generador de woodworking de la IPC
2008 adaptado para escribir la red de tareas. No declara licencia; la traducción se incluye
con esta atribución (ver ``LICENCIAS.md``).

El original no es reproducible, ni con semilla: recorre conjuntos de cadenas (``set``),
cuyo orden cambia de una ejecución de Python a otra, y sortea sobre ellos. El port los
recorre en un orden fijo (el de inserción), así que con la misma semilla da siempre el mismo
problema, con la misma distribución que el original pero no igual a ninguna ejecución
concreta suya. Todo lo demás (los sorteos, su orden y el texto) es una traducción literal,
incluidas sus rarezas: la máquina ``highspeed-saw`` nunca coincide con el tipo
``highspeed_saw``, así que todas las máquinas empiezan con ``machine_present``. Si todas las
piezas empiezan cortadas, el original escribe ``- board`` sin tableros (PDDL no válido): esa
línea se quita después, con el nombre del dominio de la colección.
"""

import math
import random
import re
from typing import Any

from pddldomains.generators.base import Param, set_domain_name
from pddldomains.generators.htn.base import PortedGenerator

_COLOURS = ["black", "white", "red", "green", "blue", "mauve"]
_WOODS = ["oak", "pine", "cherry", "teak", "mahogany", "beech", "walnut"]
_MACHINES = [
    "highspeed_saw",
    "glazer",
    "grinder",
    "immersion_varnisher",
    "planer",
    "saw",
    "spray_varnisher",
]


class _Part:
    def __init__(self, index: int, woods: list[str], colours: list[str], rng: random.Random):
        self.name = f"p{index}"
        self.rng = rng
        self.goal: dict[str, str] = {
            "treatment": rng.choice(["varnished", "glazed"]),
            "surface_condition": rng.choice(["smooth", "verysmooth"]),
            "colour": rng.choice([*colours, "natural"]),
            "wood": rng.choice(woods),
        }
        self._select_goals()
        self.init: dict[str, str] = {}
        status = rng.choice(["unused"] * 4 + ["available"])
        if status != "unused":
            while True:
                self.init["treatment"] = rng.choice(["varnished", "glazed", "colourfragments"])
                self.init["surface_condition"] = rng.choice(["rough", "smooth", "verysmooth"])
                self.init["wood"] = self.goal["wood"]
                possible = [
                    c for c in dict.fromkeys([*colours, "natural"]) if c != self.goal["colour"]
                ]
                self.init["colour"] = rng.choice(possible)
                if any(self.init[prop] != self.goal[prop] for prop in self.selection):
                    break
                self._select_goals()
        self.size = rng.randint(1, 3)

    def _select_goals(self) -> None:
        count = self.rng.choice([2, 2, 2, 3, 4])
        self.selection = self.rng.sample(list(self.goal), count)


class _Machine:
    def __init__(self, name: str, type_: str) -> None:
        self.name = name
        self.type = type_
        self.colours: dict[str, None] = {}  # un conjunto con orden


def woodworking_problem(parts: int, machines: int, wood_factor: float, rng: random.Random) -> str:
    """El problema que escribe ``create_woodworking_instance.py wood_factor parts machines``."""
    colours = rng.sample(_COLOURS, min(max(round(0.7 * parts), 2), len(_COLOURS)))
    woods = rng.sample(_WOODS, min(max(round(0.25 * parts), 2), len(_WOODS)))
    pieces = [_Part(i, woods, colours, rng) for i in range(parts)]
    # Tableros: para cada madera, las piezas sin usar y madera de sobra, en tableros de 4.
    quantities: dict[str, list[int]] = {}
    for piece in pieces:
        if not piece.init:
            quantities.setdefault(piece.goal["wood"], []).append(piece.size)
    boards: list[tuple[str, str, int, str]] = []
    max_size = 0
    for wood, quantity in quantities.items():
        extra = math.ceil(sum(quantity) * (wood_factor - 1))
        while extra > 3:
            amount = rng.randint(1, 3)
            quantity.append(amount)
            extra -= amount
        quantity.append(extra)
        rng.shuffle(quantity)
        for amounts in zip(
            quantity[::4],
            [*quantity[1::4], 0],
            [*quantity[2::4], 0],
            [*quantity[3::4], 0],
            strict=False,
        ):
            size = sum(amounts)
            max_size = max(max_size, size)
            surface = rng.choice(["rough", "rough", "rough", "smooth"])
            boards.append((f"b{len(boards)}", wood, size, surface))
    tools = {
        type_: [_Machine(f"{type_}{i}", type_) for i in range(machines)]
        for type_ in _MACHINES
        if machines
    }
    # Colores de las máquinas que tratan.
    needed: dict[str, dict[str, None]] = {"varnished": {}, "glazed": {}, "unspecified": {}}
    for piece in pieces:
        if "colour" in piece.selection:
            kind = piece.goal["treatment"] if "treatment" in piece.selection else "unspecified"
            needed[kind][piece.goal["colour"]] = None
    spray = tools.get("spray_varnisher", [])
    immersion = tools.get("immersion_varnisher", [])
    glazers = tools.get("glazer", [])

    def some(group: list[_Machine], share: float) -> list[_Machine]:
        return rng.sample(group, math.ceil(share * len(group)))

    for colour in needed["varnished"]:
        for machine in some(spray, 0.6) + some(immersion, 0.6):
            machine.colours[colour] = None
    for colour in needed["glazed"]:
        for machine in some(glazers, 0.6):
            machine.colours[colour] = None
    for colour in needed["unspecified"]:
        for machine in some(spray, 0.3) + some(immersion, 0.3) + some(glazers, 0.3):
            machine.colours[colour] = None
    for type_ in ("spray_varnisher", "immersion_varnisher", "glazer"):
        for machine in tools.get(type_, []):
            if not machine.colours:
                machine.colours[rng.choice(colours)] = None

    out = [
        f"; woodworking task with {parts} parts and {int(wood_factor * 100)}% wood",
        "; Machines:",
    ]
    out += [f";   {len(group)} {type_}" for type_, group in tools.items()]
    out += ["", "(define (problem wood-prob)", "  (:domain woodworking)", "  (:objects"]
    out += [f"    {' '.join(m.name for m in group)} - {type_}" for type_, group in tools.items()]
    out.append(f"    {' '.join(colours)} - acolour")
    out.append(f"    {' '.join(woods)} - awood")
    out.append(f"    {' '.join(p.name for p in pieces)} - part")
    out.append(f"    {' '.join(b[0] for b in boards)} - board")
    out.append(f"    {' '.join(f's{size}' for size in range(max_size + 1))} - aboardsize")
    out += ["  )", "  (:htn", "    :parameters ("]
    for i in range(1, parts + 1):
        out.append(f"      ?v_{i}_1 - acolour ?v_{i}_2 - surface ?v_{i}_3 - surface")
    out += ["    )", "    :ordered-subtasks (and"]
    for i, piece in enumerate(pieces, 1):
        out.append(f"      (task{piece.name} (process {piece.name} ?v_{i}_1 ?v_{i}_2 ?v_{i}_3))")
    out += ["    )", "  )", "  (:init"]
    out += [
        "    (grind_treatment_change varnished colourfragments)",
        "    (grind_treatment_change glazed untreated)",
        "    (grind_treatment_change untreated untreated)",
        "    (grind_treatment_change colourfragments untreated)",
        "    (is_smooth smooth)",
        "    (is_smooth verysmooth)",
    ]
    out += [f"    (boardsize_successor s{size} s{size + 1})" for size in range(max_size)]
    for group in tools.values():
        for machine in group:
            out.append(f"    (machine_present {machine.name})")
            out += [f"    (has_colour {machine.name} {colour})" for colour in machine.colours]
    for piece in pieces:
        if piece.init:
            out.append(f"    (available {piece.name})")
            out += [f"    ({prop} {piece.name} {value})" for prop, value in piece.init.items()]
        else:
            out.append(f"    (unused {piece.name})")
        out.append(f"    (goalsize {piece.name} {['small', 'medium', 'large'][piece.size - 1]})")
    for board, wood, size, surface in boards:
        out.append(f"    (boardsize {board} s{size})")
        out.append(f"    (wood {board} {wood})")
        out.append(f"    (surface_condition {board} {surface})")
        out.append(f"    (available {board})")
    out += ["  )", "  (:goal", "    (and"]
    for piece in pieces:
        out.append(f"    (available {piece.name})")
        out += [f"    ({prop} {piece.name} {piece.goal[prop]})" for prop in piece.selection]
    out += ["    )", "  )", ")"]
    return "\n".join(out) + "\n"


class WoodworkingGenerator(PortedGenerator):
    """Woodworking: máquinas que cortan, cepillan, lijan, barnizan y lacan piezas de madera.

    Cada pieza tiene un objetivo al azar (tratamiento, acabado, color o madera, de dos a
    cuatro cosas) y empieza sin cortar (hay que sacarla de un tablero) o ya cortada, con
    otras propiedades. Los tableros tienen la madera que necesitan las piezas sin cortar, por
    ``wood-factor``, y las máquinas que pintan tienen los colores que se piden: con
    ``wood-factor`` 1 o más, hay solución.
    """

    name = "htn-woodworking"
    collection = "ipc-2020-htn-total-order/woodworking"
    description = "carpintería con varias máquinas (orden total)"
    params = (
        Param("parts", int, "2..6", "número de piezas", minimum=1),
        Param("machines", int, 1, "máquinas de cada tipo", minimum=1),
        Param("wood-factor", float, 1.0, "madera disponible / necesaria", minimum=1),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        return woodworking_problem(
            params["parts"], params["machines"], params["wood-factor"], random.Random(seed)
        )

    def fix(self, text: str) -> str:
        # Si todas las piezas empiezan cortadas, no hay tableros y el original escribe la
        # línea "- board" sin nombres, que no es PDDL válido: se quita.
        text = re.sub(r"\n[ \t]*- board[ \t]*(?=\n)", "", text)
        return set_domain_name(text, "woodworking_legal_fewer_htn_groundings")
