"""Ultralight-Cockpit (IPC 2023, HTN de orden parcial), portado de
``prob_instance_generator.py``.

El original es ``partial-order/Ultralight-Cockpit/generators/prob_instance_generator.py`` de
ipc2023-htn/ipc2023-domains (commit ``46a5665``), de Jane Jean Kiam. No declara licencia; la
traducción se incluye con esta atribución (ver ``LICENCIAS.md``).

El original no tiene semilla: usa ``random`` sin inicializar. El port usa ``random.Random``
con la semilla de la generación, así que da lo mismo que el original tras
``random.seed(semilla)``.

Después se deja como los problemas de la IPC (ver :func:`as_in_the_ipc`) y se le aplican las
erratas de la colección: el dominio es ``UL_domain`` (el original escribe ``lowfuel``) y los
tipos llevan el prefijo ``t_``.
"""

import random
import re
from typing import Any

from pddldomains.generators.base import Param, rename_types, set_domain_name
from pddldomains.generators.htn.base import PortedGenerator

#: La plantilla del original, tal cual (con sus tabuladores y espacios).
_TEMPLATE = (
    "\n"
    "(define (problem pilotfit)\n"
    "    (:domain lowfuel)\n"
    "    (:objects\n"
    "\t\t; ----- cabin accessories\n"
    "\t\tfireExtinguisher - FireExtinguisher\n"
    "\t\t; ----- aircraft parts\n"
    "\t\tmagnetos - Magnetos \n"
    "\t\tengine - Engine\n"
    "\t\tfuelGauge - FuelGauge\n"
    "\t\tmaster - Master\n"
    "\t\tmixtureControl - MixtureControl\n"
    "\t\tthrottle - Throttle\n"
    "\t\theater - CabinHeater\n"
    "\t\tcabin - Cabin\n"
    "\t\tairvent - Airvent\n"
    "\t\tflaps - Flaps\n"
    "\t\tlandingGear - LandingGear\n"
    "\t\tsafetyBelt - SafetyBelt\n"
    "\t\tstick - Stick\n"
    "\t\ttrim - Trim\n"
    "\t\taileron - Aileron\n"
    "\t\trudder - Rudder\n"
    "\t\telectricalSystem - ElectricalSystem\t\t\n"
    "\t\tnose - Nose\n"
    "\t\t; ----- message to the ATC\n"
    "\t\tmayday - MaydayMessage\n"
    "\t\tfireOnStartMessage - FireOnStartMessage \n"
    "\t\telectricalFireOnGroundMessage - ElectricalFireOnGroundMessage \n"
    "\t\telectricalFireOnFlightMessage - ElectricalFireOnFlightMessage \n"
    "\t\tcabinFireOnFlightMessage - CabinFireOnFlightMessage\n"
    "\t\t; ----- control parameters\t\t\t \n"
    "\t\theading - Heading\n"
    "        pitchRate - PitchRate\n"
    "        correctCruisingAirSpeed - Airspeed\n"
    "\t\tspeedZeroKmh - AirspeedHalt\n"
    "\t\tairspeed120kmh - AirspeedForLanding\n"
    "\t\tairspeed100kmh - AirspeedOnFinal\n"
    "\t\tairspeed125kmh - AirSpeedFlyOver\n"
    "\t\tgroundSpeed90kmh - GroundSpeedTakeoff\n"
    "\t\tspeed115kmh - AirspeedTakeOffClimb\n"
    "\t\tminAltitude150ft - AltitudeTakeOffClimb\n"
    "        propellerRatio - PropellerRatio\n"
    "        cruisingAltitude - Altitude\n"
    "\t\taltitude150ft - AltitudeFlyOver\n"
    "\t\tpower3000rpm - PowerBeforeLanding\n"
    "\t\taltitude30ft - LandingAltitude1\n"
    "\t\taltitude2ft - LandingAltitude2\n"
    "\t\tthrustLevel - Thrust\n"
    "\t\tthrottleRatioTakeOffClimb - ThrottleRatioTakeOffClimb\n"
    "\t\t; ----- Parts positions\n"
    "\t\tflapsOnPositionOne - FlapsPositionOne\n"
    "\t\tflapsLandingPosition - FlapsLandingPosition\n"
    "\t\tflapsPositionUp - FlapsPositionUp\n"
    "\t\tstickBackwards - StickLandingPosition\n"
    "\t\taileronNeutralPosition - AileronNeutralPosition\n"
    "\t\trudderOppositePosition - RudderOppositePosition\n"
    "\t\ttrimNeutral - TrimAfterLandingPosition\n"
    "\t\tnoseDown - NoseDown\n"
    "\t\tnoseLiftedSlightly - NoseLiftedSlightly\n"
    "\t\t; ----- External conditions & locations\n"
    "\t\twindSpeedCondition - WindSpeedCondition\n"
    "\t\twindDirectionCondition - WindDirectionCondition\n"
    "\t\theadingCondition - HeadingCondition\n"
    "\t\tairspeedCondition - AirspeedCondition\n"
    "        aerodrome1 - LandingSpot\n"
    "\t\trunwayAerodrome1 - Runway\n"
    "\t\taerodrome1SurfaceCondition - LandingSpotSurfaceCondition\n"
    "\t\taerodrome1SlopeCondition - LandingSpotSlopeCondition\n"
    "\t\taerodrome1ObstructionCondition - LandingSpotObstructionCondition\n"
    "        {}\n"
    "    )\t\n"
    "    (:htn\n"
    "        :tasks(and (precautionary_land))\n"
    "        :ordering()\n"
    "        :constraints()\n"
    "    )\n"
    "    (:init\n"
    "        ; turned on during in-flight\n"
    "\t\t(p_isOn engine)\n"
    "\t\t(p_isOn mixtureControl)\n"
    "\t\t(p_pilotInAirplane)\n"
    "\t\t(p_isOn fuelGauge)\n"
    "\t\t(p_isOn magnetos)\n"
    "\t\t(p_isOn master)\n"
    "\t\t(p_isOpen throttle)\n"
    "\t\t(p_isOn heater)\n"
    "\t\t(not (p_isOpen airvent))\n"
    "\t\t(p_extinguisherExist fireExtinguisher)\t\n"
    "\t\t; flight phases\t\n"
    "\t\t(p_landingSpotClear aerodrome1)\n"
    "\t\t(not (p_reachable aerodrome1))\n"
    "\t\t(p_acceptableLandingCondition aerodrome1SurfaceCondition aerodrome1)\n"
    "\t\t(p_acceptableLandingCondition aerodrome1SlopeCondition aerodrome1)\n"
    "\t\t(p_acceptableLandingCondition aerodrome1ObstructionCondition aerodrome1)\n"
    "        {}\n"
    "    )\n"
    "    (:goal\n"
    "\t\t(and\n"
    "\t\t\t(p_airplaneLanded)\n"
    "\t\t)\n"
    "\t)\n"
    ")\n"
    "    "
)

