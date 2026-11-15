# Catalog index

<!-- Generated with `pddldomains index`: do not edit by hand. -->

[Versión en español](INDICE.md)

81 collections, 1475 problems and 100 reference plans.
The types are deduced from what each domain uses with its problems (not from what they declare); see `pddldomains types` and `docs/en/catalog.md`. The corrected errata are in the card (`info.toml`) of each collection.

## By type

| Type | Collections | Problems | What it is |
|------|------------:|----------:|--------|
| `classical` | 23 | 460 | classical: no numbers (except costs), time, PDDL 3 or PDDL+ |
| `strips` | 15 | 300 | classical, STRIPS only (and types) |
| `adl` | 8 | 160 | classical with negation, disjunction, equality, quantifiers or conditional effects |
| `costs` | 16 | 320 | action costs (:action-costs) and no other numbers |
| `numeric` | 18 | 239 | numeric fluents (PDDL 2.1) |
| `temporal` | 16 | 209 | durative actions (PDDL 2.1) |
| `continuous` | 5 | 35 | continuous effects in durative actions |
| `derived` | 1 | 20 | derived predicates (PDDL 2.2) |
| `til` | 2 | 21 | timed initial literals (PDDL 2.2) |
| `preferences` | 6 | 118 | preferences (PDDL 3) |
| `constraints` | 7 | 137 | trajectory constraints (PDDL 3) |
| `pddlplus` | 2 | 18 | processes and events (PDDL+) |
| `hierarchical` | 40 | 738 | hierarchical (HTN, in HDDL): abstract tasks decomposed with methods |
| `total-order` | 27 | 522 | hierarchical, total order: the subtasks of every network are in sequence |
| `partial-order` | 13 | 216 | hierarchical, partial order: some network leaves subtasks unordered |

## By PDDL version

Each collection is at the highest level of what it uses (see `pddldomains levels`). A planner supporting up to level N must handle levels 1 to N: `pddldomains dataset --max-level N`. Hierarchical collections are listed separately.

| Level | Version | Adds | Collections | Problems | Cumulative |
|------:|---------|-------|------------:|----------:|-----------:|
| 1 | STRIPS | STRIPS without types | 2 | 40 | 40 |
| 2 | PDDL 1.2 | ADL: types, negation, disjunction, equality, quantifiers and conditional effects | 4 | 80 | 120 |
| 3 | PDDL 2.1 | numeric fluents (and action costs) and durative actions | 24 | 421 | 541 |
| 4 | PDDL 2.2 | derived predicates and timed initial literals | 2 | 40 | 581 |
| 5 | PDDL 3 | preferences, trajectory constraints and object fluents | 7 | 138 | 719 |
| 6 | PDDL+ | processes and events | 2 | 18 | 737 |

**1 · STRIPS**: [ipc-1998/gripper-round-1-strips](ipc-1998/gripper-round-1-strips/info.toml), [ipc-2000/blocks-strips-untyped](ipc-2000/blocks-strips-untyped/info.toml)

**2 · PDDL 1.2**: [ipc-2011/tidybot-sequential-satisficing](ipc-2011/tidybot-sequential-satisficing/info.toml), [ipc-2011/visit-all-sequential-satisficing](ipc-2011/visit-all-sequential-satisficing/info.toml), [ipc-2023-classical/rubiks-cube](ipc-2023-classical/rubiks-cube/info.toml), [ipc-2023-classical/slitherlink](ipc-2023-classical/slitherlink/info.toml)

