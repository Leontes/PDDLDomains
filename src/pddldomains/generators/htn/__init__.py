"""Los generadores oficiales de las IPC de 2020 y 2023 de HTN, portados a Python.

Cada uno es una traducción del original (con la misma semilla, el mismo problema, salvo
donde el original no es reproducible; ver cada módulo) a la que después se le aplican las
erratas corregidas en la colección del catálogo, como el nombre del dominio. Los que no se
pueden portar sin cambiar la licencia del repositorio (Transport de orden parcial, GPLv3;
Factories-simple, Lamps y Colouring, CC BY-NC-SA 4.0; Blocksworld, cuyo traductor solo
permite el uso no comercial) se ejecutan como generadores externos
(:mod:`pddldomains.generators.external`). PCP no tiene generador: el de su origen necesita
PANDA3 y un resolvedor de PCP aparte.
"""

from pddldomains.generators.base import Generator
from pddldomains.generators.htn.barman import BarmanBDIGenerator
from pddldomains.generators.htn.childsnack import ChildsnackGenerator
from pddldomains.generators.htn.depots import DepotsGenerator
from pddldomains.generators.htn.minecraft import MinecraftPlayerGenerator
from pddldomains.generators.htn.rover import RoverGenerator
from pddldomains.generators.htn.sharpsat import SharpSATGenerator
from pddldomains.generators.htn.snake import SnakeGenerator
from pddldomains.generators.htn.ultralight import UltralightCockpitGenerator
from pddldomains.generators.htn.woodworking import WoodworkingGenerator

#: Los generadores portados, en el orden en que se listan.
PORTED_HTN_GENERATORS: tuple[Generator, ...] = (
    BarmanBDIGenerator(
        "htn-barman-bdi",
        "ipc-2020-htn-total-order/barman-bdi",
        "barman que sirve cócteles (orden total)",
        total_order=True,
        domain="barman_htn",
    ),
    BarmanBDIGenerator(
        "htn-barman-bdi-po",
        "ipc-2020-htn-partial-order/barman-bdi",
        "barman que sirve cócteles (orden parcial)",
        total_order=False,
        domain="barman_agent",
    ),
    ChildsnackGenerator(),
    DepotsGenerator(),
    MinecraftPlayerGenerator(),
    RoverGenerator(),
    SnakeGenerator(),
    WoodworkingGenerator(),
    SharpSATGenerator(),
    UltralightCockpitGenerator(),
)

__all__ = ["PORTED_HTN_GENERATORS"]
