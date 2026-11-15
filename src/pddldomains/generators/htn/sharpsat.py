"""SharpSAT (IPC 2023, HTN de orden total), portado de ``generate_3sat.py`` y ``cnf2hddl.py``.

Los originales están en ``total-order/SharpSAT/`` de ipc2023-htn/ipc2023-domains (commit
``46a5665``), de Dominik Schreiber. No declaran licencia; la traducción se incluye con esta
atribución (ver ``LICENCIAS.md``). ``generate_3sat.py`` genera una fórmula 3-SAT al azar en
la transición de fase (4,27 cláusulas por variable) y ``cnf2hddl.py`` la convierte en un
problema que cuenta sus modelos.

Son traducciones literales: con el mismo número de variables y la misma semilla, la misma
fórmula (el original inicializa ``random`` con la semilla como texto) y el mismo problema.
Los tests comprueban el conversor regenerando los problemas de la IPC del catálogo a partir
de sus fórmulas.
"""

import random
from pathlib import Path
from typing import Any

from pddldomains.generators.base import GeneratorError, Param
from pddldomains.generators.htn.base import PortedGenerator
from pddldomains.i18n import _


def random_3sat(variables: int, seed: int | None) -> str:
    """La fórmula que escribe ``generate_3sat.py variables seed`` (en DIMACS CNF)."""
    rng = random.Random(str(seed)) if seed is not None else random.Random()
    clauses = int(4.27 * variables)
    out = f"p cnf {variables} {clauses}\n"
    for _clause in range(clauses):
        literals: list[int] = []
        for _i in range(3):
            literal = 0
            while literal == 0 or literal in literals or -literal in literals:
                literal = rng.randrange(-variables, variables + 1)
            literals.append(literal)
        out += "".join(f"{literal} " for literal in literals) + "0\n"
    return out + "\n"  # print() añade otro salto de línea


def sharpsat_problem(cnf: str, cnf_file: str) -> str:
    """El problema que escribe ``cnf2hddl.py cnf_file`` (con ``cnf`` como contenido).

    ``cnf_file`` sale en el nombre del problema y en un comentario, como en el original.
    """
    clauses: list[list[int]] = []
    variables = 0
    occurrences: dict[int, list[int]] = {}
    units = 0
    lines = cnf.splitlines(keepends=True)
    for line in lines:
        words = line.rstrip().split(" ")
        if words[0] == "p" or words[0].startswith("c") or len(words) <= 1:
            continue
        clause = [int(word) for word in words[:-1]]
        for literal in clause:
            variables = max(variables, abs(literal))
            occurrences.setdefault(literal, []).append(len(clauses))
        if len(clause) == 1:
            units += 1
        clauses.append(clause)
    top = max(variables, len(clauses)) + 2
    numbers = [f"n{i}" for i in range(3, top + 1)]
    facts = [
        f"CLAUSE_COUNT n{len(clauses)}",
        "satisfied_clause_count n0",
        f"unit_clause_count n{units}",
    ]
    facts += [f"SUCCESSOR n{i - 1} n{i}" for i in range(1, top + 1)]
    literals = []
    for i in range(1, variables + 1):
        literals += [f"l{i}p", f"l{i}n"]
        facts += [f"OPPOSITE l{i}p l{i}n", f"OPPOSITE l{i}n l{i}p"]
    names = []
    for i, clause in enumerate(clauses):
        names.append(f"c{i}")
        facts.append(f"clause_length c{i} n{len(clause)}")
        for literal in clause:
            text = f"l{abs(literal)}p" if literal > 0 else f"l{abs(literal)}n"
            facts.append(f"LIT_IN_CLAUSE {text} c{i}")
    for variable in range(1, variables + 1):
        for literal in (variable, -variable):
            text = f"l{variable}p" if literal > 0 else f"l{variable}n"
            where = occurrences.setdefault(literal, [])
            facts.append(f"OCCURRENCE_COUNT {text} n{len(where)}")
            facts += [f"OCCURRENCE_INDEX {text} c{c} n{k + 1}" for k, c in enumerate(where)]
    out = ["", "; #SAT (model counting) problem", "; Generated via cnf2hddl.py by D. Schreiber", ""]
    out.append(f"; Encoded CNF: {cnf_file}")
    out += [f"; {line.rstrip()}" for line in lines]
    out.append("")
    friendly = cnf_file.replace(".", "-").replace("/", "-")
    out += [f"(define (problem sharpsat-{friendly})", "(:domain sharpsat)", "(:objects"]
    for sort, objects in (("number", numbers), ("literal", literals), ("clause", names)):
        if objects:
            out.append(f"    {' '.join(objects)} - {sort}")
    out += [
        ")",
        "(:htn :parameters () :ordered-subtasks (and",
        "    (task1  (count-models n0))",
        "))",
    ]
    out.append("(:init")
    out += [f"    ({fact})" for fact in facts]
    out += [")", "(:goal (and ))", ")"]
    return "\n".join(out) + "\n"


class SharpSATGenerator(PortedGenerator):
    """SharpSAT: contar los modelos de una fórmula proposicional (#SAT).

    Por defecto, una fórmula 3-SAT al azar de ``variables`` variables en la transición de
    fase (4,27 cláusulas por variable), como las de la IPC 2023; con ``cnf``, la de un
    fichero DIMACS CNF (sin cláusulas vacías ni variables repetidas en una cláusula). El
    dominio no tiene callejones sin salida: siempre hay solución, y el plan dice cuántos
    modelos tiene la fórmula.
    """

    name = "htn-sharpsat"
    collection = "ipc-2023-htn-total-order/sharpsat"
    description = "contar los modelos de una fórmula 3-SAT al azar o de un fichero CNF"
    params = (
        Param("variables", int, "3..12", "número de variables de la fórmula al azar", minimum=3),
        Param("cnf", str, "", "fichero DIMACS CNF (en lugar de la fórmula al azar)"),
    )

    def original(self, params: dict[str, Any], seed: int) -> str:
        if params["cnf"]:
            path = Path(params["cnf"])
            try:
                cnf = path.read_text(encoding="utf-8")
            except OSError as error:
                raise GeneratorError(f"{path}: {error.strerror}") from error
            try:
                return sharpsat_problem(cnf, path.name)
            except ValueError as error:
                raise GeneratorError(_("CNF no válido: {error}", error=error)) from error
        name = f"3SAT-{params['variables']}vars-seed{seed}.cnf"
        return sharpsat_problem(random_3sat(params["variables"], seed), name)