**3 · PDDL 2.1**: [ipc-2002/driverlog-time-simple-automatic](ipc-2002/driverlog-time-simple-automatic/info.toml), [ipc-2002/zenotravel-time-simple-automatic](ipc-2002/zenotravel-time-simple-automatic/info.toml), [ipc-2011/barman-sequential-satisficing](ipc-2011/barman-sequential-satisficing/info.toml), [ipc-2011/elevator-sequential-satisficing](ipc-2011/elevator-sequential-satisficing/info.toml), [ipc-2011/floor-tile-sequential-satisficing](ipc-2011/floor-tile-sequential-satisficing/info.toml), [ipc-2011/no-mystery-sequential-satisficing](ipc-2011/no-mystery-sequential-satisficing/info.toml), [ipc-2011/openstacks-sequential-satisficing](ipc-2011/openstacks-sequential-satisficing/info.toml), [ipc-2011/parc-printer-sequential-satisficing](ipc-2011/parc-printer-sequential-satisficing/info.toml), [ipc-2011/parking-sequential-satisficing](ipc-2011/parking-sequential-satisficing/info.toml), [ipc-2011/peg-solitaire-sequential-satisficing](ipc-2011/peg-solitaire-sequential-satisficing/info.toml), [ipc-2011/scanalyzer-3d-sequential-satisficing](ipc-2011/scanalyzer-3d-sequential-satisficing/info.toml), [ipc-2011/sokoban-sequential-satisficing](ipc-2011/sokoban-sequential-satisficing/info.toml), [ipc-2011/transport-sequential-satisficing](ipc-2011/transport-sequential-satisficing/info.toml), [ipc-2011/woodworking-sequential-satisficing](ipc-2011/woodworking-sequential-satisficing/info.toml), [ipc-2023-classical/folding](ipc-2023-classical/folding/info.toml), [ipc-2023-classical/labyrinth](ipc-2023-classical/labyrinth/info.toml), [ipc-2023-classical/recharging-robots](ipc-2023-classical/recharging-robots/info.toml), [ipc-2023-classical/ricochet-robots](ipc-2023-classical/ricochet-robots/info.toml), [ipc-2023-numeric/counters](ipc-2023-numeric/counters/info.toml), [ipc-2023-numeric/zenotravel](ipc-2023-numeric/zenotravel/info.toml), [propios/greenhouse](propios/greenhouse/info.toml), [smtplan/generator-linear](smtplan/generator-linear/info.toml), [smtplan/generator-nonlinear](smtplan/generator-nonlinear/info.toml), [smtplan/generator-toricelli](smtplan/generator-toricelli/info.toml)

**4 · PDDL 2.2**: [ipc-2004/psr-middle-derived-predicates-adl](ipc-2004/psr-middle-derived-predicates-adl/info.toml), [ipc-2004/satellite-time-time-windows-strips](ipc-2004/satellite-time-time-windows-strips/info.toml)

**5 · PDDL 3**: [ipc-2006/pathways-preferences-complex](ipc-2006/pathways-preferences-complex/info.toml), [ipc-2006/pipesworld-preferences-complex](ipc-2006/pipesworld-preferences-complex/info.toml), [ipc-2006/storage-preferences-complex](ipc-2006/storage-preferences-complex/info.toml), [ipc-2006/storage-preferences-qualitative](ipc-2006/storage-preferences-qualitative/info.toml), [ipc-2006/tpp-preferences-complex](ipc-2006/tpp-preferences-complex/info.toml), [ipc-2006/trucks-preferences-complex](ipc-2006/trucks-preferences-complex/info.toml), [ipc-2006/trucks-time-constraints](ipc-2006/trucks-time-constraints/info.toml)

**6 · PDDL+**: [smtplan/car-nodrag](smtplan/car-nodrag/info.toml), [smtplan/generator-events](smtplan/generator-events/info.toml)

## Hierarchical (HTN)

In HDDL (`domain.hddl`, `pNN.hddl`): selections only include them when asked (`pddldomains dataset --type hierarchical`). By the order of their task networks:

