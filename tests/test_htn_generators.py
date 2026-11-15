"""Los generadores de las IPC de HTN: los ports a Python y las envolturas de los demás.

Los ports se comparan con salidas de los originales guardadas en ``tests/datos/htn/`` (con
los mismos parámetros y semilla) o regenerando los problemas de la IPC del catálogo. Los
originales se ejecutaron con ``random`` inicializado con la semilla (``random.seed``) los de
Python sin semilla (barman, ultralight); los de C++ (depots, rover), compilados con g++.
"""

import random
import re
from pathlib import Path

import pytest

from pddldomains.catalog import Catalog
from pddldomains.generators import GENERATORS, GeneratorError
from pddldomains.generators.base import rename_types, set_domain_name
from pddldomains.generators.htn.barman import barman_problem
from pddldomains.generators.htn.childsnack import childsnack_problem
from pddldomains.generators.htn.depots import depots_problem
from pddldomains.generators.htn.minecraft import MinecraftPlayerGenerator, minecraft_problem
from pddldomains.generators.htn.rover import rover_problem
from pddldomains.generators.htn.sharpsat import random_3sat, sharpsat_problem
from pddldomains.generators.htn.snake import (
    SnakeGenerator,
    SnakeMapError,
    combinatorial_map,
    snake_problem,
)
from pddldomains.generators.htn.ultralight import UltralightCockpitGenerator, ultralight_problem
from pddldomains.generators.rng import Drand48, GlibcRandom, f32
from pddldomains.lint import lint_problem
from pddldomains.pddl import read_domain, read_text

DATA = Path(__file__).parent / "datos" / "htn"

# --- Generadores de números aleatorios de C ------------------------------------------------


def test_glibc_random_matches_the_c_library() -> None:
    # Valores de srandom()/random() de glibc (compilado con gcc 13).
    expected = {
        0: [1804289383, 846930886, 1681692777, 1714636915, 1957747793],
        1: [1804289383, 846930886, 1681692777, 1714636915, 1957747793],
        42: [71876166, 708592740, 1483128881, 907283241, 442951012],
        242: [1515157867, 2020976164, 1534018813, 2017267368, 1089528584],
        2**31: [1336741213, 1210407648, 1447044896, 337392383, 82502902],
        2**32 - 1: [254925627, 1205188300, 366127624, 1401405153, 76053476],
    }
    for seed, values in expected.items():
        rng = GlibcRandom(seed)
        assert [rng.random() for _value in values] == values, seed


def test_drand48_matches_the_c_library() -> None:
    rng = Drand48(42)
    assert [rng.random() for _i in range(3)] == [
        0.7445250000610066,
        0.342701478718908,
        0.11108528244416149,
    ]


def test_f32_rounds_to_single_precision() -> None:
    assert f32(0.1) == 0.10000000149011612
    assert f32(1.5) == 1.5


# --- Ports exactos: salidas de los originales ----------------------------------------------


def numbers(name: str) -> dict[str, str]:
    """Los parámetros del nombre de un fichero de referencia (``e2-i2-s7`` → {e: 2, …})."""
    return {m[1]: m[2] for m in re.finditer(r"([a-z]+)([\d.]+)", name)}


@pytest.mark.parametrize("path", sorted((DATA / "depots").glob("*.hddl")), ids=lambda p: p.stem)
def test_depots_is_the_original(path: Path) -> None:
    p = {k: int(v) for k, v in numbers(path.stem).items()}
    text = depots_problem(p["e"], p["i"], p["t"], p["p"], p["h"], p["c"], p["s"])
    assert text == path.read_text()


@pytest.mark.parametrize("path", sorted((DATA / "rover").glob("*.hddl")), ids=lambda p: p.stem)
def test_rover_is_the_original(path: Path) -> None:
    p = {k: int(v) for k, v in numbers(path.stem).items()}
    assert rover_problem(p["s"], p["r"], p["w"], p["o"], p["c"], p["g"]) == path.read_text()


