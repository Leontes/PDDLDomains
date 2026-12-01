# PDDLDomains

**English** · [Español](README.es.md)

A collection of PDDL and HDDL (hierarchical) domains and problems with tools to classify
them, build test datasets, check them for errors, validate plans, generate new random
problems and obtain plan traces.

- **Catalog** (`dominios/`): 81 collections and 1475 problems: 41 in PDDL, from STRIPS to
  PDDL+, and 40 hierarchical (HTN) in HDDL, from IPC 2020 and 2023. Each one is stored once
  in the folder of its origin (`ipc-2011/barman-sequential-satisficing`,
  `ipc-2020-htn-total-order/transport`…), with a card that documents where it comes from and
  which errata have been fixed. The [index](dominios/INDEX.md) lists them by origin, by type
  and by PDDL version.
- **Classification**: by type (`classical`, `temporal`, `preferences`, `pddlplus`…) and by
  PDDL version, on a cumulative scale of six levels (from STRIPS to PDDL+). Both are deduced
  from what each domain **uses** with its problems, not from what it declares.
- **Datasets**: lists of problems chosen with filters (type, requirement, level, size,
  number per collection…) or by hand, as a list of paths, CSV, JSON or exported to a
  directory.
- **Checking**: finds the typical errata of PDDL files (undeclared requirements, repeated
  or undeclared names, dashes glued to types…) and warns about what VAL does not handle.
- **Validation**: validates plans with VAL, reading its verdict from its output because its
  exit code is not reliable, and hierarchical plans with pandaPIparser (the HTN IPC
  verifier) or with an internal verifier.
- **Generators**: 42 random problem generators (written for this repository, from
  pddl-generators, from IPC 2023 and the official ones of the HTN IPCs, almost all ported to
  Python), including two generic ones that also produce a plan for each problem: a random
  walk for any classical domain and a random decomposition for hierarchical domains.
- **Traces**: the states a plan goes through, in JSON, with true, false or unknown values
  and numeric fluents, reproducibly degradable (gaps, missing states and noise) and with
  their provenance.
- **HPDL**: translates the hierarchical collections to HPDL, the language of the SIADEX
  planner, and SIADEX's plans back to the IPC format over the original HDDL, to validate
  them; and HPDL domains and problems to HDDL.

## Installation

Requires Python 3.12. The package has no dependencies: the catalog, the datasets, the
checker, the own and ported generators, the random walk and the internal HTN verifier work
with Python alone. The external tools are built in `tools/`:

