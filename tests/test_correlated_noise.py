"""Ruido correlado en el tiempo (``--noise-model bursts`` y ``stuck``) y compatibilidad de las
trazas con las opciones por defecto.

Los tests estadísticos usan un dominio de lámparas que se encienden y se apagan: 40 átomos
``(on l)`` y 40 fluentes ``(uses l)``, y un plan de 300 acciones al azar (más de 12 000
observaciones). La lámpara ``l0`` no cambia nunca.
"""

import json
import math
import random
import re
from pathlib import Path
from typing import Any

import pytest

from pddldomains import __version__
from pddldomains.cli import main
from pddldomains.pddl import read_domain, read_problem
from pddldomains.traces import Degradation, TraceError, build_trace, execute, parse_plan

DATA = Path(__file__).parent / "datos" / "trazas"

LAMPS = """
(define (domain lamps)
  (:requirements :typing :negative-preconditions :numeric-fluents)
  (:types lamp)
  (:predicates (on ?l - lamp))
  (:functions (uses ?l - lamp))
  (:action turn-on :parameters (?l - lamp) :precondition (not (on ?l))
    :effect (and (on ?l) (increase (uses ?l) 1)))
  (:action turn-off :parameters (?l - lamp) :precondition (on ?l) :effect (not (on ?l))))
"""


def lamps(count: int = 40, steps: int = 300, seed: int = 1) -> tuple[str, str]:
    """Un problema de lámparas (``l0`` siempre apagada) y un plan al azar que no la toca."""
    rng = random.Random(seed)
    names = [f"l{i}" for i in range(count)]
    on = {name for name in names[1:] if rng.random() < 0.5}
    init = " ".join([f"(on {n})" for n in sorted(on)] + [f"(= (uses {n}) 0)" for n in names])
    problem = (
        f"(define (problem lamps) (:domain lamps) (:objects {' '.join(names)} - lamp)"
        f" (:init {init}) (:goal (not (on l0))))"
    )
    plan = []
    for _step in range(steps):
        name = rng.choice(names[1:])
        plan.append(f"({'turn-off' if name in on else 'turn-on'} {name})")
        on ^= {name}
    return problem, "\n".join(plan) + "\n"


PROBLEM, PLAN = lamps()


def trace(degradation: Degradation, problem: str = PROBLEM, plan: str = PLAN) -> dict[str, Any]:
    execution = execute(read_domain(LAMPS), read_problem(problem), parse_plan(plan))
    return build_trace(execution, degradation, world="open")


CLEAN = trace(Degradation())


def atoms(state: dict[str, Any]) -> dict[str, bool | None]:
    """El valor observado de cada átomo (``None`` si es desconocido) en mundo abierto."""
    values: dict[str, bool | None] = dict.fromkeys(state["unknown"])
    values.update(dict.fromkeys(state["true"], True))
    values.update(dict.fromkeys(state["false"], False))
    return values


def wrong(noisy: dict[str, Any], clean: dict[str, Any] = CLEAN) -> list[set[str] | None]:
    """Los átomos observados mal en cada estado (``None`` si el estado falta)."""
    result: list[set[str] | None] = []
    for state, truth in zip(noisy["states"], clean["states"], strict=True):
        if state.get("missing"):
            result.append(None)
            continue
        true = set(truth["true"])
        result.append({a for a, v in atoms(state).items() if v is not None and v != (a in true)})
    return result


def runs(states: list[set[str] | None], atom: str) -> list[tuple[int, int]]:
    """Las rachas (primer estado, longitud) de estados seguidos en que ``atom`` está mal."""
    result, start = [], None
    for index, bad in enumerate([*states, None]):
        if bad is not None and atom in bad:
            start = index if start is None else start
        elif start is not None:
            result.append((start, index - start))
            start = None
    return result


# --- 1. Compatibilidad: con las opciones por defecto, las trazas de siempre ---------------