**`total-order`**: [ipc-2020-htn-total-order/assembly-hierarchical](ipc-2020-htn-total-order/assembly-hierarchical/info.toml), [ipc-2020-htn-total-order/barman-bdi](ipc-2020-htn-total-order/barman-bdi/info.toml), [ipc-2020-htn-total-order/blocksworld-gtohp](ipc-2020-htn-total-order/blocksworld-gtohp/info.toml), [ipc-2020-htn-total-order/blocksworld-hpddl](ipc-2020-htn-total-order/blocksworld-hpddl/info.toml), [ipc-2020-htn-total-order/childsnack](ipc-2020-htn-total-order/childsnack/info.toml), [ipc-2020-htn-total-order/depots](ipc-2020-htn-total-order/depots/info.toml), [ipc-2020-htn-total-order/elevator-learned-ecai-16](ipc-2020-htn-total-order/elevator-learned-ecai-16/info.toml), [ipc-2020-htn-total-order/entertainment](ipc-2020-htn-total-order/entertainment/info.toml), [ipc-2020-htn-total-order/factories-simple](ipc-2020-htn-total-order/factories-simple/info.toml), [ipc-2020-htn-total-order/freecell-learned-ecai-16](ipc-2020-htn-total-order/freecell-learned-ecai-16/info.toml), [ipc-2020-htn-total-order/hiking](ipc-2020-htn-total-order/hiking/info.toml), [ipc-2020-htn-total-order/logistics-learned-ecai-16](ipc-2020-htn-total-order/logistics-learned-ecai-16/info.toml), [ipc-2020-htn-total-order/minecraft-player](ipc-2020-htn-total-order/minecraft-player/info.toml), [ipc-2020-htn-total-order/minecraft-regular](ipc-2020-htn-total-order/minecraft-regular/info.toml), [ipc-2020-htn-total-order/monroe-fully-observable](ipc-2020-htn-total-order/monroe-fully-observable/info.toml), [ipc-2020-htn-total-order/monroe-partially-observable](ipc-2020-htn-total-order/monroe-partially-observable/info.toml), [ipc-2020-htn-total-order/multiarm-blocksworld](ipc-2020-htn-total-order/multiarm-blocksworld/info.toml), [ipc-2020-htn-total-order/robot](ipc-2020-htn-total-order/robot/info.toml), [ipc-2020-htn-total-order/rover-gtohp](ipc-2020-htn-total-order/rover-gtohp/info.toml), [ipc-2020-htn-total-order/satellite-gtohp](ipc-2020-htn-total-order/satellite-gtohp/info.toml), [ipc-2020-htn-total-order/snake](ipc-2020-htn-total-order/snake/info.toml), [ipc-2020-htn-total-order/towers](ipc-2020-htn-total-order/towers/info.toml), [ipc-2020-htn-total-order/transport](ipc-2020-htn-total-order/transport/info.toml), [ipc-2020-htn-total-order/woodworking](ipc-2020-htn-total-order/woodworking/info.toml), [ipc-2023-htn-total-order/lamps](ipc-2023-htn-total-order/lamps/info.toml), [ipc-2023-htn-total-order/sharpsat](ipc-2023-htn-total-order/sharpsat/info.toml), [ipc-2023-htn-total-order/snake](ipc-2023-htn-total-order/snake/info.toml)

**`partial-order`**: [hddl-2.1/satellite](hddl-2.1/satellite/info.toml), [hddl-2.1/transport](hddl-2.1/transport/info.toml), [ipc-2020-htn-partial-order/barman-bdi](ipc-2020-htn-partial-order/barman-bdi/info.toml), [ipc-2020-htn-partial-order/monroe-fully-observable](ipc-2020-htn-partial-order/monroe-fully-observable/info.toml), [ipc-2020-htn-partial-order/monroe-partially-observable](ipc-2020-htn-partial-order/monroe-partially-observable/info.toml), [ipc-2020-htn-partial-order/pcp](ipc-2020-htn-partial-order/pcp/info.toml), [ipc-2020-htn-partial-order/rover](ipc-2020-htn-partial-order/rover/info.toml), [ipc-2020-htn-partial-order/satellite](ipc-2020-htn-partial-order/satellite/info.toml), [ipc-2020-htn-partial-order/transport](ipc-2020-htn-partial-order/transport/info.toml), [ipc-2020-htn-partial-order/um-translog](ipc-2020-htn-partial-order/um-translog/info.toml), [ipc-2020-htn-partial-order/woodworking](ipc-2020-htn-partial-order/woodworking/info.toml), [ipc-2023-htn-partial-order/colouring](ipc-2023-htn-partial-order/colouring/info.toml), [ipc-2023-htn-partial-order/ultralight-cockpit](ipc-2023-htn-partial-order/ultralight-cockpit/info.toml)

