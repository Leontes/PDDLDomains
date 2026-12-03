# Planificación jerárquica (HTN)

[English](../en/htn.md) · **Español**

El catálogo trae los benchmarks jerárquicos de las IPC de 2020 y 2023 en HDDL, la extensión
jerárquica de PDDL: tareas abstractas (`:task`), métodos que las descomponen (`:method`) y,
en cada problema, una red de tareas inicial (`:htn`). Las herramientas del repositorio los
leen, los clasifican, los revisan, validan sus planes, generan problemas nuevos con su plan,
sacan trazas de sus planes y los traducen a HPDL, el lenguaje del planificador SIADEX (y de
HPDL a HDDL).

```bash
pddldomains list --type hierarchical                      # las colecciones jerárquicas
pddldomains dataset htn-smoke-test                        # el problema más pequeño de cada una
pddldomains lint ipc-2020-htn-total-order/transport
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains generate htn-walk -p collection=ipc-2020-htn-total-order/transport -n 10
pddldomains generate htn-depots -n 10 -p crates=4..8          # un generador de la IPC
pddldomains trace --task ipc-2020-htn-total-order/transport/p01 plan.txt --missing 20
pddldomains translate --to hpdl ipc-2020-htn-total-order/transport -o salidas/hpdl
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
  números, con acciones durativas. Las herramientas de este repositorio las leen, clasifican,
  revisan y traducen a HPDL, pero no las simulan, validan (salvo los planes de SIADEX, ver
  [Tiempo](#tiempo-hddl-21)) ni generan.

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

`pddldomains validate` los valida con el verificador de **pandaPIparser**, el de las IPC, y,
si lo acepta, también con el verificador interno (abajo): pandaPIparser da por válida una tarea
descompuesta con menos subtareas de las que tiene su método, como en un plan al que le falta
una acción. Un plan con identificadores repetidos o citados sin definir se rechaza antes de
llamarlo, porque con él pandaPIparser falla con un error de segmentación.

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

## HPDL y SIADEX

[SIADEX](https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner) es un planificador HTN
que lee HPDL (HTN-PDDL). `pddldomains translate --to hpdl` traduce las colecciones
jerárquicas a HPDL, y `pddldomains translate plan --from siadex` convierte los planes de
SIADEX al formato de las IPC sobre el HDDL original, para validarlos con pandaPIparser. La
traducción es correcta: todo plan que SIADEX encuentra para un problema traducido es un plan
válido del HDDL original. Lo que se puede perder es completitud, y se dice dónde.

```bash
pddldomains translate --to hpdl ipc-2020-htn-total-order/transport -o salidas/hpdl
pddldomains translate --to hpdl DOMINIO.hddl PROBLEMA.hddl... -o DIR      # ficheros sueltos
pddldomains dataset htn-smoke-test --export salidas/smoke --to hpdl        # un dataset
D=salidas/hpdl/ipc-2020-htn-total-order/transport
tools/bin/siadex -d $D/domain.hpdl -p $D/p01.hpdl > salida.txt 2>&1
pddldomains translate plan --from siadex salida.txt --map $D/traduccion.json -o plan.txt
pddldomains validate --task ipc-2020-htn-total-order/transport/p01 plan.txt
pddldomains siadex --task ipc-2020-htn-total-order/transport/p01           # todo junto
```

Cada colección se escribe en `DIR/<colección>/`: `domain.hpdl` (uno por colección, o
`domain-pNN.hpdl` si el HDDL tiene uno por problema), un `pNN.hpdl` por problema y el mapa,
`traduccion.json`. Los nombres y su grafía son los del HDDL, y la misma entrada da siempre los
mismos bytes. Las dos colecciones de HDDL 2.1, temporales, también se traducen (ver
[Tiempo](#tiempo-hddl-21)).

### Las reglas

| Regla | Qué hace |
|-------|----------|
| T1. Requisitos | `:hierarchy` pasa a `:htn-expansion` y los numéricos a `:fluents`; `:method-preconditions` y `:method-constraints` se quitan, y se añaden los que exige lo que escribe el traductor (`:conditional-effects`, `:equality`, `:universal-preconditions`…). Al final se comprueba, con las reglas de HPDL (`pddldomains.hpdl.requirements`), que el dominio declara todo lo que usan él y sus problemas: por ejemplo, `(not (and …))` exige `:disjunctive-preconditions`. |
| T2. Nombres | Se renombran, con `_2`, `_3`…, los que SIADEX no admite o no distingue: `bind` y `between`, los que solo se diferencian en las mayúsculas (tipos, constantes, objetos, predicados, funciones, tareas y acciones son un solo espacio de nombres) y los que no empiezan por una letra (que llevan además el prefijo `n`). Un nombre no ASCII es un error. Los nombres que crea el traductor empiezan por `hddl_` y no chocan con ninguno. |
| T3. Tipos | La jerarquía se copia (la herencia múltiple, con `either`). Para enumerar los objetos de un tipo `T` se declara `(hddl_type_T ?x - object)`, y cada problema lleva un hecho por cada objeto o constante de `T` o de sus subtipos. Solo para los tipos que hacen falta. |
| T4. Acciones | Se copian. `(not (exists …))`, que SIADEX evalúa mal, pasa a `(forall … (not …))` en todas las condiciones. Las adiciones y los borrados se condicionan para rodear un fallo de SIADEX al volver atrás (abajo). |
| T5. Cabecera de los métodos | Los métodos van dentro de su tarea, con los parámetros de esta. La cabecera (`:task`) pasa a comprobaciones: una variable repetida da `(= ?a ?b)`; una constante, `(= ?a c)`; un tipo más estrecho que el de la tarea, `(hddl_type_T ?a - T)`. Las demás variables se renombran si chocan con los parámetros. |
| T6. Precondición | SIADEX liga de izquierda a derecha y solo con literales positivos, así que la precondición se reordena: primero los literales positivos (con el tipo anotado, `?y - T`, si es más estrecho que el del predicado); después `(hddl_type_T ?v - T)` por cada variable que no ligan (por ejemplo, las que solo están en las subtareas); el resto de la precondición, y las comprobaciones de T5 y T7. |
| T7. Restricciones | `(= u v)` con una variable libre la elimina (el `=` de SIADEX no liga); `(not (= u v))` va como comprobación; cualquier otra es un error. |
| T8. Redes | El orden parcial se descompone en serie y paralelo: secuencias, `( … )`, y bloques sin orden, `[ … ]` (o `< … >` con `--parallel angles`). Una red que no es serie-paralelo da un error; con `--non-sp linearize` se toma una extensión lineal, con un aviso. Un bloque sin orden al final de una secuencia lleva detrás una inline vacía, por otro fallo de SIADEX (abajo). |
| T9. Red inicial | Va en `:tasks-goal`. Si tiene variables (`:htn :parameters`), pasa a ser la red del único método de una tarea auxiliar, `hddl_root_<problema>`, que recibe los objetos que usa la red y liga las variables en su precondición; el problema llama a esa tarea. SIADEX no propaga la ligadura de una variable de la red objetivo (abajo). |
| T10. Objetivo | Un `:goal` que no está vacío se comprueba con una inline al final de la red objetivo, que no sale en el plan. |
| T11. Objetos y estado inicial | Se copian, con los hechos de tipo de T3. Los de los objetos de la red inicial van al final: SIADEX prueba las ligaduras en el orden de `:init`, y así no empieza por el destino de una tarea recursiva por la izquierda, que puede llevarle a una recursión sin fin. |
| T12. Errores | Los métodos durativos y los órdenes temporales de HDDL 2.1, las restricciones que no son `=` ni `not =`, las redes que no son serie-paralelo (sin `--non-sp linearize`), los tipos `either` en variables de métodos y los nombres no ASCII dan un error que dice qué y dónde. |

### Qué se pierde con `[ ]`

SIADEX ejecuta las tareas de un bloque `[ ]` en el orden escrito, sin volver atrás sobre él y
sin intercalar sus subtareas: si la única solución necesita otro orden, o intercalar las
subtareas de dos tareas sin orden entre sí, no la encuentra. `< >` prueba todos los órdenes e
intercala, así que no pierde soluciones, pero la búsqueda crece mucho: en `htn-smoke-test` no
resuelve ninguno más y da 26 planes en vez de 29, porque rover, transport y woodworking de
orden parcial se quedan sin memoria. Por eso `[ ]` es la opción por defecto. Con `--non-sp linearize` se pierden además los demás órdenes de la red (hoy todas
las redes del catálogo son serie-paralelo).

### El mapa

`traduccion.json` guarda lo que hace falta para volver al HDDL original:

- `source`: la colección y la versión del catálogo (`git describe`);
- `options`: las opciones de la traducción;
- `renamed`: por clase de nombre, solo los que cambian (original → HPDL);
- `auxiliary`: lo que crea el traductor: los predicados (`predicates`), el predicado de tipo
  de cada tipo (`types`) y las tareas raíz (`tasks`);
- `problems`: por problema, si comprueba el `:goal` (`goal_check`), su tarea raíz y los
  objetos que recibe (`root_task` y `root_arguments`) y, si tiene un dominio propio, cuál
  (`domain`);
- `time_scale`: por cuánto se multiplica el tiempo, en un dominio temporal (ver
  [Tiempo](#tiempo-hddl-21));
- `warnings`: los avisos de la traducción (pérdidas de completitud).

El conversor quita del plan las inlines y la tarea raíz (sus subtareas pasan a ser las de
`root`) y devuelve a cada nombre el original.

Un plan de otro planificador de HPDL, en el formato de las IPC y con los nombres del HPDL
traducido, vuelve al HDDL original con `translate plan --from hpdl PLAN --map traduccion.json`:
cada nombre vuelve a ser el original, con la grafía del HDDL (HPDL no distingue mayúsculas, y
pandaPIparser sí; la grafía se toma del problema de `--task` o, si no, de la colección del
mapa), y la tarea raíz se empalma. Los identificadores pueden ser cualesquiera, porque el plan
se renumera, y el plan no lleva inlines.

```bash
pddldomains translate plan --from hpdl plan.txt --map DIR/traduccion.json -o plan-hddl.txt
pddldomains validate --task ipc-2020-htn-total-order/woodworking/p02 plan-hddl.txt
```

### Ejecutar SIADEX

`scripts/build_siadex.sh` clona HPDL-Planner en `tools/HPDL-Planner` (commit `1d61e4b`),
corrige el enlazado de su `CMakeLists.txt` y lo compila en un contenedor Docker con Ubuntu
20.04, porque necesita Python 2.7. Hacen falta git y Docker. Deja en `tools/bin/siadex` un
envoltorio que lo ejecuta en ese contenedor:

```bash
tools/bin/siadex [--time S] [--memory MB] [--depth_limit N | --no-depth-limit] \
                 -d DOMINIO.hpdl -p PROBLEMA.hpdl