#: Trazas de referencia guardadas antes de añadir el ruido correlado (tests/datos/trazas/), con
#: sus opciones (``@x.plan`` es el plan x.plan de ese directorio).
REFERENCE = {
    "rubiks-p01-missing30-noise5-s7": "--task rubiks-cube/p01 --missing 30 --noise 5 --seed 7",
    "rubiks-p02-open-states25-noise10-s9": (
        "--task rubiks-cube/p02 --world open --missing-states 25 --noise 10 --seed 9"
    ),
    "labyrinth-p01-clean": "--task labyrinth/p01",
    "counters-p01-missing25-noise20-numeric30-s11": (
        "--task counters/p01 @counters.plan --missing 25 --noise 20 --numeric-noise 30 --seed 11"
    ),
    "zenotravel-p01-missing10-states10-noise15-s2": (
        "--task ipc-2023-numeric/zenotravel/p01 @zenotravel.plan --missing 10 "
        "--missing-states 10 --noise 15 --seed 2"
    ),
    "psr-p02-missing20-noise10-s4": (
        "--task psr-middle-derived-predicates-adl/p02 @psr.plan --missing 20 --noise 10 --seed 4"
    ),
}


def reference_arguments(name: str) -> list[str]:
    return [str(DATA / a[1:]) if a.startswith("@") else a for a in REFERENCE[name].split()]


def normalized(text: str) -> str:
    """El texto de una traza sin lo que depende de la instalación: la versión de pddldomains y
    la ruta del plan (la de los planes de fuera del catálogo es absoluta)."""
    text = re.sub(r'"generator": "pddldomains [^"]*"', '"generator": "pddldomains"', text)
    return re.sub(r'"file": "[^"]*\.plan"', '"file": "PLAN"', text)


@pytest.mark.parametrize("name", sorted(REFERENCE))
def test_default_traces_are_unchanged(name: str, tmp_path: Path) -> None:
    output = tmp_path / "trace.json"
    main(["trace", *reference_arguments(name), "-o", str(output)])
    expected = (DATA / f"{name}.json").read_text(encoding="utf-8")
    assert normalized(output.read_text(encoding="utf-8")) == normalized(expected)
    assert f'"generator": "pddldomains {__version__}"' in output.read_text(encoding="utf-8")


def test_default_traces_have_no_new_fields() -> None:
    degradation = trace(Degradation(noise=10, seed=1))["degradation"]
    assert not {"noise_model", "noise_length", "noisy_atoms", "noisy_values"} & set(degradation)


# --- 2 y 3. Reproducible y anidado ----------------------------------------------------------


def test_reproducible() -> None:
    degradation = Degradation(noise=20, noise_model="bursts", noise_length=5, seed=3)
    assert trace(degradation) == trace(degradation)
    other = Degradation(noise=20, noise_model="bursts", noise_length=5, seed=4)
    assert wrong(trace(degradation)) != wrong(trace(other))
    # Otro problema (otra ejecución) con la misma semilla tiene sus propios episodios.
    problem, plan = lamps(seed=2)
    renamed = trace(degradation, problem.replace("(problem lamps)", "(problem otro)"), plan)
    assert wrong(renamed, trace(Degradation(), problem, plan)) != wrong(
        trace(degradation, problem, plan), trace(Degradation(), problem, plan)
    )


def test_nested() -> None:
    def bad(noise: float) -> list[set[str] | None]:
        return wrong(trace(Degradation(noise=noise, noise_model="bursts", noise_length=5, seed=8)))

    less, more = bad(10), bad(20)
    assert any(less)
    for a, b in zip(less, more, strict=True):
        assert a is not None and b is not None and a <= b


def test_stuck_nests_episodes_but_not_errors() -> None:
    # Con stuck, los episodios están anidados (son los de bursts), pero los errores no tienen
    # por qué: un episodio más largo puede empezar antes y congelar otro valor.
    def run(noise: float) -> dict[str, Any]:
        return trace(Degradation(noise=noise, noise_model="stuck", noise_length=5, seed=8))

    less, more = run(10)["degradation"], run(20)["degradation"]
    assert less["noisy_atoms"] < more["noisy_atoms"]
    bursts = [
        wrong(trace(Degradation(noise=n, noise_model="bursts", noise_length=5, seed=8)))
        for n in (10, 20)
    ]
    assert less["noisy_atoms"] == sum(map(len, bursts[0]))  # type: ignore[arg-type]
    assert more["noisy_atoms"] == sum(map(len, bursts[1]))  # type: ignore[arg-type]


