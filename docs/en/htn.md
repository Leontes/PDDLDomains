# Hierarchical planning (HTN)

**English** · [Español](../es/htn.md)

The catalog includes the hierarchical benchmarks of IPC 2020 and 2023 in HDDL, the
hierarchical extension of PDDL: abstract tasks (`:task`), methods that decompose them
(`:method`) and, in each problem, an initial task network (`:htn`). The repository's tools
read them, classify them, check them, validate their plans, generate new problems with a
plan, produce traces of their plans and translate them to HPDL, the language of the SIADEX
planner (and from HPDL to HDDL).

```bash
pddldomains list --type hierarchical                      # the hierarchical collections
pddldomains dataset htn-smoke-test                        # the smallest problem of each one
pddldomains lint ipc-2020-htn-total-order/transport
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-depots -n 10 -p crates=4..8          # an IPC generator
pddldomains trace --task ipc-2020-htn-total-order/transport/p01 plan.txt --missing 20
pddldomains translate --to hpdl ipc-2020-htn-total-order/transport -o salidas/hpdl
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
  with durative actions. The repository's tools read, classify, check and translate them to
  HPDL, but do not simulate, validate (except SIADEX's plans, see [Time](#time-hddl-21)) or
  generate them.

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
the IPCs, and, if it accepts them, also with the internal verifier (below): pandaPIparser
accepts a task decomposed with fewer subtasks than its method has, as in a plan missing an
action. A plan with repeated identifiers, or with identifiers cited but not defined, is
rejected before calling it, because pandaPIparser crashes with a segmentation fault on it.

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

## HPDL and SIADEX

[SIADEX](https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner) is an HTN planner that
reads HPDL (HTN-PDDL). `pddldomains translate --to hpdl` translates the hierarchical
collections to HPDL, and `pddldomains translate plan --from siadex` converts SIADEX's plans to
the IPC format over the original HDDL, to validate them with pandaPIparser. The translation is
sound: every plan SIADEX finds for a translated problem is a valid plan of the original HDDL.
What can be lost is completeness, and where is documented.

```bash
pddldomains translate --to hpdl ipc-2020-htn-total-order/transport -o salidas/hpdl
pddldomains translate --to hpdl DOMAIN.hddl PROBLEM.hddl... -o DIR         # loose files
pddldomains dataset htn-smoke-test --export salidas/smoke --to hpdl        # a dataset
D=salidas/hpdl/ipc-2020-htn-total-order/transport
tools/bin/siadex -d $D/domain.hpdl -p $D/p01.hpdl > output.txt 2>&1
pddldomains translate plan --from siadex output.txt --map $D/traduccion.json -o plan.txt
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains siadex --task ipc-2020-htn-total-order/transport/p01           # all at once
```

Each collection is written to `DIR/<collection>/`: `domain.hpdl` (one per collection, or
`domain-pNN.hpdl` if the HDDL has one per problem), a `pNN.hpdl` per problem and the map,
`traduccion.json`. Names and their spelling are those of the HDDL, and the same input always
gives the same bytes. The two temporal HDDL 2.1 collections are translated too (see
[Time](#time-hddl-21)).

### The rules

| Rule | What it does |
|------|--------------|
| T1. Requirements | `:hierarchy` becomes `:htn-expansion` and the numeric ones `:fluents`; `:method-preconditions` and `:method-constraints` are dropped, and those required by what the translator writes are added (`:conditional-effects`, `:equality`, `:universal-preconditions`…). At the end it is checked, with the HPDL rules (`pddldomains.hpdl.requirements`), that the domain declares everything it and its problems use: for example, `(not (and …))` requires `:disjunctive-preconditions`. |
| T2. Names | Those that SIADEX does not accept or does not tell apart are renamed with `_2`, `_3`…: `bind` and `between`, those that only differ in case (types, constants, objects, predicates, functions, tasks and actions are a single namespace) and those that do not start with a letter (which also get the prefix `n`). A non-ASCII name is an error. The names the translator creates start with `hddl_` and clash with none. |
| T3. Types | The hierarchy is copied (multiple inheritance, with `either`). To enumerate the objects of a type `T`, `(hddl_type_T ?x - object)` is declared, and each problem has a fact for every object or constant of `T` or of its subtypes. Only for the types that are needed. |
| T4. Actions | Copied. `(not (exists …))`, which SIADEX evaluates wrongly, becomes `(forall … (not …))` in every condition. Adds and deletes are made conditional to work around a SIADEX bug when backtracking (below). |
| T5. Method heads | Methods go inside their task, with its parameters. The head (`:task`) becomes checks: a repeated variable gives `(= ?a ?b)`; a constant, `(= ?a c)`; a type narrower than the task's, `(hddl_type_T ?a - T)`. The other variables are renamed if they clash with the parameters. |
| T6. Precondition | SIADEX binds from left to right and only with positive literals, so the precondition is reordered: first the positive literals (with the type annotated, `?y - T`, if it is narrower than the predicate's); then `(hddl_type_T ?v - T)` for each variable they do not bind (for example, those only in the subtasks); the rest of the precondition, and the checks of T5 and T7. |
| T7. Constraints | `(= u v)` with a free variable eliminates it (SIADEX's `=` does not bind); `(not (= u v))` becomes a check; any other one is an error. |
| T8. Networks | The partial order is decomposed into series and parallel: sequences, `( … )`, and unordered blocks, `[ … ]` (or `< … >` with `--parallel angles`). A network that is not series-parallel is an error; with `--non-sp linearize` a linear extension is taken, with a warning. An unordered block at the end of a sequence is followed by an empty inline, because of another SIADEX bug (below). |
| T9. Initial network | Goes in `:tasks-goal`. If it has variables (`:htn :parameters`), it becomes the network of the only method of an auxiliary task, `hddl_root_<problem>`, which receives the objects the network uses and binds the variables in its precondition; the problem calls that task. SIADEX does not propagate the binding of a variable of the goal network (below). |
| T10. Goal | A non-empty `:goal` is checked with an inline at the end of the goal network, which does not appear in the plan. |
| T11. Objects and initial state | Copied, with the type facts of T3. Those of the objects of the initial network go last: SIADEX tries bindings in the order of `:init`, and this way it does not start with the destination of a left-recursive task, which can lead it into endless recursion. |
| T12. Errors | HDDL 2.1 durative methods and temporal orderings, constraints other than `=` and `not =`, networks that are not series-parallel (without `--non-sp linearize`), `either` types in method variables and non-ASCII names give an error saying what and where. |

### What `[ ]` loses

SIADEX runs the tasks of a `[ ]` block in the written order, without backtracking over it and
without interleaving their subtasks: if the only solution needs another order, or
interleaving the subtasks of two unordered tasks, it does not find it. `< >` tries every order
and interleaves, so it loses no solutions, but the search grows a lot: in `htn-smoke-test` it
solves no more problems and gives 26 plans instead of 29, because partial-order rover,
transport and woodworking run out of memory. That is why `[ ]` is the default. With `--non-sp linearize`, the other orders of the network are lost too (today every
network in the catalog is series-parallel).

### The map

`traduccion.json` keeps what is needed to go back to the original HDDL:

- `source`: the collection and the catalog version (`git describe`);
- `options`: the translation options;
- `renamed`: per kind of name, only those that change (original → HPDL);
- `auxiliary`: what the translator creates: the predicates (`predicates`), the type predicate
  of each type (`types`) and the root tasks (`tasks`);
- `problems`: per problem, whether it checks the `:goal` (`goal_check`), its root task and the
  objects it receives (`root_task` and `root_arguments`) and, if it has its own domain, which
  one (`domain`);
- `time_scale`: how much time is multiplied by, in a temporal domain (see
  [Time](#time-hddl-21));
- `warnings`: the translation warnings (completeness losses).

The converter removes the inlines and the root task from the plan (its subtasks become those
of `root`) and gives each name back its original.

A plan from another HPDL planner, in the IPC format and with the names of the translated
HPDL, goes back to the original HDDL with `translate plan --from hpdl PLAN --map
traduccion.json`: each name becomes the original again, with the HDDL spelling (HPDL does not
tell case apart, and pandaPIparser does; the spelling is taken from the problem of `--task`
or, if there is none, from the map's collection), and the root task is spliced. The
identifiers can be any, because the plan is renumbered, and the plan has no inlines.

```bash
pddldomains translate plan --from hpdl plan.txt --map DIR/traduccion.json -o hddl-plan.txt
pddldomains validate --task ipc-2020-htn-total-order/woodworking/p02 hddl-plan.txt
```

### Running SIADEX

`scripts/build_siadex.sh` clones HPDL-Planner into `tools/HPDL-Planner` (commit `1d61e4b`),
fixes the linking in its `CMakeLists.txt` and builds it in a Docker container with Ubuntu
20.04, because it needs Python 2.7. It needs git and Docker. It leaves in `tools/bin/siadex` a
wrapper that runs it in that container:

```bash
tools/bin/siadex [--time S] [--memory MB] [--depth_limit N | --no-depth-limit] \
                 -d DOMAIN.hpdl -p PROBLEM.hpdl