## hddl-2.1

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [satellite](hddl-2.1/satellite/info.toml) | `numeric` `temporal` `til` `hierarchical` `partial-order` | 4 (PDDL 2.2) | 1 |  | Satellites that point and calibrate their instruments to take images, with durative actions. |
| [transport](hddl-2.1/transport/info.toml) | `numeric` `temporal` `hierarchical` `partial-order` | 3 (PDDL 2.1) | 1 |  | Vehicles with a capacity and fuel that carry packages over a road network, with durative actions. |

## ipc-1998

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [gripper-round-1-strips](ipc-1998/gripper-round-1-strips/info.toml) | `classical` `strips` | 1 (STRIPS) | 20 |  | A robot with two grippers carries balls from one room to another. |

## ipc-2000

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [blocks-strips-untyped](ipc-2000/blocks-strips-untyped/info.toml) | `classical` `strips` | 1 (STRIPS) | 20 |  | The blocks world: stacking blocks with one hand. Untyped STRIPS version. |

## ipc-2002

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [driverlog-time-simple-automatic](ipc-2002/driverlog-time-simple-automatic/info.toml) | `numeric` `temporal` | 3 (PDDL 2.1) | 17 | 1 | Logistics in which trucks need a driver to move; durative actions with fixed durations. |
| [zenotravel-time-simple-automatic](ipc-2002/zenotravel-time-simple-automatic/info.toml) | `numeric` `temporal` | 3 (PDDL 2.1) | 17 | 1 | Transporting people by plane between cities; durative actions with fixed durations. |

## ipc-2004

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [psr-middle-derived-predicates-adl](ipc-2004/psr-middle-derived-predicates-adl/info.toml) | `classical` `adl` `derived` | 4 (PDDL 2.2) | 20 |  | Power Supply Restoration after a fault: the state of the network is deduced with derived predicates. |
| [satellite-time-time-windows-strips](ipc-2004/satellite-time-time-windows-strips/info.toml) | `numeric` `temporal` `til` | 4 (PDDL 2.2) | 20 | 1 | Satellites that point their instruments to take images and send them to the ground, only possible within time windows (timed initial literals). |

## ipc-2006

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [pathways-preferences-complex](ipc-2006/pathways-preferences-complex/info.toml) | `numeric` `temporal` `preferences` `constraints` | 5 (PDDL 3) | 20 | 2 | Biochemical pathways: reactions to synthesize substances; durative actions, numeric quantities and preferences. |
| [pipesworld-preferences-complex](ipc-2006/pipesworld-preferences-complex/info.toml) | `numeric` `temporal` `preferences` `constraints` | 5 (PDDL 3) | 18 |  | Transporting oil derivatives through a pipeline network; durative actions and preferences. |
| [storage-preferences-complex](ipc-2006/storage-preferences-complex/info.toml) | `temporal` `preferences` `constraints` | 5 (PDDL 3) | 20 | 1 | Storage with durative actions, preferences (in the goal, in action conditions and in trajectory constraints) and hard constraints. |
| [storage-preferences-qualitative](ipc-2006/storage-preferences-qualitative/info.toml) | `preferences` `constraints` | 5 (PDDL 3) | 20 | 1 | Hoists moving crates between depots and containers, with goal preferences and trajectory constraints (`sometime`, `at-most-once`), without time. |
| [tpp-preferences-complex](ipc-2006/tpp-preferences-complex/info.toml) | `numeric` `temporal` `preferences` `constraints` | 5 (PDDL 3) | 20 | 1 | Traveling Purchaser Problem: trucks buying goods at markets and taking them to depots; durative actions, numeric quantities and preferences. |
| [trucks-preferences-complex](ipc-2006/trucks-preferences-complex/info.toml) | `numeric` `temporal` `preferences` `constraints` | 5 (PDDL 3) | 20 |  | Trucks with durative actions, preferences and trajectory constraints. |
| [trucks-time-constraints](ipc-2006/trucks-time-constraints/info.toml) | `numeric` `temporal` `constraints` | 5 (PDDL 3) | 20 |  | Logistics with trucks whose loading space is organized in areas; some packages have a delivery deadline (`within` constraints over durative actions). |

