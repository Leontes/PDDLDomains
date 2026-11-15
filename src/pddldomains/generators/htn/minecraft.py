"""Minecraft-Player (IPC 2020, HTN de orden total), portado de
``generate-problem-hddl-player.py``.

El original es ``total-order/Minecraft-Player/generate-problem-hddl-player.py`` de
panda-planner-dev/ipc2020-domains (commit ``9e31324``), de Julia Wichlacz. No declara
licencia; la traducción se incluye con esta atribución (ver ``LICENCIAS.md``).

No es aleatorio: el problema solo depende de las medidas de la casa y del mundo. Es una
traducción literal del script del origen, que no es exactamente el que generó los problemas
de la IPC: declara además como objetos las direcciones ``e w s n``, que el dominio ya declara
como constantes, y cambia algún espacio. Después de traducirlo, se quita esa declaración
repetida (como en los problemas de la IPC). Los tests comprueban que así se regeneran los
problemas de la IPC, salvo los espacios.
"""

import math
from typing import Any

from pddldomains.generators.base import GeneratorError, Param
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.i18n import _


def _reachable(size: int) -> list[str]:
    """Los hechos ``reachable``: cada lugar alcanza los de una esfera de radio 5 (escritos
    exactamente como en el original, con sus saltos de línea y sus repeticiones)."""
    out: list[str] = []

    def put(z: int, x: int, y: int, z2: int, x2: int, y2: int) -> None:
        out.append(f"(reachable l-{z}-{x}-{y} l-{z2}-{x2}-{y2}) ")

    top = size + 1
    for x in range(size + 1):
        for y in range(size + 1):
            for z in range(size + 2):
                out.append("\n")
                for x2 in range(6):
                    for y2 in range(6):
                        if x2 + y2 > 5:
                            break
                        out.append("\n")
                        for z2 in range(5):
                            if z + z2 <= top and x + x2 < top and y + y2 < top:
                                put(z, x, y, z + z2, x + x2, y + y2)
                            if x2 == 0 and y2 == 0 and z2 == 0:
                                continue
                            if x2 == 0 and y2 == 0 and z - z2 >= 0:
                                put(z, x, y, z - z2, x - x2, y - y2)
                                continue
                            if x2 == 0 and y2 == 0:
                                continue
                            if z + z2 <= top and x - x2 >= 0 and y - y2 >= 0:
                                put(z, x, y, z + z2, x - x2, y - y2)
                            if x2 != 0 and y2 != 0:
                                if z + z2 <= top and x + x2 < top and y - y2 >= 0:
                                    put(z, x, y, z + z2, x + x2, y - y2)
                                if z + z2 <= top and x - x2 >= 0 and y + y2 < top:
                                    put(z, x, y, z + z2, x - x2, y + y2)
                            if z2 != 0:
                                if z - z2 >= 0 and x - x2 >= 0 and y - y2 >= 0:
                                    put(z, x, y, z - z2, x - x2, y - y2)
                                if z - z2 >= 0 and x + x2 < top and y + y2 < top:
                                    put(z, x, y, z - z2, x + x2, y + y2)
                                if x2 != 0 and y2 != 0:
                                    if z - z2 >= 0 and x + x2 < top and y - y2 >= 0:
                                        put(z, x, y, z - z2, x + x2, y - y2)
                                    if z - z2 >= 0 and x - x2 >= 0 and y + y2 < top:
                                        put(z, x, y, z - z2, x - x2, y + y2)
    return out


