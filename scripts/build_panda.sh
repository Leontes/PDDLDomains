#!/usr/bin/env bash
# Descarga y compila pandaPIparser (https://github.com/panda-planner-dev/pandaPIparser), el
# lector de HDDL del planificador PANDA. Su verificador es el que usaron las IPC de 2020 y 2023
# para validar los planes jerárquicos (HTN). Deja el ejecutable pandaPIparser en tools/bin/.
# Requisitos: git, make, g++ (con C++17), flex, bison y gengetopt; en Debian y Ubuntu:
#
#     sudo apt install flex bison gengetopt
#
# Uso: scripts/build_panda.sh [ref]   (ref: rama, tag o commit; por defecto, 88c0995, el último
#                                      de la rama master, de 2024)
set -euo pipefail

REF="${1:-88c0995}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/tools/pandaPIparser"
BIN="$ROOT/tools/bin"

missing=()
for tool in git make g++ flex bison gengetopt; do
    command -v "$tool" >/dev/null || missing+=("$tool")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "Faltan: ${missing[*]}. En Debian y Ubuntu: sudo apt install flex bison gengetopt" >&2
    exit 1
fi

if [ ! -d "$SRC/.git" ]; then
    git clone https://github.com/panda-planner-dev/pandaPIparser.git "$SRC"
fi
git -C "$SRC" fetch --quiet origin
git -C "$SRC" checkout --quiet "$REF"

make -C "$SRC" -j"$(nproc)"

mkdir -p "$BIN"
cp "$SRC/pandaPIparser" "$BIN/"
echo "pandaPIparser compilado en $BIN (commit $(git -C "$SRC" rev-parse --short HEAD))"
