"""Depots (IPC 2020, HTN de orden total), portado de ``depots.cc``.

El original es ``total-order/Depots/other/depots.cc`` de panda-planner-dev/ipc2020-domains
(commit ``9e31324``): el generador de depots de la IPC 2002 (Derek Long y Maria Fox),
adaptado para escribir la red de tareas. No declara licencia; la traducción se incluye con
esta atribución (ver ``LICENCIAS.md``).

Es una traducción literal: con la misma semilla da exactamente el mismo problema, porque
reproduce ``srandom``/``random`` de glibc (:class:`~pddldomains.generators.rng.GlibcRandom`)
y el orden en que el original lo llama. En C++ los miembros se inicializan en el orden en que
se declaran, no en el de la lista de inicialización: en una caja se sortea antes el peso que
el palé. Lo comprueban los tests con salidas del original guardadas en
``tests/datos/htn/depots/``.
"""

from dataclasses import dataclass
from typing import Any

from pddldomains.generators.base import Param
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.generators.rng import RAND_MAX, GlibcRandom


@dataclass
class _Crate:
    location: int
    pallet: int
    surface: int = 0
    dpallet: int = 0
    dsurface: int = 0


def depots_problem(
    depots: int,
    distributors: int,
    trucks: int,
    pallets: int,
    hoists: int,
    crates: int,
    seed: int,
) -> str:
    """El problema que escribe ``depots -e … -i … -t … -p … -h … -c … -s seed``."""
    rng = GlibcRandom(seed)

    def rnd(limit: int) -> int:
        return 1 + int((float(limit) * rng.random()) / (RAND_MAX + 1.0))

    locs = depots + distributors
    for _cell in range(locs * locs):  # el mapa de distancias, que no se escribe
        rnd(10)
    pallets = max(pallets, locs)
    hoists = max(hoists, locs)
    truck_locations = []
    for _truck in range(trucks):
        truck_locations.append(rnd(locs))
        rnd(0)  # la capacidad: rnd2(0) llama a random()
        rnd(10)  # la velocidad
    hoist_locations = []
    for i in range(hoists):
        location = rnd(locs)
        rnd(10)  # la potencia
        hoist_locations.append(i + 1 if i < locs else location)
    pallet_locations = []
    for i in range(pallets):
        location = rnd(locs)
        pallet_locations.append(i + 1 if i < locs else location)
    top = [0] * pallets
    dtop = [0] * pallets
    boxes: list[_Crate] = []
    for i in range(crates):
        rnd(0)  # el peso (se declara antes que el palé)
        pallet = rnd(pallets)
        boxes.append(_Crate(pallet_locations[pallet - 1], pallet, top[pallet - 1]))
        top[pallet - 1] = i + 1
    for _attempt in range(2 * crates):
        c = rnd(crates) - 1
        if boxes[c].dpallet:
            continue
        boxes[c].dpallet = rnd(pallets)
        boxes[c].dsurface = dtop[boxes[c].dpallet - 1]
        dtop[boxes[c].dpallet - 1] = c + 1

    def place(location: int) -> str:
        i = location - 1
        return f"depot{i}" if i < depots else f"distributor{i - depots}"

    out = [
        f"(define (problem depot-{depots}-{distributors}-{trucks}-{pallets}-{hoists}-{crates})"
        " (:domain depots)\n(:objects\n\t"
    ]
    for prefix, count, type_ in (
        ("depot", depots, "depot"),
        ("distributor", distributors, "distributor"),
        ("truck", trucks, "truck"),
        ("pallet", pallets, "pallet"),
        ("crate", crates, "crate"),
        ("hoist", hoists, "hoist"),
    ):
        out.append("".join(f"{prefix}{i} " for i in range(count)) + f"- {type_}")
        out.append("\n\t" if type_ != "hoist" else "")
    out.append(")\n\n(:htn :parameters () :ordered-subtasks (and\n")
    # La red apila las cajas en el orden en que tienen que ir.
    stacked: set[int] = set()
    count = 0
    expected = 0
    for i, box in enumerate(boxes):
        if box.dpallet:
            if not box.dsurface:
                out.append(f"\t\t(task{count} (do_put_on crate{i} pallet{box.dpallet - 1}))\n")
                count += 1
                stacked.add(i)
            expected += 1
    while count != expected:
        for i, box in enumerate(boxes):
            if i in stacked or not box.dpallet:
                continue
            if box.dsurface and box.dsurface - 1 in stacked:
                out.append(f"\t\t(task{count} (do_put_on crate{i} crate{box.dsurface - 1}))\n")
                count += 1
                stacked.add(i)
    out.append("\t))\n(:init\n")
    for i in range(pallets):
        clear = f"crate{top[i] - 1}" if top[i] else f"pallet{i}"
        out.append(f"\t(at pallet{i} {place(pallet_locations[i])})\n\t(clear {clear})\n")
    for i in range(trucks):
        out.append(f"\t(at truck{i} {place(truck_locations[i])})\n")
    for i in range(hoists):
        out.append(f"\t(at hoist{i} {place(hoist_locations[i])})\n\t(available hoist{i})\n")
    for i, box in enumerate(boxes):
        under = f"crate{box.surface - 1}" if box.surface else f"pallet{box.pallet - 1}"
        out.append(f"\t(at crate{i} {place(box.location)})\n\t(on crate{i} {under})\n")
    out.append(")\n\n(:goal (and\n")
    for i, box in enumerate(boxes):
        if box.dpallet:
            under = f"crate{box.dsurface - 1}" if box.dsurface else f"pallet{box.dpallet - 1}"
            out.append(f"\t\t(on crate{i} {under})\n")
    out.append("\t)\n))\n")
    return "".join(out)


class DepotsGenerator(PortedGenerator):
    """Depots: camiones y grúas que llevan cajas entre depósitos y distribuidores.

    Las cajas empiezan apiladas al azar en los palés, y cada una va con probabilidad alta a
    un palé al azar (las demás no tienen destino). La red apila las cajas en orden, desde
    abajo. Siempre hay solución: cualquier pila se puede deshacer y rehacer con las grúas y
    los camiones (hay un palé y una grúa en cada sitio, y los camiones van a todos).
    """

    name = "htn-depots"
    collection = "ipc-2020-htn-total-order/depots"
    description = "depósitos con camiones y grúas que apilan cajas"
    params = (
        Param("depots", int, "1..3", "número de depósitos", minimum=1),
        Param("distributors", int, "1..3", "número de distribuidores", minimum=1),
        Param("trucks", int, "1..3", "número de camiones", minimum=1),
        Param("pallets", int, "2..6", "número de palés (al menos uno por sitio)", minimum=1),
        Param("hoists", int, "2..6", "número de grúas (al menos una por sitio)", minimum=1),
        Param("crates", int, "2..10", "número de cajas", minimum=1),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        return depots_problem(
            params["depots"],
            params["distributors"],
            params["trucks"],
            params["pallets"],
            params["hoists"],
            params["crates"],
            seed,
        )
