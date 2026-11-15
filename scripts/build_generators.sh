#!/usr/bin/env bash
# Descarga y compila los generadores externos de problemas en tools/:
#
# * tools/pddl-generators: https://github.com/AI-Planning/pddl-generators (los de la IPC y la
#   colección de Hoffmann), commit fijo. Solo se compilan los que usa pddldomains.
# * tools/ipc2023/<dominio>: los generadores de los dominios de la IPC 2023 clásica
#   (https://github.com/ipc2023-classical/domain-<dominio>), también con commit fijo.
#
# * tools/ipc2023-htn: https://github.com/ipc2023-htn/ipc2023-domains (las IPC de HTN de 2020
#   y 2023), commit fijo, para los generadores HTN que no se pueden portar a Python sin cambiar
#   la licencia del repositorio: Blocksworld (GTOHP y HPDDL), Factories-simple, Lamps,
#   Colouring y Transport de orden parcial. Se compilan en tools/ipc2023-htn/build/ con
#   órdenes explícitas (el repositorio trae ejecutables ya compilados, que no se usan).
#
# Requisitos: git, make, g++, gcc, cmake, python3 y, para Transport (HTN), un JDK (javac y
# java; sin él, se salta). (El de parking, el único de Perl, y los demás de las IPC de HTN
# están portados a Python en src/pddldomains/generators/ y no necesitan nada.)
#
# Uso: scripts/build_generators.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOOLS="$ROOT/tools"
mkdir -p "$TOOLS"

# Clona (o actualiza) un repositorio en un commit fijo.
checkout() {
    local url="$1" dir="$2" ref="$3"
    if [ ! -d "$dir/.git" ]; then
        git clone --quiet "$url" "$dir"
    fi
    if ! git -C "$dir" cat-file -e "$ref^{commit}" 2>/dev/null; then
        git -C "$dir" fetch --quiet origin
    fi
    git -C "$dir" checkout --quiet "$ref"
}

PDDL_GENERATORS_REF="e6277fb"
checkout https://github.com/AI-Planning/pddl-generators.git "$TOOLS/pddl-generators" "$PDDL_GENERATORS_REF"
# Solo se compilan los de C/C++ que usa pddldomains; barman, elevators, floortile,
# scanalyzer, transport y woodworking son scripts de Python y no necesitan nada.
for generator in blocksworld driverlog gripper nomystery visitall zenotravel; do
    echo "== pddl-generators/$generator"
    make -C "$TOOLS/pddl-generators/$generator" > /dev/null
done

declare -A IPC2023=(
    [folding]=461be00
    [labyrinth]=822a999
    [recharging-robots]=49ecb85
    [ricochet-robots]=ebf3050
    [rubiks-cube]=fecf8e3
    [slitherlink]=65fd96b
)
for domain in "${!IPC2023[@]}"; do
    echo "== ipc2023/$domain"
    checkout "https://github.com/ipc2023-classical/domain-$domain.git" "$TOOLS/ipc2023/$domain" "${IPC2023[$domain]}"
done
IPC_HTN_REF="46a5665"
HTN="$TOOLS/ipc2023-htn"
checkout https://github.com/ipc2023-htn/ipc2023-domains.git "$HTN" "$IPC_HTN_REF"
BUILD="$HTN/build"
mkdir -p "$BUILD"
echo "== ipc2023-htn: bwstates y traductores de Blocksworld"
BW="$HTN/total-order/Blocksworld-GTOHP/other"
# bwstates.c es C de K&R (main sin tipo): -std=gnu89 para que lo acepten los gcc recientes.
gcc -O2 -w -std=gnu89 -DSZ=1000 -o "$BUILD/bwstates" "$BW/bwstates.1/bwstates.c" -lm
gcc -O2 -w -o "$BUILD/2pddl-gtohp" "$BW/3ops/2pddl/2pddl.c" -lm
gcc -O2 -w -o "$BUILD/2pddl-hpddl" "$HTN/total-order/Blocksworld-HPDDL/other/4ops/2pddl/2pddl.c" -lm
echo "== ipc2023-htn: Lamps y Colouring"
g++ -O2 -std=c++17 -o "$BUILD/lamps" "$HTN/total-order/Lamps/other/generators/generator.cpp"
g++ -O2 -std=c++17 -o "$BUILD/colouring" "$HTN/partial-order/Colouring/generators/generator.cpp"
if command -v javac >/dev/null; then
    echo "== ipc2023-htn: Transport (orden parcial)"
    mkdir -p "$BUILD/transport"
    # El original crea arrays de tipos genéricos (new HashSet[n]), y javac avisa siempre de
    # que "uses unchecked or unsafe operations" (-nowarn no lo quita). Es inofensivo:
    # -XDsuppressNotes lo calla (javac ignora las -XD que no conoce).
    javac -nowarn -XDsuppressNotes -d "$BUILD/transport" "$HTN/partial-order/Transport/other/"*.java
else
    echo "== ipc2023-htn: sin javac, no se compila Transport (orden parcial)" >&2
fi
echo "Generadores en $TOOLS (pddl-generators $PDDL_GENERATORS_REF, ipc2023-htn $IPC_HTN_REF)"