@pytest.mark.parametrize("path", sorted((DATA / "barman").glob("*.hddl")), ids=lambda p: p.stem)
def test_barman_is_the_original(path: Path) -> None:
    match = re.fullmatch(r"c(\d+)-i(\d+)-shots(\d+)-(to|po)-seed(\d+)", path.stem)
    assert match
    cocktails, ingredients, shots, seed = (int(match[i]) for i in (1, 2, 3, 5))
    text = barman_problem(cocktails, ingredients, shots, match[4] == "to", random.Random(seed))
    assert text == path.read_text()


@pytest.mark.parametrize("path", sorted((DATA / "ultralight").glob("*.hddl")), ids=lambda p: p.stem)
def test_ultralight_is_the_original(path: Path) -> None:
    p = {k: int(v) for k, v in numbers(path.stem).items()}
    assert ultralight_problem(p["l"], random.Random(p["s"])) == path.read_text()


@pytest.mark.parametrize("path", sorted((DATA / "childsnack").glob("*.hddl")), ids=lambda p: p.stem)
def test_childsnack_is_the_original_except_the_order_of_a_set(path: Path) -> None:
    p = numbers(path.stem)
    text = childsnack_problem(int(p["s"]), int(p["c"]), int(p["t"]), float(p["g"]), float(p["r"]))
    original = path.read_text()
    assert sorted(text.splitlines()) == sorted(original.splitlines())

    # Solo cambia el orden de los alérgicos (el del set del original).
    def without(t: str) -> list[str]:
        return [line for line in t.splitlines() if "allergic_gluten" not in line]

    assert without(text) == without(original)


# --- Ports: regenerar los problemas de la IPC ----------------------------------------------


def catalog_texts(catalog: Catalog, collection: str) -> set[str]:
    return {p.read_bytes().decode() for p in catalog.find(collection).path.glob("p*.hddl")}


def test_snake_regenerates_the_ipc_2023_problems(catalog: Catalog) -> None:
    problems = catalog_texts(catalog, "ipc-2023-htn-total-order/snake")
    generator = SnakeGenerator()
    names = re.findall(r"\(problem pb-(\d+)slots-seed1\)", "".join(problems))
    assert len(names) == len(problems) == 20
    for slots in map(int, names):
        text = snake_problem(combinatorial_map(slots, 1), f"pb-{slots}slots-seed1")
        assert generator.fix(text) in problems, slots


def test_snake_converts_the_ipc_2020_maps(catalog: Catalog) -> None:
    # Los problemas de 2020 salieron de una versión anterior del conversor, con (:htn) antes
    # de (:init): se comparan sin esa línea ni las vacías. El mapa de pb01, reconstruido.
    def lines(text: str) -> list[str]:
        return [
            line
            for line in text.replace("snake-htn", "snake").splitlines()
            if line.strip() and line.strip() != "(:htn :subtasks (hunt))"
        ]

    problems = [lines(t) for t in catalog_texts(catalog, "ipc-2020-htn-total-order/snake")]
    assert lines(snake_problem("*  \n   \n  @", "pb01")) in problems


def test_snake_map_errors() -> None:
    with pytest.raises(SnakeMapError):
        snake_problem("@@\n  \n", "x")
    with pytest.raises(SnakeMapError):
        snake_problem("@ $\n   \n", "x")  # cuerpo desconectado
    with pytest.raises(SnakeMapError):
        snake_problem("@ \n   \n", "x")  # anchos distintos


def test_sharpsat_regenerates_the_ipc_problems(catalog: Catalog) -> None:
    problems = catalog_texts(catalog, "ipc-2023-htn-total-order/sharpsat")
    for text in problems:
        # La fórmula está en los comentarios del propio problema.
        name = re.search(r"; Encoded CNF: (\S+)", text)
        assert name
        block = text.split(name.group(0) + "\n", 1)[1].split("\n\n", 1)[0]
        cnf = "".join(line[2:] + "\n" for line in block.splitlines())
        assert sharpsat_problem(cnf, name.group(1)) == text, name.group(1)


def test_random_3sat_uses_the_seed_as_text() -> None:
    cnf = random_3sat(5, 3)
    assert cnf.startswith("p cnf 5 21\n") and cnf.count(" 0\n") == 21
    rng = random.Random("3")  # como random.seed(sys.argv[2]) en el original
    first: list[int] = []
    while len(first) < 3:
        literal = rng.randrange(-5, 6)
        if literal and literal not in first and -literal not in first:
            first.append(literal)
    assert cnf.splitlines()[1] == " ".join(map(str, first)) + " 0"