def minecraft_problem(width: int, length: int, height: int, size: int) -> str:
    """El problema que escribe ``generate-problem-hddl-player.py fichero width length height
    size``: construir una casa de piedra de ``width`` × ``length`` × ``height`` en un mundo
    de ``size`` + 1 casillas de lado."""
    out = ["(define (problem house) \n (:domain minecraft) \n (:objects"]
    for h in range(size + 2):
        for l_ in range(size + 1):
            out.append("\n")
            out.extend(f" l-{h}-{l_}-{w}" for w in range(size + 1))
    out.append(" \n - location \n e w s n \n - direction \n")
    out.append("wood stone earth \n - blocktype \n")
    width_loc, length_loc = width - 1, length - 1
    door_loc = math.ceil(width / 2) - 1
    height_loc = height + 1
    out.extend(f" n{n}" for n in range(size + 1))
    out.append(" \n - numbers \n )\n")
    out.append("(:htn :parameters () \n :ordered-subtasks (and ")
    out.append(
        f"(buildhouse l-1-0-0 l-1-0-{length_loc} l-1-{width_loc}-{length_loc} l-1-{width_loc}-0 "
    )
    out.append(f"l-1-{door_loc}-0 l-{height_loc}-0-0  n{length} n{width} n{height} stone))  )")
    out.append("(:init \n ")
    for h in range(size + 2):
        for l_ in range(size + 1):
            out.append("\n")
            out.extend(f"(neighbour l-{h}-{l_}-{w} l-{h}-{l_}-{w + 1} e) " for w in range(size))
    out.append("\n")
    for h in range(size + 2):
        for l_ in range(size + 1):
            out.append("\n")
            out.extend(
                f"(neighbour l-{h}-{l_}-{w} l-{h}-{l_}-{w - 1} w) " for w in range(1, size + 1)
            )
    out.append("\n")
    for h in range(size + 2):
        for w in range(size + 1):
            out.append("\n")
            out.extend(f"(neighbour l-{h}-{l_}-{w} l-{h}-{l_ + 1}-{w} n) " for l_ in range(size))
    out.append("\n")
    for h in range(size + 2):
        for w in range(size + 1):
            out.append("\n")
            out.extend(
                f"(neighbour l-{h}-{l_}-{w} l-{h}-{l_ - 1}-{w} s) " for l_ in range(1, size + 1)
            )
    out.append("\n")
    for l_ in range(size + 1):
        for w in range(size + 1):
            out.append("\n")
            out.extend(f"(on-top l-{h}-{l_}-{w} l-{h + 1}-{l_}-{w}) " for h in range(size + 1))
    out.append("\n")
    out.extend(_reachable(size))
    out.append("\n \n")
    for l_ in range(size + 1):
        out.extend(f"(blockat l-0-{l_}-{w} earth) " for w in range(size + 1))
    out.append("\n")
    for h in range(1, size + 2):
        for l_ in range(size + 1):
            out.append("\n")
            out.extend(f"(empty l-{h}-{l_}-{w}) " for w in range(size + 1))
    out.append("\n \n (player-at l-1-0-0) (isone n1) \n")
    out.extend(f"(prev n{n + 1} n{n}) " for n in range(size))
    out.append("\n ) \n )")
    return "".join(out)


class MinecraftPlayerGenerator(PortedGenerator):
    """Minecraft-Player: un jugador que construye una casa de piedra en un mundo de bloques.

    No es aleatorio: la semilla no cambia nada. El mundo tiene ``world-size`` + 1 casillas
    de lado y ``world-size`` + 2 de alto; la casa tiene que caber en él. Desde un lugar solo
    se alcanzan los que están, como mucho, 4 niveles más arriba, y el jugador no puede subir
    del nivel 0: según los autores, los problemas con algún bloque en el nivel 6 o más
    (``height`` de 5 o más) probablemente no tienen solución.
    """

    name = "htn-minecraft-player"
    collection = "ipc-2020-htn-total-order/minecraft-player"
    description = "construir una casa de piedra en un mundo de bloques (determinista)"
    params = (
        Param("width", int, 3, "ancho de la casa", minimum=2),
        Param("length", int, 3, "largo de la casa", minimum=2),
        Param(
            "height", int, 3, "alto de la casa (con 5 o más, probablemente sin solución)", minimum=1
        ),
        Param(
            "world-size", int, 0, "lado del mundo menos 1 (0: el mayor de las medidas)", minimum=0
        ),
    )

    def check(self, params: dict[str, Any]) -> None:
        size = params["world-size"] or max(params["width"], params["length"], params["height"])
        if max(params["width"], params["length"]) > size + 1 or params["height"] + 1 > size + 1:
            raise GeneratorError(_("la casa no cabe en el mundo: aumente world-size"))

    def original(self, params: dict[str, Any], seed: int) -> str:
        size = params["world-size"] or max(params["width"], params["length"], params["height"])
        return minecraft_problem(params["width"], params["length"], params["height"], size)

    def fix(self, text: str) -> str:
        # Las direcciones son constantes del dominio: no se declaran otra vez como objetos.
        return text.replace(" \n - location \n e w s n \n - direction \n", " \n - location \n", 1)