```

Always with `-t` (the decomposition tree, which the converter needs) and, by default, with
60 s, 2048 MB of virtual memory and depth 2000. The depth limit is needed because SIADEX
searches depth-first without detecting cycles: with a recursive method it can go down without
end until it runs out of memory. It does not accept `-x`, which crashes with a segmentation
fault. The tree goes to stderr and the plan to stdout, and the converter needs both
(`> output.txt 2>&1`).

`pddldomains siadex` does it all: it translates (cached in `.cache/hpdl/`), solves, converts
the plan and validates it, and writes a line per problem with the outcome (`plan`, `no-plan`,
`memory`, `time`, `parse-error` or `error`), the actions and the validation. It accepts
collections, datasets and `--task`, and `-o DIR` keeps the outputs and the plans.
`pddldomains tools` tells whether SIADEX is installed.

With 60 s, 2 GB and depth 2000, of the 38 classical HDDL problems of `htn-smoke-test`, SIADEX
finds 29 plans, all valid with pandaPIparser and with the internal verifier; 3 run out
of time (monroe), 4 out of memory (freecell, hiking, logistics and satellite-gtohp) and 2 have
no plan (pcp and colouring). These two need interleaving the subtasks of unordered tasks (in
pcp, each action of one grammar passes the turn to the other; in colouring, rows and lines are
synchronised through a "tape"), which `[ ]` cannot do. With `< >` it does not solve them
either: even with 4 GB and 10 minutes, it runs out of memory searching (colouring, in less than
a minute; pcp, after ten, or without a depth limit, out of time).

### SIADEX bugs the translation works around

- **The binding of a variable of the goal network is not propagated.** Neither the binding of
  an inline, nor that of a method precondition over its task's parameters, nor that of an
  action reaches the other occurrences of the variable; if nothing else binds it, SIADEX
  aborts with "Trying to assert a literal in the current state with unbound vars". The
  variables a method binds in its precondition do reach its subtasks: hence the root task of
  T9.
- **An unordered block at the end of a network.** If a method's network ends in a `[ ]` or
  `< >` block, SIADEX does not finish the whole block before what follows the task in the
  network above: it finds no plan ("Empty stack") or fails with "Trying to expand an expanded
  task". An empty inline at the end of the sequence avoids it (T8).
- **Undoing the addition of a fact that was already true deletes it.** When backtracking over
  an action that added a fact that was already true, SIADEX removes it from the state, which
  is left wrong: it stops finding solutions (woodworking did) and could give plans that are
  not valid. Each add is conditioned on the fact not being true, `(when (not (p u)) (p u))`,
  and each delete of the same predicate on the action not adding the same fact,
  `(when (not (= t u)) (not (p t)))`, to keep the PDDL semantics (the add wins). Undoing the
  delete of a false fact causes no problem.
- **`(not (exists …))` always fails** (T4), and a comparison or a negation with a free
  variable does not bind it (T6).

### From HPDL to HDDL

`pddldomains translate --to hddl` reads HPDL (a domain with its problems) and translates it to
HDDL. The semantics is that of the HPDL manual, or that of PDDL where SIADEX has a bug: the
HDDL admits every plan SIADEX would find and, where SIADEX prunes the search, others too, with
a warning.

```bash
pddldomains translate --to hddl DOMAIN.hpdl PROBLEM.hpdl... -o DIR
pddldomains translate plan --from hddl plan.txt --map DIR/traduccion.json   # back to HPDL
```

The reader understands all of HPDL: tree networks with sequences, `[ ]`, `< >`, `! t`,
inlines and temporal constraints; cuts, `:random`, `:sortby`, `bind` and `:print`; Python
code between braces and `:PyInit`; `:customization`, `:meta` and `:tag`; durative actions and
timed literals (`(between 10 and 20 and every 5 (p))`). The translation follows these rules:

| Rule | What it does |
|------|--------------|
| H1. Methods | `(:method m …)` of task `t` becomes `(:method t__m …)`. Its parameters are those of `t` plus the free variables, with the type of their annotation (`?x - T`) or, if there is none, the narrowest of the signatures of the predicates, functions and subtasks where it appears (`object` if it cannot be inferred). |
| H2. Networks | A sequence becomes `:ordered-subtasks`; with unordered blocks, `:subtasks` with `:ordering`. With `[ ]` the HDDL admits orders SIADEX does not try, and `! t` loses its immediacy: there is a warning. Temporal constraints are an error (phase 3). |
| H3. Inlines | `(:inline φ ε)` becomes an action `hddl_inline_<k>`, with precondition φ, effect ε and its free variables as parameters (in the goal network, also the problem objects it uses). `(:!inline φ ε)`, which according to the manual never fails, becomes an action without precondition and with effect `(when φ ε)`. An empty inline is removed. |
| H4. Search control | Cuts (`(! φ)` and `(! (:method …) …)`), `:random`, `:sortby` and `:print` are removed, with a warning. |
| H5. `bind` | An object fluent `f` becomes a predicate `(f args ?v)`: `(bind ?v (f args))` and `(= ?v (f args))` become `(f args ?v)`, and `(assign (f args) x)` deletes the previous value and adds `(f args x)`. With a numeric fluent, an error (it could only be done in HDDL 2.1). |
| H6. Python | Functions and derived predicates with Python code, and `:PyInit`, are an error. |
| H7. `:maintain` | `(:maintain (P a))` makes `(P a)` true and protects it with `(hddl_protected_P a)`; an action that deletes `P` requires it not to be protected, and `(not (:maintain (P a)))` removes the protection (SIADEX does not protect, which is another of its bugs). |
| H8. Time | Durative actions become HDDL 2.1 ones and the windows `(between a and b lit)`, timed literals (see [Time](#time-hddl-21)). Periodic windows, temporal constraints of networks and `:customization` (except the horizon, which is removed with a warning) are an error. |
| H9. Problem | `:tasks-goal` becomes `:htn`, with the network variables in `:parameters` (with the inferred type); a `:goal`, `:goal`. |
| H10. Requirements | The reverse of T1 (`:htn-expansion` becomes `:hierarchy`), plus those required by what is written. |

Also:

- **Names.** HPDL does not tell case apart in ASCII: each name is written as it was declared,
  and variables in lower case. A name that HDDL does not accept (with non-ASCII letters, for
  example) is an error.
- **Derived predicates.** HDDL has no derived predicates (and pandaPIparser does not read
  them): a derived predicate is replaced by its definition where it is used, with its other
  variables in an `exists`. A recursive one is an error.
- **Free variables in an action.** HPDL lets an action's precondition bind variables that are
  not parameters. If they do not appear in the effect, they go into an `exists`; if they do,
  it is an error.
- **The T4 workaround.** The conditional adds and deletes that the translation to HPDL writes
  become simple effects again, which mean the same in PDDL (and pandaPIparser does not accept
  `=` in the condition of a `when`).

The map (`traduccion.json`, with `"from": "hpdl"`) keeps, for each HDDL method, its task and
its original name, the inline actions, the predicates that are created, the fluents that
become predicates and the warnings. `translate plan --from hddl` uses it to bring a plan of
the translated HDDL back to the HPDL names: it removes the inline actions and gives each
method its name back.

Round trip (HDDL → HPDL → HDDL), the 38 classical HDDL collections give the same model: the
same tasks and, in each method, the same subtasks with the same order; only the method names
and the auxiliary parts change. pandaPIparser reads every translation.

### Time (HDDL 2.1)

The two HDDL 2.1 collections of the catalog (transport and satellite) have durative actions,
numbers and, in satellite, timed literals. The translations cover them in both directions,
with what SIADEX can read:

- **Durative actions.** They are copied, with `at start`, `at end` and `over all` conditions
  and `at start` and `at end` effects. SIADEX checks `at end` conditions when the action
  starts, so they are strengthened with `over all` (and the plans in which they become true
  later are lost, with a warning). SIADEX's grammar does not accept conditional effects in
  durative actions, so they do not get the T4 workaround. `at <number>` cannot be written:
  SIADEX does not read it.
- **Timed literals.** SIADEX does not read `(at t lit)` in the initial state either, so they
  become windows `(between a and b lit)` in which the atom is true. With a window [a, b],
  SIADEX lets an action with `at start` start at a…b−1 and one with `over all` end at b at the
  latest, which is like the PDDL interval [a, b).
- **Integer times.** SIADEX rounds times and durations to integers (2.5 becomes 2). If there
  are decimals (in the durations, in the timed literals or in the values of the functions that
  give the durations), time is multiplied by 10^k. The values of the functions that only
  appear in durations are multiplied in the initial state; the rest, in the domain, with
  `(* 10^k …)`. This is because SIADEX aborts, instead of discarding that branch, if there is
  a function without a value inside an operation. The map keeps the factor (`time_scale`) and
  the converter undoes the scaling.
- **What cannot be written in HPDL**: durative methods, temporal orderings between subtasks
  (`(< (end t1) (start t2))`) and HDDL 2.1 temporal constraints are an error.
- **From HPDL to HDDL 2.1**, durative actions stay the same (a condition without a time is
  `at start`, and `(between at start and at end φ)` is `over all`), and the windows
  `(between a and b lit)` become timed literals. Periodic windows (`and every`), temporal
  constraints of networks and `:customization` (except the horizon) are an error.

SIADEX writes the start and the end of each action of the plan. `translate plan --from siadex
… --schedule FILE` writes, besides the hierarchical plan, the temporal plan of the actions in
the PDDL 2.1 format (`t: (action args) [duration]`). SIADEX puts events that depend on each
other at the same instant (the end of an action and the start of the one that uses its
effect), and PDDL 2.1 requires separating them: the converter puts each start at least 0.01
after the previous event, without changing the durations. pandaPIparser does not read
HDDL 2.1, so `pddldomains siadex` validates the temporal plan with VAL over the domain without
the hierarchy (`[VAL, without the hierarchy]`): it checks that the actions can be executed at
those times, not the decomposition.

In `htn-smoke-test`, SIADEX solves transport (8 actions, valid with VAL). satellite p01 has no
plan, not in HDDL either: the satellite starts pointing at `star0`, from which there is no
`turn-time`, and the methods cannot turn from a calibration direction to a site. In a variant
that does have a solution (with an instrument already calibrated and the satellite pointing
at a site), SIADEX finds a plan of 8 actions, valid with VAL, with decimal durations and
within the observation windows.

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

The translation to HPDL and the converter of SIADEX's plans:

```python
from pddldomains.hpdl import HPDLOptions, translate_domain, translate_problem
from pddldomains.siadex import siadex_plan

hpdl, mapping = translate_domain(
    domain_text, HPDLOptions(parallel="angles"), problems=[problem_text]
)
problem = translate_problem(problem_text, domain_text, mapping)
plan = siadex_plan(siadex_output, mapping)  # an HTNPlan; plan.text(), in the IPC format
```

And from HPDL to HDDL:

```python
from pddldomains.hpdl import translate_hpdl_domain, translate_hpdl_problem

hddl, mapping = translate_hpdl_domain(hpdl_text, problems={"p01": problem_text})
problem = translate_hpdl_problem(problem_text, hpdl_text, mapping, name="p01")
```
