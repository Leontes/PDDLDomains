"""Childsnack (IPC 2020, HTN de orden total), portado de ``child-snack-generator.py``.

El original es ``total-order/Childsnack/other/child-snack-generator.py`` de
panda-planner-dev/ipc2020-domains (commit ``9e31324``), de Raquel Fuentetaja y Tomás de la
Rosa (el generador de la IPC 2014, adaptado para escribir la red de tareas). No declara
licencia; la traducción se incluye con esta atribución (ver ``LICENCIAS.md``). Solo se ha
portado la variante ``pool``, la del catálogo.

Es una traducción literal, con una diferencia: el original escribe los niños alérgicos y
los que no lo son recorriendo un ``set``, en un orden que cambia de una ejecución de Python
a otra; el port los escribe en el orden de los niños. Con la misma semilla, el problema es
el del original salvo el orden de esas líneas.
"""

import math
import random
from typing import Any

from pddldomains.generators.base import Param
from pddldomains.generators.htn.base import PortedGenerator


def _names(prefix: str, n: int) -> list[str]:
    return [f"{prefix}{i}" for i in range(1, n + 1)]


def childsnack_problem(
    seed: int, children: int, trays: int, gluten_factor: float, const_ratio: float
) -> str:
    """El problema que escribe ``child-snack-generator.py pool seed children trays
    gluten_factor const_ratio``."""
    rng = random.Random(seed)
    sandwiches = _names("sandw", math.ceil(children * const_ratio))
    tables = _names("table", 3)
    kids = _names("child", children)
    breads = _names("bread", children)
    contents = _names("content", children)
    allergic_count = int(children * gluten_factor)
    out = [
        f"; child-snack task with {children} children and {gluten_factor} gluten factor ",
        f"; constant factor of {const_ratio}",
        f"; random seed: {seed}",
        "",
        "(define (problem prob-snack)",
        "  (:domain child-snack)",
        "  (:objects",
        f"    {' '.join(kids)} - child",
        f"    {' '.join(breads)} - bread-portion",
        f"    {' '.join(contents)} - content-portion",
        f"    {' '.join(_names('tray', trays))} - tray",
        f"    {' '.join(tables)} - place",
        f"    {' '.join(sandwiches)} - sandwich",
        "  )",
        "  (:htn :parameters () :ordered-subtasks (and",
    ]
    out += [f"     (task{kid} (serve {kid}))" for kid in kids]
    out += ["    ))", "  (:init"]
    out += [f"     (at {tray} kitchen)" for tray in _names("tray", trays)]
    out += [f"     (at_kitchen_bread {bread})" for bread in breads]
    out += [f"     (at_kitchen_content {content})" for content in contents]
    out += [f"     (no_gluten_bread {b})" for b in rng.sample(breads, allergic_count)]
    out += [f"     (no_gluten_content {c})" for c in rng.sample(contents, allergic_count)]
    allergic = set(rng.sample(kids, allergic_count))
    out += [f"     (allergic_gluten {kid})" for kid in kids if kid in allergic]
    out += [f"     (not_allergic_gluten {kid})" for kid in kids if kid not in allergic]
    out += [f"     (waiting {kid} {rng.choice(tables)})" for kid in kids]
    out += [f"     (notexist {sandwich})" for sandwich in sandwiches]
    out += ["  )", "  (:goal", "    (and"]
    out += [f"     (served {kid})" for kid in kids]
    out += ["    )", "  )", ")"]
    return "\n".join(out) + "\n"


class ChildsnackGenerator(PortedGenerator):
    """Childsnack: preparar sándwiches y servirlos a niños, algunos alérgicos al gluten.

    Hay pan y relleno para un sándwich por niño, y una parte (``gluten-factor``) sin gluten,
    tanta como niños alérgicos. ``const-ratio`` es la proporción de nombres de sándwich
    declarados de antemano: con 1 o más, hay solución.
    """

    name = "htn-childsnack"
    collection = "ipc-2020-htn-total-order/childsnack"
    description = "sándwiches para niños, algunos alérgicos al gluten"
    params = (
        Param("children", int, "4..12", "número de niños", minimum=1),
        Param("trays", int, "2..3", "número de bandejas", minimum=1),
        Param("gluten-factor", float, 0.4, "proporción de niños alérgicos al gluten", minimum=0),
        Param("const-ratio", float, 1.0, "sándwiches declarados / niños (al menos 1)", minimum=1),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        return childsnack_problem(
            seed,
            params["children"],
            params["trays"],
            params["gluten-factor"],
            params["const-ratio"],
        )
