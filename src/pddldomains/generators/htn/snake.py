"""Snake (IPC 2020 y 2023, HTN de orden total), portado de ``pbgenerator.rb`` y
``generate_combinatorial_problem.py``.

Los originales están en ``total-order/Snake/other/generator/`` de ipc2023-htn/ipc2023-domains
(commit ``46a5665``), de Mauricio Cecilio Magnaguagno (https://github.com/Maumagnaguagno/Snake,
licencia MIT; ver ``LICENCIAS.md``). ``pbgenerator.rb`` convierte un mapa de texto en un
problema; ``generate_combinatorial_problem.py`` (de la IPC 2023) genera mapas al azar.

Son traducciones literales: con el mismo mapa (o el mismo número de huecos y la misma
semilla), el mismo problema. Los tests lo comprueban regenerando los problemas de la IPC
2020 y 2023 del catálogo a partir de sus mapas, guardados en ``tests/datos/htn/snake/``.
"""

import random
from pathlib import Path
from typing import Any

from pddldomains.generators.base import GeneratorError, Param, set_domain_name
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.i18n import _


class SnakeMapError(ValueError):
    """Un mapa de snake que el conversor no admite."""


def combinatorial_map(slots: int, seed: int) -> str:
    """El mapa que escribe ``generate_combinatorial_problem.py slots seed``.

    Tiene ``slots`` huecos de 2×d (d = 2, 4, 6…, en orden al azar) con una entrada y dos
    ratones al fondo. La serpiente solo sale de un hueco de profundidad d si mide como mucho
    2d - 2, así que hay un único orden válido para recorrerlos.
    """
    rng = random.Random(seed)
    width = 1 + 3 * slots
    lines = ["$@" + (width - 2) * " "]
    sizes = [2 * i + 2 for i in range(slots)]
    rng.shuffle(sizes)
    lines.append("#" + slots * " ##")
    depth = 2
    while True:
        row = "#"
        for size in sizes:
            if size + 2 == depth:
                row += "**#"
            elif size + 2 > depth:
                row += "  #"
            else:
                row += "###"
        lines.append(row)
        depth += 2
        if " " not in row and "*" not in row:
            break
    return "\n".join(lines) + "\n"


def snake_problem(text: str, name: str) -> str:
    """El problema que escribe ``pbgenerator.rb`` para el mapa ``text`` (``name``, sin
    extensión, es el nombre del fichero del mapa).

    El mapa usa ``@`` para la cabeza, ``$`` para el cuerpo, ``*`` para los ratones, ``#``
    para las paredes y espacios para las casillas libres. Como en el original, una línea
    final vacía (tras el último salto de línea) cuenta como una fila más.
    """
    x = y = 0
    width: int | None = None
    snake: list[tuple[int, int]] = []
    body: list[tuple[int, int]] = []
    mice: list[tuple[int, int]] = []
    walls: list[tuple[int, int]] = []
    for char in text:
        if char == "@":
            if snake:
                raise SnakeMapError("Multiple snakes are not supported yet")
            snake.append((x, y))
        elif char == "$":
            body.append((x, y))
        elif char == "*":
            mice.append((x, y))
        elif char == "#":
            walls.append((x, y))
        elif char == "\n":
            if width is None:
                width = x
            elif width != x:
                raise SnakeMapError("Width does match previous line")
            x = -1
            y += 1
        x += 1
    if width is None or not snake:
        raise SnakeMapError("Missing snake head @ in problem file")
    # Une las partes del cuerpo a la serpiente (como reject! de Ruby: en cada pasada, en
    # orden, las que tocan a la última parte añadida).
    while body:
        kept = []
        for part in body:
            last = snake[-1]
            if (last[0] == part[0] and abs(last[1] - part[1]) == 1) or (
                abs(last[0] - part[0]) == 1 and last[1] == part[1]
            ):
                snake.append(part)
            else:
                kept.append(part)
        if len(kept) == len(body):
            raise SnakeMapError("Disconnected snake body part")
        body = kept
    locations = horizontal = vertical = ""
    for j in range(y + 1):
        locations += "\n   "
        horizontal += "\n   "
        if j != y:
            vertical += "\n   "
        for i in range(width):
            center = f" px{i}y{j}"
            locations += center
            if i != width - 1:
                right = f"px{i + 1}y{j}"
                horizontal += f" (adjacent{center} {right}) (adjacent {right}{center})"
            if j != y:
                bottom = f"px{i}y{j + 1}"
                vertical += f" (adjacent{center} {bottom}) (adjacent {bottom}{center})"
    connected = "\n    ".join(
        f"(connected viper px{x1}y{y1} px{x2}y{y2})"
        for (x1, y1), (x2, y2) in zip(snake, snake[1:], strict=False)
    )
    mice_text = "\n    ".join(f"(mouse-at px{a}y{b})" for a, b in mice)
    occupied = "\n    ".join(
        f"(occupied px{a}y{b})"
        for a, b in sorted(snake + mice + walls, key=lambda c: c[0] + c[1] * width)
    )
    head, tail = snake[0], snake[-1]
    return f"""(define (problem {name})
  (:domain snake)

  (:objects
    viper - snake{locations} - location
  )

  (:init
    (head viper px{head[0]}y{head[1]})
    {connected}
    (tail viper px{tail[0]}y{tail[1]})

    {mice_text}

    {occupied}
{horizontal}
{vertical}
  )

  (:htn :subtasks (hunt))
)"""


class SnakeGenerator(PortedGenerator):
    """Snake: una serpiente que se come los ratones de un mapa.

    Por defecto genera los mapas combinatorios de la IPC 2023: ``slots`` huecos con dos
    ratones al fondo, que solo se pueden recorrer en un orden (la serpiente crece al comer y
    tiene que poder salir de cada hueco). Siempre tienen solución, pero cuesta encontrarla.
    Con ``map``, convierte un mapa de texto (como los de la IPC 2020): ``@`` la cabeza, ``$``
    el cuerpo, ``*`` los ratones, ``#`` las paredes y espacios las casillas libres.
    """

    name = "htn-snake"
    collection = "ipc-2023-htn-total-order/snake"
    description = (
        "serpiente que se come ratones (mapas combinatorios de la IPC 2023 o un mapa dado)"
    )
    params = (
        Param("slots", int, "2..6", "número de huecos del mapa combinatorio", minimum=1),
        Param("map", str, "", "fichero con un mapa de texto (en lugar del combinatorio)"),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        if params["map"]:
            path = Path(params["map"])
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as error:
                raise GeneratorError(f"{path}: {error.strerror}") from error
            name = path.stem
        else:
            text = combinatorial_map(params["slots"], seed)
            name = f"pb-{params['slots']}slots-seed{seed}"
        try:
            return snake_problem(text, name)
        except SnakeMapError as error:
            raise GeneratorError(_("mapa no válido: {error}", error=error)) from error

    def fix(self, text: str) -> str:
        return set_domain_name(text, "snake-htn")  # la errata de la ficha
