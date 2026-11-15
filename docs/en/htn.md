# Hierarchical planning (HTN)

**English** · [Español](../es/htn.md)

The catalog includes the hierarchical benchmarks of IPC 2020 and 2023 in HDDL, the
hierarchical extension of PDDL: abstract tasks (`:task`), methods that decompose them
(`:method`) and, in each problem, an initial task network (`:htn`). The repository's tools
read them, classify them, check them, validate their plans, generate new problems with a
plan, and produce traces of their plans.

```bash
pddldomains list --type hierarchical                      # the hierarchical collections
pddldomains dataset htn-smoke-test                        # the smallest problem of each one
pddldomains lint ipc-2020-htn-total-order/transport
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-depots -n 10 -p crates=4..8          # an IPC generator
pddldomains trace --task ipc-2020-htn-total-order/transport/p01 plan.txt --missing 20
```

## Collections

| Origin | Collections | Repository | Commit |
|--------|------------:|------------|--------|
| `ipc-2020-htn-total-order` | 24 | [panda-planner-dev/ipc2020-domains](https://github.com/panda-planner-dev/ipc2020-domains) | `9e31324` |
| `ipc-2020-htn-partial-order` | 9 | (the same) | |
| `ipc-2023-htn-total-order` | 3 (lamps, sharpsat, snake) | [ipc2023-htn/ipc2023-domains](https://github.com/ipc2023-htn/ipc2023-domains) | `46a5665` |
| `ipc-2023-htn-partial-order` | 2 (colouring, ultralight-cockpit) | (the same) | |
| `hddl-2.1` | 2 (satellite, transport) | [pellierd/HDDL2.1](https://github.com/pellierd/HDDL2.1) | `e05bc34` |

- IPC 2023 reused almost every 2020 domain with the same files. Each collection is included
  once, under its first origin, and its card says whether it was used in 2023. From IPC 2023
  only the new domains and the new snake problems were taken.
- Each collection has the first 20 problems of its source, in natural order (all of them if
  there are fewer). The exception is minecraft-player, with the 7 smaller than 2 MB (the
  others take 2.4 to 31 MB). `pddldomains sources fetch` brings the missing ones.
- The SharpSAT source does not include the problems but the CNF formulas and the script
  that generates them (`cnf2hddl.py`): `sources` runs it on each formula (`convert` in the
  card), like the source's `encode-cnfs.sh`, from the collection's directory and with the
  formula's relative path, which the script copies into the problem's name.
- ultralight-cockpit uses `UL_domain-type-fix.hddl`, which the organizers recommend instead
  of the competition domain, and leaves out the five unsolvable problems.
- The two HDDL 2.1 collections are examples of a language proposal with time and numbers,
  with durative actions. The repository's tools read, classify and check them, but do not
  simulate, validate or generate them.

### Files

Hierarchical collections use the `.hddl` extension: `domain.hddl` and `pNN.hddl`, or one
domain per problem (`domain-pNN.hddl`: monroe, pcp, entertainment).

The tools read HDDL case-insensitively, like PDDL. pandaPIparser, however, is case
sensitive, so the files keep the source's case and the generator writes names as they
appear in the base domain and problem.

### Errata

As in the rest of the catalog, errors have been fixed in the files and are documented in the
card: undeclared requirements (`:equality`, `:negative-preconditions`,
`:method-preconditions`, and in SharpSAT also `:hierarchy`), a dash glued to a type, and
problems that claimed to be for another domain (`(:domain domain_htn)` in partial-order
transport).

Shared names (‡) have also been fixed, without changing anything that appears in a plan: only
types, predicates and domain names have been renamed, never objects, actions, tasks or
methods, so any plan of the original problems is equally valid for those of the catalog.

- In ultralight-cockpit, the objects were named like their types except for case (object
  `engine` is of type `Engine`): all types now have the prefix `t_` (`t_Engine`), as
  predicates have `p_` and methods `m_`;
- freecell's type `SUIT` becomes `SUIT-TYPE` (the predicate `SUIT` keeps its name) and
  barman-bdi's predicate `ingredient`, which is not used, `isIngredient`;
- the domains named like a type or an object take the collection's name (`depots`,
  `rover-gtohp`, `satellite-gtohp`) or, if that name is also a type, with `-htn`
  (`rover-htn`, `satellite-htn`, `snake-htn`);
- in partial-order woodworking, the problems that declared the constant `colourfragments`
  again as an object no longer do.

It was checked with pandaPIparser that the same plans are valid with the files before and
after in every fixed collection. The repeated-fact warnings remain (in ultralight-cockpit,
towers and woodworking); they change nothing.

## Classification

| Type | When |
|------|------|
| `hierarchical` | the domain has abstract tasks or methods, or the problem an initial network |
| `total-order` | every network (those of the methods and the initial one) is in sequence, with `:ordered-subtasks` or with orderings that order it completely |
| `partial-order` | some network leaves subtasks unordered |

A hierarchical domain is not `classical`. Its requirements are `:hierarchy` (tasks, methods
or an initial network) and `:method-preconditions` (a method's precondition), and method
formulas follow the usual rules. The PDDL version level comes from what its actions use
(`hddl-2.1/transport` is level 3, because of its durative actions), but hierarchical
collections are listed separately in `pddldomains levels` and in the index.

## Datasets

A classical planner cannot solve a hierarchical problem, so **a selection only includes
hierarchical problems when it asks for them**:

- with a hierarchical type in `types` (`hierarchical`, `total-order` or `partial-order`);
- with `:hierarchy` in `requirements`;
- by choosing collections with `collections`;
- or with `hierarchical = true` (`--hierarchical` on the command line). `hierarchical =
  false` always leaves them out.

This way `smoke-test`, `by-level` and the other definitions do not change. The hierarchical
ones are `htn-smoke-test` (the smallest problem of each collection), `htn-total-order` and
`htn-partial-order` (the five smallest of each collection, without HDDL 2.1).

## Checks

`pddldomains lint` also checks tasks, methods and task networks:

| Code | Level | What |
|------|-------|------|
| `undeclared-task` | error | a subtask, or a method's task, that is neither a declared task nor an action |
| `method-for-action` | error | a method that decomposes an action |
| `repeated-subtask-id` | error | two subtasks with the same identifier in a network |
| `undeclared-subtask-id` | error | an ordering constraint with a subtask that does not exist |
| `ordering-cycle` | error | orderings that form a cycle |
| `invalid-method`, `invalid-network` | error | malformed methods and networks |
| `missing-htn` | warning | a problem without an initial network for a hierarchical domain |
| `multiple-supertypes` | warning | types declared with several supertypes (multiple inheritance, as in um-translog) |

Arities, subtask argument types (`incompatible-type`), variables and requirements are
checked as in PDDL. A hierarchical problem does not need `:goal`, and an action without
`:effect` is normal in HTN.

## Plan validation

Hierarchical plans use the format of IPC 2020 and 2023: the actions with their identifier,
in order, `root` with the tasks of the initial network, and each abstract task with its
method and subtasks:

```
==>
0 drive truck-0 city-loc-2 city-loc-1
1 pick-up truck-0 city-loc-1 package-0 capacity-0 capacity-1
...
root 6 12
6 deliver package-0 city-loc-0 -> m-deliver 7 9 10 11
7 get-to truck-0 city-loc-1 -> m-drive-to 0
...
<==
```

The subtasks of each method (and the tasks of `root`) come in an order that respects the
method's orderings: pandaPIparser matches each one, in order, with a subtask of the method
whose predecessors have already been matched. `htn-walk`'s plans write them in the order in
which they are executed.

`pddldomains validate` validates them with the **pandaPIparser** verifier, the one used at
the IPCs.

### Installing pandaPIparser

`scripts/build_panda.sh` downloads it (commit `88c0995`) and builds it into `tools/bin/`. It
needs git, make, g++ (with C++17), flex, bison and gengetopt. On Debian and Ubuntu:

```bash
sudo apt install flex bison gengetopt     # once
scripts/build_panda.sh
pddldomains tools                         # checks which external tools are available
```

`scripts/install_deps.sh` installs whatever is missing for all the external tools (VAL, the
generators and pandaPIparser) with the system's package manager (apt-get, dnf, pacman or
brew), and with `--build` builds them all (`--dry-run` only says what it would do). It was
tested on Ubuntu 24.04 under WSL2, with flex 2.6.4, bison 3.8.2, gengetopt 2.23 and g++ 13.3;
the executable is statically linked and needs nothing else to run.

If pandaPIparser is not built, it validates with the **internal verifier**
(`pddldomains.htn`), and the output says so (`[internal verifier]`). It checks, with the same
matching as pandaPIparser:

- that the decomposition is a tree whose roots are the tasks of the initial network, with its
  variables, constraints and orderings, and that every action comes out of it once;
- that each method decomposes its task into its subtasks, with their types and constraints,
  and that its precondition holds before its first action;
- that the actions respect the methods' orderings;
- that the plan is executable (with `trace`'s simulator) and reaches the goal, if any.

It does not check the precondition of a method without actions. It is a check independent of
the generator's search, but not the IPC one: for results to be published, pandaPIparser is
better.

## Problem generation

There are two ways of generating HTN problems:

- the **IPC generators**, ported to Python (or, those that cannot be ported because of their
  license, as external ones): `htn-barman-bdi`, `htn-depots`, `htn-sharpsat`, `htn-snake`…
  They give problems like those of the competition, without a plan; the list and how each one
  was checked are in [generators.md](generators.md#from-the-htn-ipcs-generatorshtn);
- `htn-walk`, generic, which gives easier problems, but with a plan, for any hierarchical
  collection.

### `htn-walk`

```bash
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-walk -p collection=rover -p tasks=3..6       # more tasks
pddldomains generate htn-walk -p collection=lamps -p mode=state       # new initial state
pddldomains generate htn-walk -p collection=childsnack -p mode=both -p steps=20
```

It is generic, for any hierarchical collection without durative actions. It starts from a
problem of the collection (`base`, by default the smallest) and:

- `mode=tasks` (default): it builds a new initial network with `tasks` random instances of
  the tasks of the base problem's network (`deliver` in transport). Each one is added only
  if it can be decomposed from the state the previous one leads to. The problem has no goal;
- `mode=state`: it replaces the initial state with the base problem's after `steps` random
  actions, if its network and its goal can be decomposed from there;
- `mode=both`: both things.

The decomposition found is a hierarchical plan, so the problem has a solution. It is saved
as `pNN.plan` and `generate` validates it (with pandaPIparser or the internal verifier).
Total-order networks are written with `:ordered-subtasks` and partial-order ones without
orderings, since the plan found is one of their linearizations.

The search (`pddldomains.htn.Decomposer`) decomposes the tasks at random, with backtracking:

- it picks the method and the free variables at random, with the variables taken from the
  facts that match its precondition and constraints;
- it uses iterative deepening and restarts with more expansions each time;
- it cuts left recursion: it does not decompose a task that is already being decomposed in
  the same state.

It does not interleave the subtasks of different methods, and it stops after `budget`
expansions per task. With the default values it generates problems for 35 of the 38 IPC
collections (pandaPIparser validated the 147 plans of a test across all of them). It does not manage it for pcp (an undecidable problem), total-order
monroe-fully-observable and minecraft-player, which is very slow. In others, such as
woodworking, um-translog or assembly-hierarchical, only some of the random tasks are
decomposed in time: it takes longer, but it works. The tasks are easy: they are meant to
provide many variants of a domain, not to benchmark.

## Traces

`pddldomains trace` accepts hierarchical plans. It runs their actions in order and adds to
the trace each action's identifier and the decomposition (`hierarchy`: `root` and the tasks
with their method and subtasks), without degrading it. See [traces.md](traces.md).

## From Python

```python
import random
from pddldomains.htn import Decomposer, read_plan
from pddldomains.pddl import read_domain, read_problem, read_text

engine = Decomposer(read_domain(read_text(domain)), read_problem(read_text(problem)))
plan = engine.solve_network(engine.problem.htn, engine.initial_state(), random.Random(1))
print(plan.text())                       # the plan in the IPC format
engine.verify(read_plan(text))           # what is wrong with a plan ([] if it is valid)
```
