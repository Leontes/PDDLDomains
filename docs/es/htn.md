# Planificación jerárquica (HTN)

[English](../en/htn.md) · **Español**

El catálogo trae los benchmarks jerárquicos de las IPC de 2020 y 2023 en HDDL, la extensión
jerárquica de PDDL: tareas abstractas (`:task`), métodos que las descomponen (`:method`) y,
en cada problema, una red de tareas inicial (`:htn`). Las herramientas del repositorio los
leen, los clasifican, los revisan, validan sus planes, generan problemas nuevos con su plan y
sacan trazas de sus planes.

```bash
pddldomains list --type hierarchical                      # las colecciones jerárquicas
pddldomains dataset htn-smoke-test                        # el problema más pequeño de cada una
pddldomains lint ipc-2020-htn-total-order/transport
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-depots -n 10 -p crates=4..8          # un generador de la IPC
pddldomains trace --task ipc-2020-htn-total-order/transport/p01 plan.txt --missing 20
```

## Colecciones

| Origen | Colecciones | Repositorio | Commit |
|--------|------------:|-------------|--------|
| `ipc-2020-htn-total-order` | 24 | [panda-planner-dev/ipc2020-domains](https://github.com/panda-planner-dev/ipc2020-domains) | `9e31324` |
| `ipc-2020-htn-partial-order` | 9 | (el mismo) | |
| `ipc-2023-htn-total-order` | 3 (lamps, sharpsat, snake) | [ipc2023-htn/ipc2023-domains](https://github.com/ipc2023-htn/ipc2023-domains) | `46a5665` |
| `ipc-2023-htn-partial-order` | 2 (colouring, ultralight-cockpit) | (el mismo) | |
| `hddl-2.1` | 2 (satellite, transport) | [pellierd/HDDL2.1](https://github.com/pellierd/HDDL2.1) | `e05bc34` |

- La IPC 2023 reutilizó casi todos los dominios de 2020 con los mismos ficheros. Cada
  colección está una sola vez, en su primer origen, y su ficha dice si se usó en 2023. De
  la IPC 2023 solo se han traído los dominios nuevos y los problemas nuevos de snake.
- De cada colección están los 20 primeros problemas del origen, en orden natural (todos si
  hay menos). La excepción es minecraft-player, con los 7 de menos de 2 MB (los demás pesan
  de 2,4 a 31 MB). `pddldomains sources fetch` trae los que faltan.
- El origen de SharpSAT no trae los problemas, sino las fórmulas CNF y el script que los
  genera (`cnf2hddl.py`): `sources` lo ejecuta con cada fórmula (`convert` en la ficha), como
  `encode-cnfs.sh` del origen, desde el directorio de la colección y con la ruta relativa de
  la fórmula, que el script copia en el nombre del problema.
- En ultralight-cockpit se usa `UL_domain-type-fix.hddl`, que los organizadores recomiendan
  en lugar del de la competición, y faltan los cinco problemas sin solución.
- Las dos colecciones de HDDL 2.1 son ejemplos de una propuesta de lenguaje con tiempo y
  números, con acciones durativas. Las herramientas de este repositorio las leen, clasifican
  y revisan, pero no las simulan, validan ni generan.

### Ficheros

Las colecciones jerárquicas usan la extensión `.hddl`: `domain.hddl` y `pNN.hddl`, o un
dominio por problema (`domain-pNN.hddl`: monroe, pcp, entertainment).

Las herramientas leen HDDL sin distinguir mayúsculas, como PDDL. pandaPIparser, en cambio,
las distingue, así que los ficheros conservan las del origen y el generador escribe los
nombres como aparecen en el dominio y el problema base.

### Erratas

Como en el resto del catálogo, los errores se han corregido en los ficheros y se documentan
en la ficha: requisitos sin declarar (`:equality`, `:negative-preconditions`,
`:method-preconditions`, y en SharpSAT también `:hierarchy`), un guion pegado al tipo y
problemas que decían ser de otro dominio (`(:domain domain_htn)` en transport, de orden
parcial).

También se han corregido los nombres compartidos (‡), sin cambiar nada de lo que sale en un
plan: solo se han renombrado tipos, predicados y nombres de dominio, nunca objetos, acciones,
tareas ni métodos, así que cualquier plan de los problemas originales vale igual para los del
catálogo.

- En ultralight-cockpit, los objetos se llamaban como sus tipos salvo por las mayúsculas (el
  objeto `engine` es de tipo `Engine`): todos los tipos llevan el prefijo `t_` (`t_Engine`),
  como los predicados llevan `p_` y los métodos `m_`;
- el tipo `SUIT` de freecell pasa a `SUIT-TYPE` (el predicado `SUIT` conserva su nombre) y el
  predicado `ingredient` de barman-bdi, que no se usa, a `isIngredient`;
- los dominios que se llamaban como un tipo o un objeto toman el nombre de la colección
  (`depots`, `rover-gtohp`, `satellite-gtohp`) o, si ese nombre también es un tipo, con
  `-htn` (`rover-htn`, `satellite-htn`, `snake-htn`);
- en woodworking de orden parcial, los problemas que declaraban otra vez como objeto la
  constante `colourfragments` ya no lo hacen.

Se comprobó con pandaPIparser que los mismos planes valen con los ficheros de antes y de
después en todas las colecciones corregidas. Quedan los avisos de hechos repetidos (en
ultralight-cockpit, towers y woodworking), que no cambian nada.

## Clasificación

| Tipo | Cuándo |
|------|--------|
| `hierarchical` | el dominio tiene tareas abstractas o métodos, o el problema red inicial |
| `total-order` | todas las redes (las de los métodos y la inicial) van en secuencia, con `:ordered-subtasks` o con órdenes que las ordenan del todo |
| `partial-order` | alguna red deja subtareas sin ordenar |

Un dominio jerárquico no es `classical`. Sus requisitos son `:hierarchy` (tareas, métodos o
red inicial) y `:method-preconditions` (la precondición de un método), y las fórmulas de los
métodos siguen las reglas de siempre. El nivel de versión de PDDL sale de lo que usan sus
acciones (`hddl-2.1/transport` es de nivel 3, por sus acciones durativas), pero las
colecciones jerárquicas van aparte en `pddldomains levels` y en el índice.

## Datasets

Un problema jerárquico no lo resuelve un planificador clásico, así que **una selección solo
incluye problemas jerárquicos si los pide**:

- con un tipo jerárquico en `types` (`hierarchical`, `total-order` o `partial-order`);
- con `:hierarchy` en `requirements`;
- eligiendo colecciones con `collections`;
- o con `hierarchical = true` (`--hierarchical` en la CLI). `hierarchical = false` los deja
  fuera siempre.

Así, `smoke-test`, `by-level` y el resto de definiciones no cambian. Las jerárquicas son
`htn-smoke-test` (el problema más pequeño de cada colección), `htn-total-order` y
`htn-partial-order` (los cinco más pequeños de cada colección, sin HDDL 2.1).

## Revisión

`pddldomains lint` revisa también tareas, métodos y redes de tareas:

| Código | Nivel | Qué |
|--------|-------|-----|
| `undeclared-task` | error | una subtarea, o la tarea de un método, que no es una tarea ni una acción declarada |
| `method-for-action` | error | un método que descompone una acción |
| `repeated-subtask-id` | error | dos subtareas con el mismo identificador en una red |
| `undeclared-subtask-id` | error | una restricción de orden con una subtarea que no existe |
| `ordering-cycle` | error | órdenes que forman un ciclo |
| `invalid-method`, `invalid-network` | error | métodos y redes mal formados |
| `missing-htn` | aviso | un problema sin red inicial para un dominio jerárquico |
| `multiple-supertypes` | aviso | tipos declarados con varios supertipos (herencia múltiple, como en um-translog) |

Las aridades, los tipos de los argumentos de las subtareas (`incompatible-type`), las
variables y los requisitos se revisan como en PDDL. Un problema jerárquico no necesita
`:goal`, y una acción sin `:effect` es normal en HTN.

## Validación de planes

Los planes jerárquicos van en el formato de las IPC de 2020 y 2023: las acciones con su
identificador, en orden, `root` con las tareas de la red inicial y cada tarea abstracta con
su método y sus subtareas:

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

Las subtareas de cada método (y las tareas de `root`) van en un orden que respete los órdenes
del método: pandaPIparser empareja cada una, por orden, con una subtarea del método cuyas
predecesoras ya se han emparejado. Los planes de `htn-walk` las escriben en el orden en que
se ejecutan.

`pddldomains validate` los valida con el verificador de **pandaPIparser**, el de las IPC.

### Instalar pandaPIparser

`scripts/build_panda.sh` lo descarga (commit `88c0995`) y lo compila en `tools/bin/`.
Necesita git, make, g++ (con C++17), flex, bison y gengetopt. En Debian y Ubuntu:

```bash
sudo apt install flex bison gengetopt     # una vez
scripts/build_panda.sh
pddldomains tools                         # comprueba qué herramientas externas hay
```

`scripts/install_deps.sh` instala lo que falte de todas las herramientas externas (VAL, los
generadores y pandaPIparser) con el gestor de paquetes del sistema (apt-get, dnf, pacman o
brew), y con `--build` las compila todas (`--dry-run` solo dice lo que haría). Se probó en
Ubuntu 24.04 bajo WSL2, con flex 2.6.4, bison 3.8.2, gengetopt 2.23 y g++ 13.3; el
ejecutable se enlaza de forma estática y no necesita nada más para funcionar.

Si pandaPIparser no está compilado, valida con el **verificador interno**
(`pddldomains.htn`), y la salida lo dice (`[verificador interno]`). Comprueba, con el mismo
emparejamiento que pandaPIparser:

- que la descomposición es un árbol cuyas raíces son las tareas de la red inicial, con sus
  variables, restricciones y órdenes, y del que sale cada acción una vez;
- que cada método descompone su tarea en sus subtareas, con sus tipos y restricciones, y
  que su precondición se cumple antes de su primera acción;
- que las acciones respetan los órdenes de los métodos;
- que el plan es ejecutable (con el simulador de `trace`) y alcanza el objetivo, si lo hay.

No comprueba la precondición de un método sin acciones. Es una comprobación independiente de
la búsqueda que hace el generador, pero no la de las IPC: para resultados que se vayan a
publicar, mejor pandaPIparser.

## Generación de problemas

Hay dos formas de generar problemas HTN:

- los **generadores de las IPC**, portados a Python (o, los que no se pueden portar por su
  licencia, como externos): `htn-barman-bdi`, `htn-depots`, `htn-sharpsat`, `htn-snake`…
  Dan problemas como los de la competición, sin plan; la lista y cómo se comprobó cada uno
  están en [generadores.md](generadores.md#de-las-ipc-de-htn-generatorshtn);
- `htn-walk`, genérico, que da problemas más fáciles, pero con plan, para cualquier
  colección jerárquica.

### `htn-walk`

```bash
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-walk -p collection=rover -p tasks=3..6       # más tareas
pddldomains generate htn-walk -p collection=lamps -p mode=state       # nuevo estado inicial
pddldomains generate htn-walk -p collection=childsnack -p mode=both -p steps=20
```

Es genérico, para cualquier colección jerárquica sin acciones durativas. Parte de un problema
de la colección (`base`, por defecto el más pequeño) y:

- `mode=tasks` (por defecto): forma una red inicial nueva con `tasks` instancias al azar de
  las tareas de la red del problema base (`deliver` en transport). Cada una se añade solo si
  se puede descomponer desde el estado al que lleva la anterior. El problema no tiene
  objetivo;
- `mode=state`: cambia el estado inicial por el del problema base tras `steps` acciones al
  azar, si su red y su objetivo se pueden descomponer desde él;
- `mode=both`: las dos cosas.

La descomposición encontrada es un plan jerárquico, así que el problema tiene solución. Se
guarda como `pNN.plan` y `generate` la valida (con pandaPIparser o con el verificador
interno). Las redes de orden total se escriben con `:ordered-subtasks` y las de orden parcial
sin órdenes, porque el plan encontrado es una de sus linealizaciones.

La búsqueda (`pddldomains.htn.Decomposer`) descompone las tareas al azar, con vuelta atrás:

- elige al azar método y variables libres, con las variables sacadas de los hechos que
  encajan con su precondición y sus restricciones;
- usa profundización iterativa y reinicios con más expansiones cada vez;
- corta las recursiones por la izquierda: no descompone una tarea que ya se está
  descomponiendo en el mismo estado.

No entrelaza las subtareas de métodos distintos, y se para tras `budget` expansiones por
tarea. Con los valores por defecto genera problemas para 35 de las 38 colecciones de las IPC
(pandaPIparser dio por válidos los 147 planes de una prueba en todas ellas).
No lo consigue en pcp (un problema indecidible), monroe-fully-observable de orden total y
minecraft-player, que es muy lenta. En otras, como woodworking, um-translog o
assembly-hierarchical, solo una parte de las tareas al azar se descompone a tiempo: tarda
más, pero funciona. Las tareas son fáciles: sirven para tener muchas variantes de un
dominio, no para medir.

## Trazas

`pddldomains trace` acepta planes jerárquicos. Ejecuta sus acciones en orden y añade a la
traza el identificador de cada acción y la descomposición (`hierarchy`: `root` y las tareas
con su método y sus subtareas), sin degradar. Ver [trazas.md](trazas.md).

## Desde Python

```python
import random
from pddldomains.htn import Decomposer, read_plan
from pddldomains.pddl import read_domain, read_problem, read_text

engine = Decomposer(read_domain(read_text(dominio)), read_problem(read_text(problema)))
plan = engine.solve_network(engine.problem.htn, engine.initial_state(), random.Random(1))
print(plan.text())                       # el plan en el formato de las IPC
engine.verify(read_plan(texto))          # lo que falla de un plan ([] si es válido)
```
