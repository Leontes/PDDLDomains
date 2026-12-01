# Licenses

**English** · [Español](LICENCIAS.md)

The code of this repository (the `pddldomains` package, the tests and the scripts), the
documentation, the collection cards (`info.toml`), the index, the dataset definitions and
the own domains (`dominios/propios/`) are distributed under the [MIT license](LICENSE).

## Third-party domains and problems

The PDDL files in `dominios/` (except those in `dominios/propios/`) belong to their authors,
and the MIT license does **not** apply to them. They are redistributed for research, as is
usual in the automated planning community, citing their origin: the card (`info.toml`) of
each collection states the repository and commit it comes from, its authors when they are
known and which errata have been fixed.

| Collections | Source | License |
|-------------|--------|---------|
| `ipc-1998` … `ipc-2011` | IPC archive in [potassco/pddl-instances](https://github.com/potassco/pddl-instances) | not declared |
| `ipc-2023-classical/folding`, `labyrinth`, `recharging-robots`, `rubiks-cube` | [ipc2023-classical](https://github.com/ipc2023-classical) | public domain, as declared by their authors |
| `ipc-2023-classical/ricochet-robots`, `slitherlink` | [ipc2023-classical](https://github.com/ipc2023-classical) | not declared |
| `ipc-2023-numeric` | [ipc2023-numeric/ipc2023-dataset](https://github.com/ipc2023-numeric/ipc2023-dataset) | not declared |
| `smtplan` | [KCL-Planning/SMTPlan](https://github.com/KCL-Planning/SMTPlan) | not declared |
| `ipc-2020-htn-total-order/assembly-hierarchical`, `factories-simple`; `ipc-2023-htn-total-order/lamps`; `ipc-2023-htn-partial-order/colouring` | [IPC 2020](https://github.com/panda-planner-dev/ipc2020-domains) and [IPC 2023](https://github.com/ipc2023-htn/ipc2023-domains) (HTN) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): no commercial use, and modifications (the fixed errata) under the same license |
| `ipc-2020-htn-total-order/snake`, `ipc-2023-htn-total-order/snake` | (the same) | MIT |
| the rest of `ipc-2020-htn-*` and `ipc-2023-htn-*` | (the same) | not declared |
| `hddl-2.1` | [pellierd/HDDL2.1](https://github.com/pellierd/HDDL2.1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

The errata fixes in those files follow the terms of the original. If you are the author of
any of them and would rather it were not redistributed here, open an issue and it will be
removed.

## Parking generator

`src/pddldomains/generators/parking.py` is a Python translation of
`parking/parking-generator.pl` from [AI-Planning/pddl-generators](https://github.com/AI-Planning/pddl-generators)
(commit `e6277fb`), the collection of generators gathered by Jendrik Seipp, Álvaro Torralba
and Jörg Hoffmann from Jörg Hoffmann's FF domain collection. That repository does not declare
a license; the translation is included with this attribution and would be removed if its
authors asked for it. The files in `tests/datos/parking/` are outputs of the original, which
the tests use to check that the translation produces the same problems.

If you use the generators in a publication, cite the original collection:

```bibtex
@Misc{seipp-et-al-zenodo2022,
  author =       "Jendrik Seipp and {\'A}lvaro Torralba and J{\"o}rg Hoffmann",
  title =        "{PDDL} Generators",
  publisher =    "Zenodo",
  year =         "2022",
  howpublished = "\url{https://doi.org/10.5281/zenodo.6382173}"
}
```

## HTN IPC generators

The modules in `src/pddldomains/generators/htn/` are Python translations of the generators of
the 2020 ([panda-planner-dev/ipc2020-domains](https://github.com/panda-planner-dev/ipc2020-domains),
commit `9e31324`) and 2023 ([ipc2023-htn/ipc2023-domains](https://github.com/ipc2023-htn/ipc2023-domains),
commit `46a5665`) HTN IPCs, each one with its authors' attribution in its header:

| Module | Original | License |
|--------|----------|---------|
| `snake.py` | `pbgenerator.rb` and `generate_combinatorial_problem.py`, by Mauricio Cecilio Magnaguagno | MIT |
| `barman.py`, `childsnack.py`, `depots.py`, `minecraft.py`, `rover.py`, `sharpsat.py`, `ultralight.py`, `woodworking.py` | the generators of Barman-BDI, Childsnack, Depots, Minecraft-Player, Rover-GTOHP, SharpSAT, Ultralight-Cockpit and Woodworking | not declared |

As with the parking one, the translations of generators without a declared license are
included with this attribution and would be removed if their authors asked for it. The files
in `tests/datos/htn/` are outputs of the originals, which the tests use to check the
translations.

The other generators of those IPCs have not been translated, because their license does not
allow it without changing the repository's: partial-order Transport (GPLv3),
Factories-simple, Lamps and Colouring (CC BY-NC-SA 4.0) and the Blocksworld translators
(from the University of Freiburg, for non-commercial use only). `scripts/build_generators.sh`
downloads and builds them in `tools/` and `pddldomains generate` runs them from there.

## Tools downloaded separately

`scripts/build_val.sh`, `scripts/build_panda.sh` and `scripts/build_generators.sh` download
and build in `tools/`, which is not part of the repository, [VAL](https://github.com/KCL-Planning/VAL)
(BSD-3-Clause), [pandaPIparser](https://github.com/panda-planner-dev/pandaPIparser)
(BSD-3-Clause), pddl-generators, the generators of the IPC 2023 domains and the HTN IPC ones
that are not translated, each under its own terms.

`scripts/build_siadex.sh` clones and builds in `tools/HPDL-Planner` the
[SIADEX](https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner) planner (HPDL-Planner),
which has no license: nothing of it is copied into this repository or distributed with it. The
translators between HDDL and HPDL, the HPDL reader and the converter of its plans are written
from its observed behaviour (the files it reads and the output it writes) and from the HPDL
syntax (its manual and its grammar), without copying any of its code.