## ipc-2011

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [barman-sequential-satisficing](ipc-2011/barman-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | A bartender robot prepares cocktails with shot glasses, a shaker and dispensers. |
| [elevator-sequential-satisficing](ipc-2011/elevator-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Fast and slow elevators carrying passengers between floors. |
| [floor-tile-sequential-satisficing](ipc-2011/floor-tile-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 | 2 | Robots painting the tiles of a floor without stepping on the painted ones. |
| [no-mystery-sequential-satisficing](ipc-2011/no-mystery-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Logistics with limited fuel. |
| [openstacks-sequential-satisficing](ipc-2011/openstacks-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Producing orders while minimizing the number of stacks open at the same time. One domain per problem. |
| [parc-printer-sequential-satisficing](ipc-2011/parc-printer-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Scheduling the jobs of a PARC modular printer. One domain per problem. |
| [parking-sequential-satisficing](ipc-2011/parking-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 | 1 | Parking cars in a row by rearranging them in the curb locations of a street. |
| [peg-solitaire-sequential-satisficing](ipc-2011/peg-solitaire-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | The peg solitaire game. |
| [scanalyzer-3d-sequential-satisficing](ipc-2011/scanalyzer-3d-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Conveyor belts taking plants through a scanner to analyze them. |
| [sokoban-sequential-satisficing](ipc-2011/sokoban-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | The Sokoban game: pushing boxes to their goal positions. |
| [tidybot-sequential-satisficing](ipc-2011/tidybot-sequential-satisficing/info.toml) | `classical` `adl` | 2 (PDDL 1.2) | 20 | 2 | Household robots picking up objects and putting them in their place, with a cart. |
| [transport-sequential-satisficing](ipc-2011/transport-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 |  | Logistics with limited-capacity trucks on a road network. |
| [visit-all-sequential-satisficing](ipc-2011/visit-all-sequential-satisficing/info.toml) | `classical` `strips` | 2 (PDDL 1.2) | 20 |  | Visiting every cell of a grid. |
| [woodworking-sequential-satisficing](ipc-2011/woodworking-sequential-satisficing/info.toml) | `classical` `strips` `costs` | 3 (PDDL 2.1) | 20 | 1 | A woodworking shop: cutting, planing, sanding and varnishing parts with several machines. |

## ipc-2020-htn-partial-order

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [barman-bdi](ipc-2020-htn-partial-order/barman-bdi/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 2 | A bartender who prepares cocktails with two hands and a shaker, with methods written in the style of a BDI agent. |
| [monroe-fully-observable](ipc-2020-htn-partial-order/monroe-fully-observable/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 |  | Emergency management in Monroe County, for plan recognition as HTN planning, with full observations. One domain per problem. |
| [monroe-partially-observable](ipc-2020-htn-partial-order/monroe-partially-observable/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 |  | Emergency management in Monroe County, for plan recognition as HTN planning, with partial observations. One domain per problem. |
| [pcp](ipc-2020-htn-partial-order/pcp/info.toml) | `hierarchical` `partial-order` | 1 (STRIPS) | 17 |  | The Post correspondence problem, which is undecidable, as HTN planning. One domain per problem. |
| [rover](ipc-2020-htn-partial-order/rover/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 1 | Rovers exploring Mars: they take samples and pictures and send the data to the lander. A translation of the JSHOP2 domain, with the problems of IPC 2002. |
| [satellite](ipc-2020-htn-partial-order/satellite/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 2 | Satellites that point and calibrate their instruments to take images. |
| [transport](ipc-2020-htn-partial-order/transport/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 1 | Vehicles with a capacity that carry packages over a road network. |
| [um-translog](ipc-2020-htn-partial-order/um-translog/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 1 | Logistics with many kinds of vehicles and cargo (UM Translog). |
| [woodworking](ipc-2020-htn-partial-order/woodworking/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 1 | Making wooden parts with several machines: sawing, planing, polishing, varnishing… |

## ipc-2020-htn-total-order

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [assembly-hierarchical](ipc-2020-htn-total-order/assembly-hierarchical/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Assembling a product part by part following its hierarchy of subassemblies. |
| [barman-bdi](ipc-2020-htn-total-order/barman-bdi/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | A bartender who prepares cocktails with two hands and a shaker, with methods written in the style of a BDI agent. |
| [blocksworld-gtohp](ipc-2020-htn-total-order/blocksworld-gtohp/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Blocksworld: stacking blocks into a given configuration, with the methods of GTOHP. |
| [blocksworld-hpddl](ipc-2020-htn-total-order/blocksworld-hpddl/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Blocksworld with the tail-recursive methods of HPDDL. |
| [childsnack](ipc-2020-htn-total-order/childsnack/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Preparing sandwiches and serving them to children, gluten-free for the coeliac ones. |
| [depots](ipc-2020-htn-total-order/depots/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | Logistics with trucks and hoists that move crates between depots and distributors. |
| [elevator-learned-ecai-16](ipc-2020-htn-total-order/elevator-learned-ecai-16/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | An elevator that carries passengers between floors (Miconic). |
| [entertainment](ipc-2020-htn-total-order/entertainment/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 12 |  | Setting up a home entertainment system by connecting devices with cables. One domain per problem. |
| [factories-simple](ipc-2020-htn-total-order/factories-simple/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Building factories that produce the resources other factories need. |
| [freecell-learned-ecai-16](ipc-2020-htn-total-order/freecell-learned-ecai-16/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | The Freecell solitaire. |
| [hiking](ipc-2020-htn-total-order/hiking/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Couples of hikers walking a route in stages, with cars and tents. |
| [logistics-learned-ecai-16](ipc-2020-htn-total-order/logistics-learned-ecai-16/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Logistics with trucks and planes between cities. |
| [minecraft-player](ipc-2020-htn-total-order/minecraft-player/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 7 |  | Building structures in Minecraft by placing blocks as a player would. |
| [minecraft-regular](ipc-2020-htn-total-order/minecraft-regular/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Building structures in Minecraft (regular construction model). |
| [monroe-fully-observable](ipc-2020-htn-total-order/monroe-fully-observable/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Emergency management in Monroe County, for plan recognition as HTN planning, with full observations. One domain per problem. |
| [monroe-partially-observable](ipc-2020-htn-total-order/monroe-partially-observable/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Emergency management in Monroe County, for plan recognition as HTN planning, with partial observations. One domain per problem. |
| [multiarm-blocksworld](ipc-2020-htn-total-order/multiarm-blocksworld/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Blocksworld with several arms. |
| [robot](ipc-2020-htn-total-order/robot/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | A robot moving through rooms connected by doors to carry packages. |
| [rover-gtohp](ipc-2020-htn-total-order/rover-gtohp/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | Rovers exploring Mars: they take samples and pictures and send the data to the lander. |
| [satellite-gtohp](ipc-2020-htn-total-order/satellite-gtohp/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | Satellites that point and calibrate their instruments to take images. |
| [snake](ipc-2020-htn-total-order/snake/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | Snakes moving on a grid to hunt mice. |
| [towers](ipc-2020-htn-total-order/towers/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | The towers of Hanoi. |
| [transport](ipc-2020-htn-total-order/transport/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Vehicles with a capacity that carry packages over a road network. |
| [woodworking](ipc-2020-htn-total-order/woodworking/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 |  | Making wooden parts with several machines: sawing, planing, polishing, varnishing… |

## ipc-2023-classical

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [folding](ipc-2023-classical/folding/info.toml) | `classical` `adl` `costs` | 3 (PDDL 2.1) | 20 (20 with a plan) |  | Folding a string on a grid, rotating it at its nodes, until it takes a given shape. |
| [labyrinth](ipc-2023-classical/labyrinth/info.toml) | `classical` `adl` `costs` | 3 (PDDL 2.1) | 20 (20 with a plan) |  | A robot moving through a labyrinth of cards that shift along rows and columns, as in the board game. |
| [recharging-robots](ipc-2023-classical/recharging-robots/info.toml) | `classical` `adl` `costs` | 3 (PDDL 2.1) | 20 (20 with a plan) |  | Robots with limited battery that must guard areas of a graph and can pass charge to each other. |
| [ricochet-robots](ipc-2023-classical/ricochet-robots/info.toml) | `classical` `adl` `costs` | 3 (PDDL 2.1) | 20 (20 with a plan) |  | The Ricochet Robots game: robots sliding in one direction until they hit a barrier or another robot. |
| [rubiks-cube](ipc-2023-classical/rubiks-cube/info.toml) | `classical` `adl` | 2 (PDDL 1.2) | 20 (20 with a plan) |  | The Rubik's cube, with conditional effects. |
| [slitherlink](ipc-2023-classical/slitherlink/info.toml) | `classical` `adl` | 2 (PDDL 1.2) | 20 |  | The Slitherlink puzzle: drawing a single closed loop along the edges of a numbered grid. |

## ipc-2023-htn-partial-order

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [colouring](ipc-2023-htn-partial-order/colouring/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 2 | Tiling: filling an n × n square with tiles with coloured edges, so that no edges of different colours touch. |
| [ultralight-cockpit](ipc-2023-htn-partial-order/ultralight-cockpit/info.toml) | `hierarchical` `partial-order` | 2 (PDDL 1.2) | 20 | 3 | Flight procedures from the cockpit of an ultralight aircraft: take-off, cruise, landing and emergencies. |

## ipc-2023-htn-total-order

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [lamps](ipc-2023-htn-total-order/lamps/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | The Lights Out game: pressing lamps of a grid, which change state together with their neighbours, until all are off. |
| [sharpsat](ipc-2023-htn-total-order/sharpsat/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | #SAT: counting the models of a propositional formula in CNF. |
| [snake](ipc-2023-htn-total-order/snake/info.toml) | `hierarchical` `total-order` | 2 (PDDL 1.2) | 20 | 1 | Snakes moving on a grid to hunt mice. |

## ipc-2023-numeric

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [counters](ipc-2023-numeric/counters/info.toml) | `numeric` | 3 (PDDL 2.1) | 20 | 1 | Counters that are incremented and decremented until some inequalities between them hold. |
| [zenotravel](ipc-2023-numeric/zenotravel/info.toml) | `numeric` | 3 (PDDL 2.1) | 20 | 1 | Planes carrying people between cities and burning fuel according to their speed. |

## propios

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [greenhouse](propios/greenhouse/info.toml) | `numeric` `temporal` `continuous` | 3 (PDDL 2.1) | 2 |  | A greenhouse made by hand to gather edge cases of temporal PDDL 2.1 that do not appear in any public benchmark found (neither in the IPC ones nor in those of COLIN/OPTIC or VAL): continuous effects inside `forall` and `when`, conditional effects with `over all` conditions, a non-fixed `?duration` in `at start` effects, a duration whose maximum depends on a continuously changing variable, and a conditional effect on a continuous variable. |

## smtplan

| Collection | Types | Level | Problems | Errata | Description |
|-----------|-------|-------|----------:|--------:|-------------|
| [car-nodrag](smtplan/car-nodrag/info.toml) | `numeric` `pddlplus` | 6 (PDDL+) | 10 | 1 | A car that accelerates and brakes to cover a distance and stop in time: speed and position change through a process, and an event blows the engine if it is pushed too hard. |
| [generator-events](smtplan/generator-events/info.toml) | `numeric` `temporal` `continuous` `pddlplus` | 6 (PDDL+) | 8 | 3 | A generator that must run for a period of time while being refuelled from tanks: one durative action, one non-linear process and two events. |
| [generator-linear](smtplan/generator-linear/info.toml) | `numeric` `temporal` `continuous` | 3 (PDDL 2.1) | 8 | 1 | The generator with linear refuelling: PDDL 2.1 with linear continuous effects, without processes or events. |
| [generator-nonlinear](smtplan/generator-nonlinear/info.toml) | `numeric` `temporal` `continuous` | 3 (PDDL 2.1) | 8 | 2 | The generator with non-linear refuelling: PDDL 2.1 with non-linear continuous effects. |
| [generator-toricelli](smtplan/generator-toricelli/info.toml) | `numeric` `temporal` `continuous` | 3 (PDDL 2.1) | 9 | 3 | The generator with refuelling following Torricelli's law: non-linear continuous effects and state-dependent durations. |