_ASPECTS = ("Surface", "Slope", "Obstruction")


def ultralight_problem(landing_spots: int, rng: random.Random) -> str:
    """El problema que escribe ``prob_instance_generator.py --num_landingSpots n``."""
    objects: list[str] = []
    init: list[str] = []
    for i in range(1, landing_spots + 1):
        objects += [f"aerodrome{i} - LandingSpot", f"runwayAerodrome{i} - Runway"]
        objects += [
            f"aerodrome{i}{aspect}Condition - LandingSpot{aspect}Condition" for aspect in _ASPECTS
        ]
        facts = [f"(p_landingSpotClear aerodrome{i})", f"(p_reachable aerodrome{i})"]
        facts += [
            f"(p_acceptableLandingCondition aerodrome{i}{aspect}Condition aerodrome{i})"
            for aspect in _ASPECTS
        ]
        for fact in facts:
            init.append(fact if rng.randint(0, 1) == 0 else f"(not {fact})")
    return _TEMPLATE.format("\n".join(objects), "\n".join(init))


def as_in_the_ipc(text: str) -> str:
    """El problema como los de la IPC 2023: sin declarar dos veces los objetos del primer
    aeródromo y con los hechos negativos del estado inicial comentados (``;(not …)``).

    El script del origen no es exactamente el que generó los problemas de la IPC: declara el
    primer aeródromo en la plantilla y otra vez en el bucle, y deja activos los ``(not …)``,
    que pueden contradecir lo que se sortea después para el mismo aeródromo. En los problemas
    de la IPC están comentados, así que vale lo que dicen los hechos positivos.
    """
    seen: set[str] = set()
    lines = []
    in_objects = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("(:objects"):
            in_objects = True
        elif stripped.startswith("(:htn"):
            in_objects = False
        if in_objects and " - " in stripped and not stripped.startswith(";"):
            if stripped in seen:
                continue
            seen.add(stripped)
        lines.append(re.sub(r"^(\s*)(\(not\s)", r"\1;\2", line))
    return "\n".join(lines)