# --- 4, 5 y 6. Proporción, duración y fases -------------------------------------------------


@pytest.mark.parametrize(("noise", "length"), [(20, 5), (10, 1), (40, 3)])
def test_proportion(noise: float, length: int) -> None:
    result = trace(Degradation(noise=noise, noise_model="bursts", noise_length=length, seed=2))
    counts = result["degradation"]
    observations = len(result["states"]) * result["universe"]["size"]
    assert observations > 10_000
    assert counts["noisy_atoms"] == counts["flipped_atoms"] == sum(map(len, wrong(result)))  # type: ignore[arg-type]
    p = noise / 100
    # Las unidades independientes son los bloques de cada átomo (de L observaciones).
    sigma = math.sqrt(p * (1 - p) * length / observations)
    assert abs(counts["noisy_atoms"] / observations - p) < 3 * sigma
    # Con los fluentes numéricos, lo mismo.
    values = observations  # 40 fluentes, como átomos
    assert counts["noisy_values"] == counts["perturbed_values"]
    assert abs(counts["noisy_values"] / values - p) < 3 * sigma


def test_duration_and_phases() -> None:
    length, noise = 5, 30
    result = wrong(
        trace(Degradation(noise=noise, noise_model="bursts", noise_length=length, seed=6))
    )
    last = len(result) - 1
    inside, starts = [], set()
    for atom in CLEAN["states"][0]["true"] + CLEAN["states"][0]["false"]:
        for start, duration in runs(result, atom):
            if start > 0 and start + duration - 1 < last:  # sin tocar los extremos
                inside.append(duration)
                starts.add(start % length)
    assert len(inside) > 100
    assert all(duration % length == 0 for duration in inside)
    expected = length / (1 - noise / 100)
    assert abs(sum(inside) / len(inside) - expected) < 0.15 * expected
    assert len(starts) > 1  # cada átomo tiene su fase: los bloques no empiezan a la vez


def test_numeric_bursts_keep_their_factor() -> None:
    noisy = trace(Degradation(noise=30, noise_model="bursts", noise_length=4, seed=5))
    episodes = 0
    for term in CLEAN["states"][0]["values"]:
        ratios = []
        for state, truth in zip(noisy["states"], CLEAN["states"], strict=True):
            true_value = truth["values"][term]
            observed = state["values"][term]
            ratio = (observed - true_value) / (abs(true_value) or 1)
            ratios.append(None if observed == true_value else round(ratio, 6))
        # Dos episodios nunca están pegados (un episodio es una racha máxima), así que en cada
        # racha el factor es el mismo: la misma dirección y la misma proporción, hasta un 10 %.
        for previous, current in zip(ratios, ratios[1:], strict=False):
            if current is not None:
                assert abs(current) <= 0.1
                if previous is not None:
                    assert current == previous
                    episodes += 1
    assert episodes > 50


# --- 7. stuck -------------------------------------------------------------------------------


def test_stuck_freezes_the_first_value_of_each_episode() -> None:
    options: dict[str, Any] = {"noise": 30, "noise_length": 4, "seed": 9}
    # Con la misma semilla, los episodios de stuck son los de bursts (las mismas claves), y en
    # bursts una observación está mal justo cuando está en un episodio.
    episodes = wrong(trace(Degradation(noise_model="bursts", **options)))
    stuck = trace(Degradation(noise_model="stuck", **options))
    truth = [set(state["true"]) for state in CLEAN["states"]]
    errors = 0
    for atom in CLEAN["states"][0]["true"] + CLEAN["states"][0]["false"]:
        episode_runs = runs(episodes, atom)
        in_episode = {s: start for start, n in episode_runs for s in range(start, start + n)}
        for index, state in enumerate(stuck["states"]):
            value = atoms(state)[atom]
            if index in in_episode:
                assert value == (atom in truth[in_episode[index]])
                errors += value != (atom in truth[index])
            else:
                assert value == (atom in truth[index])
    counts = stuck["degradation"]
    assert counts["flipped_atoms"] == errors < counts["noisy_atoms"]
    # Un átomo que no cambia nunca no se observa mal nunca.
    assert all("(on l0)" not in bad for bad in wrong(stuck) if bad is not None)
    assert counts["noise_model"] == "stuck" and counts["noise_length"] == 4