| Tool | What for | Script | Needs |
|------|----------|--------|-------|
| VAL | validating PDDL plans and checking their syntax | `scripts/build_val.sh` | git, cmake, g++ |
| pandaPIparser | validating hierarchical (HTN) plans, as at the IPCs | `scripts/build_panda.sh` | git, make, g++, flex, bison, gengetopt |
| external generators | pddl-generators, IPC 2023 and the HTN IPC ones that are not ported | `scripts/build_generators.sh` | git, make, gcc, g++, cmake, python3 and a JDK (for HTN Transport) |
| SIADEX (optional) | solving the HDDL collections translated to HPDL ([HPDL and SIADEX](docs/en/htn.md#hpdl-and-siadex)) | `scripts/build_siadex.sh` | git and Docker |

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'        # with pytest, ruff, mypy and setuptools
scripts/install_deps.sh --build          # installs what is missing from the system and builds everything
.venv/bin/pddldomains tools              # which external tools are available and how to get the rest
.venv/bin/pip install -e '.[generators]' # modules for the labyrinth generator (optional)
```

`pddldomains` is installed in the virtual environment, as `.venv/bin/pddldomains`. The
examples in this README use it on its own: for that, activate the environment in the terminal
first (`source .venv/bin/activate`); otherwise, write it with its path
(`.venv/bin/pddldomains tools`).

`scripts/install_deps.sh` checks which commands are missing and installs them with the
system's package manager (apt-get, dnf, pacman or brew; it needs sudo); `--dry-run` only says
what it would do and `--no-java` does not install the JDK. Each build script can also be run
on its own. On Debian and Ubuntu, the dependencies of everything are:

```bash
sudo apt install git make cmake gcc g++ python3 flex bison gengetopt default-jdk-headless
```

`pddldomains tools` exits with code 1 if some tool is missing, so it can be used to check an
installation from a script (SIADEX, which is optional, does not count). Without pandaPIparser,
hierarchical plans are validated with the internal verifier.

`tools/` (VAL, generators and clones of the source repositories), `salidas/` and `.cache/`
are not under version control.

## Language

The tool speaks English or Spanish: help, checker messages, outputs and collection
descriptions. It uses Spanish with `--lang es`, with `PDDLDOMAINS_LANG=es` or with a Spanish
locale (`LANG=es_ES.UTF-8`); otherwise, English. Identifiers (subcommands, options, types,
checker codes, dataset names) are the same in both languages. Some folder names of the
repository (`dominios/`, `salidas/`) are Spanish.

## Usage

```bash
pddldomains list --type temporal                 # collections with durative actions
pddldomains info trucks-time-constraints         # card, analysis and problems
pddldomains types                                # the types and how many of each
pddldomains levels                               # the PDDL version scale
pddldomains list --max-level 3                   # what a planner up to PDDL 2.1 handles

pddldomains dataset smoke-test                   # '<domain> <problem>' per line
pddldomains dataset --type preferences --per-collection 3 --order smallest --format csv
pddldomains dataset temporal --export salidas/temporal   # copy to a directory
pddldomains dataset --list-definitions           # the definitions in datasets/

pddldomains lint                                 # check the whole catalog
pddldomains lint path/to/my/problems --val       # any directory, also with VAL
pddldomains validate domain.pddl p01.pddl p01.plan
pddldomains validate --reference with-plans      # the catalog's reference plans

pddldomains generate --list
pddldomains generate counters -n 10 -p counters=4..12          # random range
pddldomains generate barman -p cocktails=3,5,7 -n 2            # series: 2 per value
pddldomains generate random-walk -p collection=sokoban-sequential-satisficing -n 5
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 5
pddldomains generate htn-sharpsat -n 5 -p variables=4..8   # an HTN IPC generator

pddldomains list --type hierarchical             # the HTN collections (HDDL)
pddldomains dataset htn-smoke-test               # the smallest HTN problem of each one
pddldomains translate --to hpdl ipc-2020-htn-total-order/transport -o salidas/hpdl   # for SIADEX

pddldomains trace --task rubiks-cube/p05 -o trace.json      # states of the reference plan
pddldomains trace domain.pddl p01.pddl p01.plan --missing 30 --noise 5 --seed 7

pddldomains sources check                        # compare with the original files
pddldomains index                                # regenerate dominios/INDEX.md and INDICE.md
```

From Python (for example, to parametrize the tests of a planner):

```python
import pytest
from pddldomains import load_dataset, select

@pytest.mark.parametrize("task", list(load_dataset("smoke-test")), ids=lambda t: t.id)
def test_solve(task):
    plan = solve(task.domain, task.problem)
    ...

temporal = select(types=["temporal"], exclude_types=["pddlplus"], per_collection=2)
```

To use it from another project, `pip install -e ../PDDLDomains` in its environment is
enough: the paths point to this repository's catalog (or to `$PDDL_DOMINIOS`).

## Layout

| Path | Contents |
|------|----------|
| `dominios/<origin>/<collection>/` | `domain.pddl` (or `domain-pNN.pddl`), `pNN.pddl`, `pNN.plan` when there is a reference plan, and `info.toml` |
| `dominios/INDEX.md`, `dominios/INDICE.md` | generated index, in English and Spanish |
| `datasets/*.toml` | dataset definitions |
| `src/pddldomains/` | the package and the CLI |
| `scripts/` | builds of the external tools (VAL, pandaPIparser, SIADEX and the generators) |
| `docs/en/`, `docs/es/` | documentation, in English and Spanish |
| `tests/` | tests (`pytest`) |

## Documentation

- [Catalog](docs/en/catalog.md): format of the collections and their cards, errata,
  classification by type and by PDDL version, and how to add a collection.
- [Datasets](docs/en/datasets.md): definitions, filters and export.
- [Checking](docs/en/lint.md): the `lint` checks and the errata they came from.
- [VAL](docs/en/val.md): building, validation and known quirks.
- [Generators](docs/en/generators.md): the generators, their parameters and why their
  problems are solvable.
- [Traces](docs/en/traces.md): the trace format, the degradation and the simulator.
- [HTN](docs/en/htn.md): the hierarchical collections, how the tools handle them, plan
  validation (and how to install pandaPIparser), problem generation and the translations
  between HDDL and HPDL (SIADEX).

## Development

```bash
.venv/bin/pytest            # VAL, external generator and source tests are skipped if missing
.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
.venv/bin/mypy              # strict mode
.venv/bin/pip install -e . --no-deps --no-build-isolation   # reinstalls offline (after changing the version…)
```

The tool's texts are written in Spanish in the code and translated with the table in
`src/pddldomains/translations.py`; `tests/test_i18n.py` checks that none is left
untranslated.

## License

The code, the documentation and the own domains are distributed under the
[MIT license](LICENSE) (© 2026 José Segura). Third-party domains and problems in
`dominios/` keep their authors' terms, and the parking generator is a translation from
pddl-generators: see [LICENSES.md](LICENSES.md).
