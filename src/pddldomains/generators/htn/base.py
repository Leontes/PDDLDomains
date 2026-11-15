"""Base de los generadores de las IPC de HTN portados a Python."""

from abc import abstractmethod
from typing import Any

from pddldomains.catalog import Collection
from pddldomains.generators.base import GeneratedProblem, Generator, set_problem_name


class PortedGenerator(Generator):
    """Un generador de las IPC de 2020 o 2023 (HTN) portado a Python.

    :meth:`original` escribe el problema como el original, con la misma semilla; después
    :meth:`fix` le aplica las erratas que se han corregido en la colección del catálogo (el
    nombre del dominio, tipos renombrados…) y se le pone el nombre de la generación.
    """

    origin = "ported"

    @abstractmethod
    def original(self, params: dict[str, Any], seed: int) -> str:
        """El problema tal como lo escribe el generador original."""

    def fix(self, text: str) -> str:
        """El problema con las erratas del catálogo corregidas (por defecto, sin cambios)."""
        return text

    def generate(
        self, params: dict[str, Any], seed: int, name: str, collection: Collection
    ) -> GeneratedProblem:
        return GeneratedProblem(set_problem_name(self.fix(self.original(params, seed)), name))