#: Los tipos del dominio de la colección (sin el prefijo).
TYPES = {
    name
    for line in (
        "Accessories EngineControl Communications Location AircraftPart ControlParameter Condition",
        "Magnetos Engine MixtureControl FuelGauge Master Throttle CabinHeater Airvent Cabin",
        "LandingGear Flaps SafetyBelt Stick Trim Aileron Rudder ElectricalSystem Nose",
        "FireExtinguisher Message MaydayMessage FireOnStartMessage ElectricalFireOnGroundMessage",
        "ElectricalFireOnFlightMessage CabinFireOnFlightMessage LandingSpot Runway YawRate",
        "PitchRate RollRate Heading Altitude Airspeed GroundSpeedTakeoff PropellerRatio Power",
        "ThrottleRatio FlapsPositionOne FlapsLandingPosition FlapsPositionUp StickLandingPosition",
        "TrimAfterLandingPosition AileronNeutralPosition RudderOppositePosition NoseDown",
        "NoseLiftedSlightly Position AirspeedForLanding AirspeedHalt AirspeedOnFinal",
        "AirSpeedFlyOver AirspeedTakeOffClimb Thrust PowerBeforeLanding LandingAltitude1",
        "LandingAltitude2 AltitudeFlyOver AltitudeTakeOffClimb ThrottleRatioTakeOffClimb",
        "WindSpeedCondition WindDirectionCondition HeadingCondition AirspeedCondition",
        "LandingSpotSurfaceCondition LandingSpotSlopeCondition LandingSpotObstructionCondition",
    )
    for name in line.split()
}


class UltralightCockpitGenerator(PortedGenerator):
    """Ultralight-Cockpit: un piloto que hace un aterrizaje de precaución con un ultraligero.

    Hay ``landing-spots`` aeródromos, y de cada uno se sortea si está despejado, si se
    llega a él y si su superficie, su pendiente y sus obstáculos permiten aterrizar. No
    siempre hay solución: hace falta algún aeródromo en buenas condiciones (la IPC 2023 quitó
    los problemas que no la tenían).
    """

    name = "htn-ultralight-cockpit"
    collection = "ipc-2023-htn-partial-order/ultralight-cockpit"
    description = "aterrizaje de precaución con un ultraligero (puede no tener solución)"
    params = (Param("landing-spots", int, "1..5", "número de aeródromos", minimum=1),)

    def original(self, params: dict[str, Any], seed: int) -> str:
        return ultralight_problem(params["landing-spots"], random.Random(seed))

    def fix(self, text: str) -> str:
        types = {name: f"t_{name}" for name in TYPES}
        return rename_types(as_in_the_ipc(set_domain_name(text, "UL_domain")), types)
