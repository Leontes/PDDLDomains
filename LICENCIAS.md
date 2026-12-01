# Licencias

[English](LICENSES.md) · **Español**

El código de este repositorio (el paquete `pddldomains`, los tests y los scripts), la
documentación, las fichas de las colecciones (`info.toml`), el índice, las definiciones de
datasets y los dominios propios (`dominios/propios/`) se distribuyen con la
[licencia MIT](LICENSE).

## Dominios y problemas de terceros

Los ficheros PDDL de `dominios/` (salvo los de `dominios/propios/`) son de sus autores, y la
licencia MIT **no** se aplica a ellos. Se redistribuyen para investigación, como es habitual
en la comunidad de planificación automática, citando su origen: la ficha (`info.toml`) de
cada colección dice de qué repositorio y commit sale, quiénes son sus autores cuando se
conocen y qué erratas se le han corregido.

| Colecciones | Fuente | Licencia |
|-------------|--------|----------|
| `ipc-1998` … `ipc-2011` | archivo de la IPC en [potassco/pddl-instances](https://github.com/potassco/pddl-instances) | no declarada |
| `ipc-2023-classical/folding`, `labyrinth`, `recharging-robots`, `rubiks-cube` | [ipc2023-classical](https://github.com/ipc2023-classical) | dominio público, por declaración de sus autores |
| `ipc-2023-classical/ricochet-robots`, `slitherlink` | [ipc2023-classical](https://github.com/ipc2023-classical) | no declarada |
| `ipc-2023-numeric` | [ipc2023-numeric/ipc2023-dataset](https://github.com/ipc2023-numeric/ipc2023-dataset) | no declarada |
| `smtplan` | [KCL-Planning/SMTPlan](https://github.com/KCL-Planning/SMTPlan) | no declarada |
| `ipc-2020-htn-total-order/assembly-hierarchical`, `factories-simple`; `ipc-2023-htn-total-order/lamps`; `ipc-2023-htn-partial-order/colouring` | [IPC 2020](https://github.com/panda-planner-dev/ipc2020-domains) y [IPC 2023](https://github.com/ipc2023-htn/ipc2023-domains) (HTN) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): sin uso comercial, y las modificaciones (las erratas corregidas) con la misma licencia |
| `ipc-2020-htn-total-order/snake`, `ipc-2023-htn-total-order/snake` | (las mismas) | MIT |
| el resto de `ipc-2020-htn-*` e `ipc-2023-htn-*` | (las mismas) | no declarada |
| `hddl-2.1` | [pellierd/HDDL2.1](https://github.com/pellierd/HDDL2.1) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

Las correcciones de erratas de esos ficheros siguen las condiciones del original. Si eres
autor de alguno de ellos y prefieres que no se redistribuya aquí, abre una incidencia y se
retirará.

## Generador de parking

`src/pddldomains/generators/parking.py` es una traducción a Python de
`parking/parking-generator.pl`, de [AI-Planning/pddl-generators](https://github.com/AI-Planning/pddl-generators)
(commit `e6277fb`), la colección de generadores reunida por Jendrik Seipp, Álvaro Torralba y
Jörg Hoffmann a partir de la colección de dominios de FF de Jörg Hoffmann. Ese repositorio no
declara licencia; la traducción se incluye con esta atribución y se retiraría si sus autores lo
pidieran. Los ficheros de `tests/datos/parking/` son salidas del original, que los tests usan
para comprobar que la traducción da los mismos problemas.

Si usas los generadores en una publicación, cita la colección original:

```bibtex
@Misc{seipp-et-al-zenodo2022,
  author =       "Jendrik Seipp and {\'A}lvaro Torralba and J{\"o}rg Hoffmann",
  title =        "{PDDL} Generators",
  publisher =    "Zenodo",
  year =         "2022",
  howpublished = "\url{https://doi.org/10.5281/zenodo.6382173}"
}
```

## Generadores de las IPC de HTN

Los módulos de `src/pddldomains/generators/htn/` son traducciones a Python de los generadores
de las IPC de HTN de 2020 ([panda-planner-dev/ipc2020-domains](https://github.com/panda-planner-dev/ipc2020-domains),
commit `9e31324`) y 2023 ([ipc2023-htn/ipc2023-domains](https://github.com/ipc2023-htn/ipc2023-domains),
commit `46a5665`), cada uno con la atribución de sus autores en su cabecera:

| Módulo | Original | Licencia |
|--------|----------|----------|
| `snake.py` | `pbgenerator.rb` y `generate_combinatorial_problem.py`, de Mauricio Cecilio Magnaguagno | MIT |
| `barman.py`, `childsnack.py`, `depots.py`, `minecraft.py`, `rover.py`, `sharpsat.py`, `ultralight.py`, `woodworking.py` | los generadores de Barman-BDI, Childsnack, Depots, Minecraft-Player, Rover-GTOHP, SharpSAT, Ultralight-Cockpit y Woodworking | no declarada |

Como con el de parking, las traducciones de generadores sin licencia declarada se incluyen con
esta atribución y se retirarían si sus autores lo pidieran. Los ficheros de
`tests/datos/htn/` son salidas de los originales, que los tests usan para comprobar las
traducciones.

Los demás generadores de esas IPC no se han traducido, porque su licencia no lo permite sin
cambiar la del repositorio: Transport de orden parcial (GPLv3), Factories-simple, Lamps y
Colouring (CC BY-NC-SA 4.0) y los traductores de Blocksworld (de la Universidad de Friburgo,
solo para uso no comercial). `scripts/build_generators.sh` los descarga y compila en `tools/`
y `pddldomains generate` los ejecuta desde allí.

## Herramientas que se descargan aparte

`scripts/build_val.sh`, `scripts/build_panda.sh` y `scripts/build_generators.sh` descargan y
compilan en `tools/`, que no forma parte del repositorio, [VAL](https://github.com/KCL-Planning/VAL)
(BSD-3-Clause), [pandaPIparser](https://github.com/panda-planner-dev/pandaPIparser)
(BSD-3-Clause), pddl-generators, los generadores de los dominios de la IPC 2023 y los de las IPC
de HTN que no están traducidos, cada uno con sus propias condiciones.

`scripts/build_siadex.sh` clona y compila en `tools/HPDL-Planner` el planificador
[SIADEX](https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner) (HPDL-Planner), que no
tiene licencia: no se copia nada suyo en este repositorio ni se distribuye con él. Los
traductores entre HDDL y HPDL, el lector de HPDL y el conversor de sus planes están escritos a
partir de su comportamiento observado (los ficheros que lee y la salida que escribe) y de la
sintaxis de HPDL (su manual y su gramática), sin copiar nada de su código.