```

Siempre con `-t` (el árbol de la descomposición, que necesita el conversor) y, por defecto,
con 60 s, 2048 MB de memoria virtual y profundidad 2000. El límite de profundidad hace falta
porque SIADEX busca en profundidad sin detectar ciclos: con un método recursivo puede bajar sin
fin hasta quedarse sin memoria. No admite `-x`, que da un fallo de segmentación. El árbol sale
por stderr y el plan por stdout, y el conversor necesita los dos (`> salida.txt 2>&1`).

`pddldomains siadex` lo hace todo: traduce (con caché en `.cache/hpdl/`), resuelve, convierte
el plan y lo valida, y escribe una línea por problema con el resultado (`plan`, `no-plan`,
`memory`, `time`, `parse-error` o `error`), las acciones y la validación. Admite colecciones,
datasets y `--task`, y `-o DIR` guarda las salidas y los planes. `pddldomains tools` dice si
SIADEX está instalado.

Con 60 s, 2 GB y profundidad 2000, de los 38 problemas de HDDL clásico de `htn-smoke-test`,
SIADEX encuentra 29 planes, todos válidos con pandaPIparser y con el verificador interno; 3 se
quedan sin tiempo (monroe), 4 sin memoria (freecell, hiking, logistics y satellite-gtohp) y 2
sin plan (pcp y colouring). Estos dos necesitan intercalar las subtareas de tareas sin orden
entre sí (en pcp, cada acción de una gramática pasa el turno a la otra; en colouring, las filas
y las líneas se sincronizan por una «cinta»), lo que no se puede con `[ ]`. Con `< >` tampoco
los resuelve: incluso con 4 GB y 10 minutos, se queda sin memoria buscando (colouring, en
menos de un minuto; pcp, a los diez, o sin límite de profundidad, sin tiempo).

### Fallos de SIADEX que rodea la traducción

- **La ligadura de una variable de la red objetivo no se propaga.** Ni la de una inline, ni la
  de la precondición de un método sobre los parámetros de su tarea, ni la de una acción llegan
  a las demás apariciones de la variable; si nada más la liga, SIADEX aborta con «Trying to
  assert a literal in the current state with unbound vars». Sí llegan a sus subtareas las
  variables que un método liga en su precondición: de ahí la tarea raíz de T9.
- **Un bloque sin orden al final de una red.** Si la red de un método acaba en un bloque `[ ]`
  o `< >`, SIADEX no lo termina entero antes de lo que sigue a la tarea en la red de arriba: se
  queda sin plan («Empty stack») o da «Trying to expand an expanded task». Una inline vacía al
  final de la secuencia lo evita (T8).
- **Deshacer la adición de un hecho que ya era cierto lo borra.** Al volver atrás sobre una
  acción que añadió un hecho que ya era cierto, SIADEX lo quita del estado, que queda mal:
  deja de encontrar soluciones (le pasaba a woodworking) y podría dar planes que no son
  válidos. Cada adición se condiciona a que el hecho no sea cierto, `(when (not (p u)) (p u))`,
  y cada borrado del mismo predicado a que la acción no añada el mismo hecho,
  `(when (not (= t u)) (not (p t)))`, para conservar la semántica de PDDL (la adición gana).
  Deshacer el borrado de un hecho falso no da problemas.
- **`(not (exists …))` falla siempre** (T4), y una comparación o una negación con una variable
  libre no la liga (T6).

### De HPDL a HDDL

`pddldomains translate --to hddl` lee HPDL (un dominio con sus problemas) y lo traduce a HDDL.
La semántica es la del manual de HPDL, o la de PDDL donde SIADEX tiene un fallo: el HDDL
admite todos los planes que encontraría SIADEX y, donde SIADEX poda la búsqueda, también
otros, y se avisa.

```bash
pddldomains translate --to hddl DOMINIO.hpdl PROBLEMA.hpdl... -o DIR
pddldomains translate plan --from hddl plan.txt --map DIR/traduccion.json   # vuelta al HPDL
```

El lector entiende todo HPDL: redes en árbol con secuencias, `[ ]`, `< >`, `! t`, inlines y
restricciones temporales; cortes, `:random`, `:sortby`, `bind` y `:print`; código Python entre
llaves y `:PyInit`; `:customization`, `:meta` y `:tag`; acciones durativas y literales
temporizados (`(between 10 and 20 and every 5 (p))`). La traducción sigue estas reglas:

| Regla | Qué hace |
|-------|----------|
| H1. Métodos | `(:method m …)` de la tarea `t` pasa a `(:method t__m …)`. Sus parámetros son los de `t` más las variables libres, con el tipo de su anotación (`?x - T`) o, si no la tiene, el más estrecho de las firmas de los predicados, funciones y subtareas donde aparece (`object` si no se puede inferir). |
| H2. Redes | Una secuencia pasa a `:ordered-subtasks`; con bloques sin orden, a `:subtasks` con `:ordering`. Con `[ ]` el HDDL admite órdenes que SIADEX no prueba, y `! t` pierde la inmediatez: se avisa. Las restricciones temporales dan error (fase 3). |
| H3. Inlines | `(:inline φ ε)` pasa a una acción `hddl_inline_<k>`, con precondición φ, efecto ε y sus variables libres como parámetros (en la red objetivo, también los objetos del problema que usa). `(:!inline φ ε)`, que según el manual nunca falla, pasa a una acción sin precondición y con efecto `(when φ ε)`. Una inline vacía se quita. |
| H4. Control de la búsqueda | Los cortes (`(! φ)` y `(! (:method …) …)`), `:random`, `:sortby` y `:print` se quitan, con un aviso. |
| H5. `bind` | Un fluente de objeto `f` pasa a un predicado `(f args ?v)`: `(bind ?v (f args))` y `(= ?v (f args))` pasan a `(f args ?v)`, y `(assign (f args) x)` borra el valor anterior y añade `(f args x)`. Con un fluente numérico, error (solo se podría en HDDL 2.1). |
| H6. Python | Las funciones y los derivados con código Python, y `:PyInit`, dan error. |
| H7. `:maintain` | `(:maintain (P a))` hace cierto `(P a)` y lo protege con `(hddl_protected_P a)`; una acción que borra `P` exige que no esté protegido, y `(not (:maintain (P a)))` quita la protección (SIADEX no protege, que es otro de sus fallos). |
| H8. Tiempo | Las acciones durativas pasan a las de HDDL 2.1 y las ventanas `(between a and b lit)`, a literales temporizados (ver [Tiempo](#tiempo-hddl-21)). Las ventanas periódicas, las restricciones temporales de las redes y `:customization` (salvo el horizonte, que se quita con un aviso) dan error. |
| H9. Problema | `:tasks-goal` pasa a `:htn`, con las variables de la red en `:parameters` (con el tipo inferido); un `:goal`, a `:goal`. |
| H10. Requisitos | Al revés que en T1 (`:htn-expansion` pasa a `:hierarchy`), más los que exige lo que se escribe. |

Además:

- **Nombres.** HPDL no distingue mayúsculas en ASCII: cada nombre se escribe como se declaró,
  y las variables, en minúsculas. Un nombre que HDDL no admite (con letras no ASCII, por
  ejemplo) es un error.
- **Derivados.** HDDL no tiene predicados derivados (y pandaPIparser no los lee): un derivado
  se sustituye por su definición donde se usa, con sus otras variables en un `exists`. Uno
  recursivo da error.
- **Variables libres en una acción.** HPDL deja que la precondición de una acción ligue
  variables que no son parámetros. Si no salen en el efecto, pasan a un `exists`; si salen,
  es un error.
- **El rodeo de T4.** Las adiciones y los borrados condicionados que pone la traducción a HPDL
  vuelven a ser efectos simples, que en PDDL significan lo mismo (y pandaPIparser no admite
  `=` en la condición de un `when`).

El mapa (`traduccion.json`, con `"from": "hpdl"`) guarda de cada método HDDL su tarea y su
nombre original, las acciones de las inlines, los predicados que se crean, los fluentes que
pasan a predicados y los avisos. `translate plan --from hddl` lo usa para devolver un plan del
HDDL traducido a los nombres del HPDL: quita las acciones de las inlines y devuelve a cada
método su nombre.

De ida y vuelta (HDDL → HPDL → HDDL), las 38 colecciones de HDDL clásico dan el mismo modelo:
las mismas tareas, y en cada método las mismas subtareas con el mismo orden; solo cambian los
nombres de los métodos y lo auxiliar. pandaPIparser lee todas las traducciones.

### Tiempo (HDDL 2.1)

Las dos colecciones de HDDL 2.1 del catálogo (transport y satellite) tienen acciones
durativas, números y, en satellite, literales temporizados. Las traducciones los cubren en las
dos direcciones, con lo que SIADEX puede leer:

- **Acciones durativas.** Se copian, con las condiciones `at start`, `at end` y `over all` y
  los efectos `at start` y `at end`. SIADEX comprueba las condiciones `at end` al empezar la
  acción, así que se refuerzan con `over all` (y se pierden, con un aviso, los planes en los
  que se cumplen después). La gramática de SIADEX no admite efectos condicionales en las
  acciones durativas, así que no llevan el rodeo de T4. `at <número>` no se puede escribir:
  SIADEX no lo lee.
- **Literales temporizados.** SIADEX tampoco lee `(at t lit)` en el estado inicial, así que
  pasan a ventanas `(between a and b lit)` en las que el átomo es cierto. Con una ventana
  [a, b], SIADEX deja empezar en a…b−1 una acción con `at start` y acabar en b como mucho una
  con `over all`, que es como el intervalo [a, b) de PDDL.
- **Tiempos enteros.** SIADEX redondea los tiempos y las duraciones a enteros (2,5 pasa a 2).
  Si hay decimales (en las duraciones, en los literales temporizados o en los valores de las
  funciones que dan las duraciones), el tiempo se multiplica por 10^k. Los valores de las
  funciones que solo salen en las duraciones se multiplican en el estado inicial; lo demás, en
  el dominio, con `(* 10^k …)`. Se hace así porque SIADEX aborta, en lugar de descartar esa
  rama, si dentro de una operación hay una función sin valor. El mapa guarda el factor
  (`time_scale`) y el conversor deshace la escala.
- **Lo que no se puede escribir en HPDL**: los métodos durativos, los órdenes temporales entre
  subtareas (`(< (end t1) (start t2))`) y las restricciones temporales de HDDL 2.1 dan error.
- **De HPDL a HDDL 2.1**, las acciones durativas pasan igual (una condición sin momento es
  `at start`, y `(between at start and at end φ)` es `over all`), y las ventanas
  `(between a and b lit)`, a literales temporizados. Las ventanas periódicas (`and every`), las
  restricciones temporales de las redes y `:customization` (salvo el horizonte) dan error.

SIADEX escribe el inicio y el fin de cada acción del plan. `translate plan --from siadex …
--schedule FICHERO` escribe, además del plan jerárquico, el plan temporal de las acciones en
el formato de PDDL 2.1 (`t: (acción args) [duración]`). SIADEX pone en el mismo instante
sucesos que dependen uno de otro (el final de una acción y el comienzo de la que usa su
efecto), y PDDL 2.1 exige separarlos: el conversor pone cada comienzo al menos 0,01 después
del suceso anterior, sin cambiar las duraciones. pandaPIparser no lee HDDL 2.1, así que
`pddldomains siadex` valida el plan temporal con VAL sobre el dominio sin la jerarquía
(`[VAL, sin la jerarquía]`): comprueba que las acciones se pueden ejecutar en esos tiempos, no
la descomposición.

En `htn-smoke-test`, SIADEX resuelve transport (8 acciones, válido con VAL). satellite p01 no
tiene plan, tampoco en HDDL: el satélite empieza apuntando a `star0`, desde donde no hay
ningún `turn-time`, y los métodos no pueden girar desde una dirección de calibración hacia un
sitio. En una variante que sí tiene solución (con un instrumento ya calibrado y el satélite
apuntando a un sitio), SIADEX encuentra un plan de 8 acciones, válido con VAL, con duraciones
con decimales y dentro de las ventanas de observación.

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

La traducción a HPDL y el conversor de los planes de SIADEX:

```python
from pddldomains.hpdl import HPDLOptions, translate_domain, translate_problem
from pddldomains.siadex import siadex_plan

hpdl, mapa = translate_domain(
    texto_dominio, HPDLOptions(parallel="angles"), problems=[texto_problema]
)
problema = translate_problem(texto_problema, texto_dominio, mapa)
plan = siadex_plan(salida_siadex, mapa)  # un HTNPlan; plan.text(), en el formato de las IPC
```

Y de HPDL a HDDL:

```python
from pddldomains.hpdl import translate_hpdl_domain, translate_hpdl_problem

hddl, mapa = translate_hpdl_domain(texto_hpdl, problems={"p01": texto_problema})
problema = translate_hpdl_problem(texto_problema, texto_hpdl, mapa, name="p01")
```
