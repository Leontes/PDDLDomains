"""Barman-BDI (IPC 2020, HTN de orden total y parcial), portado de ``generator.py``.

El original es ``total-order/Barman-BDI/generator.py`` (el mismo en ``partial-order``) de
panda-planner-dev/ipc2020-domains (commit ``9e31324``), que no declara licencia; la traducción
se incluye con esta atribución (ver ``LICENCIAS.md``).

El original no tiene semilla: usa ``random`` sin inicializar. El port usa ``random.Random``
con la semilla de la generación, así que da lo mismo que el original tras
``random.seed(semilla)``, con las mismas llamadas y en el mismo orden.
"""

import random
from typing import Any

from pddldomains.generators.base import GeneratorError, Param, set_domain_name
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.i18n import _

_MAX_LEVELS = 3


def _object_line(n: int, name: str) -> str:
    return "".join(f"{name}{i} " for i in range(1, n + 1)) + f"- {name}"


def barman_problem(
    cocktails: int, ingredients: int, shots: int, total_order: bool, rng: random.Random
) -> str:
    """El problema que escribe ``generator.py -c cocktails -i ingredients -s shots [-t]``."""
    lines = [f"(define (problem p-{cocktails}-{ingredients}-{shots})", "(:domain barman_htn)"]
    objects = "(:objects\n\tleft right - hand"
    for n, name in (
        (1, "shaker"),
        (shots, "shot"),
        (ingredients, "ingredient"),
        (ingredients, "dispenser"),
        (cocktails, "cocktail"),
        (3, "level"),
    ):
        objects += f"\n\t{_object_line(n, name)}"
    lines.append(objects + "\n)")
    htn = "(:htn\n\t:parameters ()\n\t:" + ("ordered-" if total_order else "") + "subtasks (and"
    serving = rng.sample(range(1, shots + 1), cocktails)
    for i in range(1, cocktails + 1):
        htn += f"\n\t\t(AchieveContainsShotCocktail shot{serving[i - 1]} cocktail{i})"
    lines.append(htn + "\n\t)\n)")
    atoms = ["(ontable shaker1)"]
    atoms += [f"(ontable shot{i})" for i in range(1, shots + 1)]
    atoms.append("(clean shaker1)")
    atoms += [f"(clean shot{i})" for i in range(1, shots + 1)]
    atoms.append("(empty shaker1)")
    atoms += [f"(empty shot{i})" for i in range(1, shots + 1)]
    atoms += [f"(dispenses dispenser{i} ingredient{i})" for i in range(1, ingredients + 1)]
    atoms += ["(handEmpty left)", "(handEmpty right)"]
    atoms += ["(shakerEmptyLevel shaker1 level1)", "(shakerLevel shaker1 level1)"]
    # (next leveli leveli): así está en el original.
    atoms += [f"(next level{i} level{i})" for i in range(1, _MAX_LEVELS)]
    for i in range(1, cocktails + 1):
        parts = rng.sample(range(1, ingredients + 1), 2)
        atoms.append(f"(cocktailPart1 cocktail{i} ingredient{parts[0]})")
        atoms.append(f"(cocktailPart2 cocktail{i} ingredient{parts[1]})")
    lines.append("(:init " + "".join(f"\n\t{atom}" for atom in atoms) + "\n)")
    lines.append(")")
    return "\n".join(lines) + "\n"


class BarmanBDIGenerator(PortedGenerator):
    """Barman-BDI: un robot camarero que prepara cócteles y los sirve en vasos.

    Cada cóctel se hace con dos ingredientes distintos al azar, y la red pide servir cada
    uno en un vaso distinto, también al azar. Como en el original, tiene que haber más vasos
    que cócteles (uno queda libre para preparar): con eso siempre hay solución.
    """

    params = (
        Param("cocktails", int, "1..4", "número de cócteles", minimum=1),
        Param("ingredients", int, "2..5", "número de ingredientes", minimum=2),
        Param("shots", int, 0, "número de vasos (0: cocktails + 1)", minimum=0),
    )

    def __init__(
        self, name: str, collection: str, description: str, total_order: bool, domain: str
    ) -> None:
        self.name = name
        self.collection = collection
        self.description = description
        self.total_order = total_order
        self.domain = domain

    def check(self, params: dict[str, Any]) -> None:
        if params["shots"] and params["shots"] <= params["cocktails"]:
            raise GeneratorError(_("shots tiene que ser mayor que cocktails"))

    def original(self, params: dict[str, Any], seed: int) -> str:
        shots = params["shots"] or params["cocktails"] + 1
        return barman_problem(
            params["cocktails"], params["ingredients"], shots, self.total_order, random.Random(seed)
        )

    def fix(self, text: str) -> str:
        # En orden parcial, el dominio del catálogo es barman_agent (la errata de la ficha).
        return set_domain_name(text, self.domain)