def test_minecraft_regenerates_the_ipc_problems(catalog: Catalog) -> None:
    generator = MinecraftPlayerGenerator()
    problems = [
        t.split() for t in catalog_texts(catalog, "ipc-2020-htn-total-order/minecraft-player")
    ]
    found = 0
    for width, length, height, size in [
        (3, 3, 3, 3),
        (3, 4, 3, 4),
        (3, 4, 4, 4),
        (3, 5, 5, 5),
        (4, 4, 4, 4),
        (4, 5, 4, 5),
        (5, 5, 5, 5),
    ]:
        found += generator.fix(minecraft_problem(width, length, height, size)).split() in problems
    assert found == len(problems) == 7


# --- Todos: problemas que encajan con el dominio del catálogo ------------------------------

PORTED = [
    name
    for name, generator in GENERATORS.items()
    if name.startswith("htn-") and generator.origin == "ported"
]


def test_every_ported_generator_is_listed() -> None:
    assert len(PORTED) == 10
    externals = [n for n, g in GENERATORS.items() if n.startswith("htn-") and g.origin != "ported"]
    assert sorted(externals) == [
        "htn-blocksworld-gtohp",
        "htn-blocksworld-hpddl",
        "htn-colouring",
        "htn-factories-simple",
        "htn-lamps",
        "htn-transport-po",
        "htn-walk",
    ]


@pytest.mark.parametrize("name", PORTED)
def test_ported_problems_fit_the_catalog_domain(name: str, catalog: Catalog) -> None:
    generator = GENERATORS[name]
    collection = generator.collection_of(catalog, {})
    domain_text = read_text(collection.path / "domain.hddl")
    domain = read_domain(domain_text)
    spelled = {
        w.lower(): w for w in re.findall(r"[A-Za-z][\w\-]*", re.sub(r";.*", "", domain_text))
    }
    for seed in (1, 2):
        rng = random.Random(seed)
        params = {
            p.name: p.default if p.kind is str else p.resolve(p.default, rng)
            for p in generator.params
        }
        generator.check(params)
        problem = generator.generate(params, seed, f"{name}-s{seed}", collection).problem
        findings = [
            f for f in lint_problem(Path(f"{name}.hddl"), domain, problem) if f.level != "info"
        ]
        assert not [f for f in findings if f.level == "error"], findings
        assert f"(problem {name}-s{seed})" in problem
        # pandaPIparser distingue mayúsculas: los nombres del dominio, como en el dominio.
        for word in re.findall(r"[A-Za-z][\w\-]*", re.sub(r";.*", "", problem)):
            assert spelled.get(word.lower(), word) == word, (name, word)


def test_ultralight_problems_are_written_as_in_the_ipc() -> None:
    text = UltralightCockpitGenerator().fix(ultralight_problem(1, random.Random(4)))
    assert text.count("aerodrome1 - t_LandingSpot") == 1
    assert "(not (" not in text.replace(";(not (", "")
    assert "(:domain UL_domain)" in text and "engine - t_Engine" in text


def test_rename_types_only_renames_types() -> None:
    text = "(:objects engine - Engine e2 - Engine)\n(:init (p_isOn engine)) ; - Engine"
    assert rename_types(text, {"Engine": "t_Engine"}) == (
        "(:objects engine - t_Engine e2 - t_Engine)\n(:init (p_isOn engine)) ; - t_Engine"
    )
    assert set_domain_name("(define (problem p) (:domain a))", "b").endswith("(:domain b))")


def test_parameter_checks() -> None:
    with pytest.raises(GeneratorError):
        GENERATORS["htn-barman-bdi"].check({"cocktails": 3, "ingredients": 3, "shots": 3})
    with pytest.raises(GeneratorError):
        GENERATORS["htn-minecraft-player"].check(
            {"width": 6, "length": 3, "height": 3, "world-size": 3}
        )
    with pytest.raises(GeneratorError):
        GENERATORS["htn-snake"].generate(
            {"slots": 2, "map": "/no/existe.snake"},
            1,
            "x",
            Catalog().find("ipc-2023-htn-total-order/snake"),
        )
