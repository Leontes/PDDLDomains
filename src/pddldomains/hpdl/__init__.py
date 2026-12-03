"""HPDL (HTN-PDDL), el lenguaje del planificador SIADEX: traducción desde y hacia HDDL.

* :mod:`~pddldomains.hpdl.to_hpdl`: de HDDL a HPDL (reglas T1–T12), con el mapa
  (:class:`TranslationMap`, ``traduccion.json``) para volver de un plan de SIADEX.
* :mod:`~pddldomains.hpdl.reader`: el lector de HPDL y su modelo.
* :mod:`~pddldomains.hpdl.to_hddl`: de HPDL a HDDL (reglas H1–H10).

Lo que se usa desde fuera está aquí.
"""

from pddldomains.hpdl.reader import (
    HPDLDomain,
    HPDLError,
    HPDLProblem,
    read_hpdl_domain,
    read_hpdl_problem,
)
from pddldomains.hpdl.to_hddl import (
    HDDLMap,
    HDDLTranslation,
    hddl_plan_to_hpdl,
    translate_hpdl_domain,
    translate_hpdl_files,
    translate_hpdl_problem,
)
from pddldomains.hpdl.to_hpdl import (
    AUXILIARY_PREFIX,
    MAP_FILE,
    MAP_FORMAT,
    NAME_KINDS,
    NON_SP,
    PARALLEL,
    CollectionTranslation,
    HPDLOptions,
    TranslationError,
    TranslationMap,
    catalog_version,
    plan_to_hddl,
    spelling_of,
    translate_domain,
    translate_files,
    translate_problem,
    translate_tasks,
    write_translation,
)

__all__ = [
    "AUXILIARY_PREFIX",
    "HDDLMap",
    "HDDLTranslation",
    "HPDLDomain",
    "HPDLError",
    "HPDLProblem",
    "hddl_plan_to_hpdl",
    "read_hpdl_domain",
    "read_hpdl_problem",
    "translate_hpdl_domain",
    "translate_hpdl_files",
    "translate_hpdl_problem",
    "MAP_FILE",
    "MAP_FORMAT",
    "NAME_KINDS",
    "NON_SP",
    "PARALLEL",
    "CollectionTranslation",
    "HPDLOptions",
    "TranslationError",
    "TranslationMap",
    "catalog_version",
    "plan_to_hddl",
    "spelling_of",
    "translate_domain",
    "translate_files",
    "translate_problem",
    "translate_tasks",
    "write_translation",
]