def test_stuck_numeric_values() -> None:
    options: dict[str, Any] = {"noise": 30, "noise_length": 4, "seed": 9}
    bursts = trace(Degradation(noise_model="bursts", **options))
    stuck = trace(Degradation(noise_model="stuck", **options))
    for term in CLEAN["states"][0]["values"]:
        true_values = [state["values"][term] for state in CLEAN["states"]]
        in_episode = [
            s["values"][term] != t for s, t in zip(bursts["states"], true_values, strict=True)
        ]
        start = 0
        for index, value in enumerate(state["values"][term] for state in stuck["states"]):
            if in_episode[index]:
                start = start if index and in_episode[index - 1] else index
                assert value == true_values[start]
            else:
                assert value == true_values[index]


# --- 8. Los huecos no cortan los episodios --------------------------------------------------


@pytest.mark.parametrize("model", ["bursts", "stuck"])
def test_hidden_states_do_not_cut_episodes(model: str) -> None:
    options: dict[str, Any] = {"noise": 20, "noise_model": model, "noise_length": 5, "seed": 4}
    full = wrong(trace(Degradation(**options)))
    gaps = trace(Degradation(missing=30, missing_states=20, **options))
    hidden = 0
    for bad, all_bad, state in zip(wrong(gaps), full, gaps["states"], strict=True):
        if bad is None:
            continue
        unknown = set(state["unknown"])
        hidden += len(unknown)
        # Lo que se ve está mal exactamente donde lo estaría sin huecos.
        assert all_bad is not None and bad == all_bad - unknown
    assert hidden and gaps["degradation"]["missing_states"]
    # Los huecos son los mismos que con el ruido independiente.
    plain = trace(Degradation(missing=30, missing_states=20, noise=20, seed=4))
    assert [s.get("unknown") for s in plain["states"]] == [s.get("unknown") for s in gaps["states"]]


# --- 9. Comprobaciones ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"noise_model": "sticky"}, "noise_model must be one of"),
        ({"noise_model": "bursts", "noise_length": 0}, "noise_length must be an integer"),
        ({"noise_model": "stuck", "noise_length": 2.5}, "noise_length must be an integer"),
        ({"noise_length": 3}, "noise_length must be 1"),
    ],
)
def test_check(options: dict[str, Any], message: str) -> None:
    with pytest.raises(TraceError, match=message):
        Degradation(noise=10, **options).check()


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = {"domain.pddl": LAMPS, "problem.pddl": PROBLEM, "plan.txt": PLAN}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    arguments = ["trace", *(str(tmp_path / name) for name in files), "--noise", "10"]
    output = tmp_path / "trace.json"
    model = ["--noise-model", "bursts", "--noise-length", "5", "--seed", "7"]
    assert main([*arguments, *model, "-o", str(output)]) == 0
    degradation = json.loads(output.read_text(encoding="utf-8"))["degradation"]
    assert degradation["noise_model"] == "bursts" and degradation["noise_length"] == 5
    assert degradation["noisy_atoms"] == degradation["flipped_atoms"] > 0
    python = trace(Degradation(noise=10, noise_model="bursts", noise_length=5, seed=7))
    assert degradation["noisy_atoms"] == python["degradation"]["noisy_atoms"]
    assert main([*arguments, "--noise-length", "5"]) == 2
    assert "noise_length must be 1" in capsys.readouterr().err
