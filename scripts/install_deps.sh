#!/usr/bin/env bash
# Instala las dependencias del sistema de las herramientas externas de pddldomains y, con
# --build, las descarga y compila en tools/:
#
# * VAL (scripts/build_val.sh): git, cmake, g++, make;
# * los generadores externos (scripts/build_generators.sh): gcc, g++, make, cmake, python3 y,
#   para Transport (HTN), un JDK (javac y java);
# * pandaPIparser (scripts/build_panda.sh): flex, bison y gengetopt, además de g++ y make.
#
# Solo instala lo que falta (mira si están las órdenes), con el gestor de paquetes del
# sistema: apt-get (Debian, Ubuntu), dnf (Fedora), pacman (Arch) o brew (macOS). Necesita
# sudo, salvo con brew. Probado en Ubuntu 24.04 (también bajo WSL2).
#
# Uso: scripts/install_deps.sh [--build] [--dry-run] [--no-java]
#   --build     después, compila VAL, los generadores externos y pandaPIparser
#   --dry-run   solo dice qué instalaría y qué compilaría
#   --no-java   no instala el JDK (Transport de orden parcial no estará disponible)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD=0
DRY=0
JAVA=1
for argument in "$@"; do
    case "$argument" in
        --build) BUILD=1 ;;
        --dry-run) DRY=1 ;;
        --no-java) JAVA=0 ;;
        -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Opción desconocida: $argument (ver --help)" >&2; exit 2 ;;
    esac
done

if command -v apt-get >/dev/null; then
    MANAGER=apt-get
elif command -v dnf >/dev/null; then
    MANAGER=dnf
elif command -v pacman >/dev/null; then
    MANAGER=pacman
elif command -v brew >/dev/null; then
    MANAGER=brew
else
    MANAGER=""
fi

# El paquete que da cada orden, según el gestor.
package() {
    local tool="$1"
    case "$MANAGER:$tool" in
        *:git|*:make|*:cmake|*:flex|*:bison|*:gengetopt) echo "$tool" ;;
        apt-get:gcc|dnf:gcc|pacman:gcc) echo gcc ;;
        apt-get:g++) echo g++ ;;
        dnf:g++) echo gcc-c++ ;;
        pacman:g++) echo gcc ;;
        brew:gcc|brew:g++) echo "" ;;  # los da Xcode (xcode-select --install)
        apt-get:python3|dnf:python3|brew:python3) echo python3 ;;
        pacman:python3) echo python ;;
        apt-get:javac) echo default-jdk-headless ;;
        dnf:javac) echo java-latest-openjdk-devel ;;
        pacman:javac) echo jdk-openjdk ;;
        brew:javac) echo openjdk ;;
    esac
}

TOOLS=(git make cmake gcc g++ python3 flex bison gengetopt)
if [ "$JAVA" = 1 ]; then
    TOOLS+=(javac)
fi
missing=()
for tool in "${TOOLS[@]}"; do
    command -v "$tool" >/dev/null || missing+=("$tool")
done

if [ ${#missing[@]} -eq 0 ]; then
    echo "Están todas las dependencias: ${TOOLS[*]}"
else
    if [ -z "$MANAGER" ]; then
        echo "Faltan: ${missing[*]}, y no se reconoce el gestor de paquetes: instálelas a mano." >&2
        exit 1
    fi
    packages=()
    for tool in "${missing[@]}"; do
        name="$(package "$tool")"
        if [ -n "$name" ] && [[ " ${packages[*]} " != *" $name "* ]]; then
            packages+=("$name")
        fi
    done
    case "$MANAGER" in
        apt-get) command=(sudo apt-get install -y "${packages[@]}") ;;
        dnf) command=(sudo dnf install -y "${packages[@]}") ;;
        pacman) command=(sudo pacman -S --needed --noconfirm "${packages[@]}") ;;
        brew) command=(brew install "${packages[@]}") ;;
    esac
    echo "Faltan: ${missing[*]}"
    if [ ${#packages[@]} -eq 0 ]; then
        echo "Instale las herramientas de Xcode: xcode-select --install" >&2
        exit 1
    fi
    echo "+ ${command[*]}"
    if [ "$DRY" = 0 ]; then
        if [ "$MANAGER" = apt-get ]; then
            sudo apt-get update
        fi
        "${command[@]}"
    fi
fi

if [ "$BUILD" = 1 ]; then
    for script in build_val.sh build_generators.sh build_panda.sh; do
        echo "+ scripts/$script"
        if [ "$DRY" = 0 ]; then
            "$ROOT/scripts/$script"
        fi
    done
    if [ "$DRY" = 0 ]; then
        "$ROOT/.venv/bin/pddldomains" tools 2>/dev/null || pddldomains tools || true
    fi
fi
