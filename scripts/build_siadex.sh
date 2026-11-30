#!/usr/bin/env bash
# Descarga y compila SIADEX, el planificador HTN de HPDL (HPDL-Planner,
# https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner), y deja en tools/bin/siadex un
# envoltorio que lo ejecuta. SIADEX necesita Python 2.7, que las distribuciones actuales ya no
# traen, así que se compila y se ejecuta en un contenedor Docker con Ubuntu 20.04 (la imagen
# pddldomains-siadex). SIADEX no tiene licencia: se clona en tools/HPDL-Planner y nunca se
# distribuye.
#
# Requisitos: git y Docker (el usuario tiene que poder ejecutar docker sin sudo).
#
# Uso: scripts/build_siadex.sh [ref]   (ref: rama, tag o commit; por defecto, 1d61e4b, el
#                                       probado con el traductor)
#
# El envoltorio:
#
#     tools/bin/siadex [--time S] [--memory MB] [--depth_limit N | --no-depth-limit]
#                      -d DOMINIO.hpdl -p PROBLEMA.hpdl [opciones de SIADEX]
#
# ejecuta el planificador siempre con -t (la traza de la descomposición, que lee
# `pddldomains translate plan --from siadex`), con un límite de tiempo (60 s por defecto), de
# memoria virtual (2048 MB) y de profundidad (2000). No admite -x (da un fallo de segmentación)
# ni -o (escribiría dentro del contenedor): el plan sale por la salida estándar.
set -euo pipefail

REF="${1:-1d61e4b}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/tools/HPDL-Planner"
BIN="$ROOT/tools/bin"
IMAGE=pddldomains-siadex

missing=()
for tool in git docker; do
    command -v "$tool" >/dev/null || missing+=("$tool")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "Faltan: ${missing[*]}. SIADEX se compila y se ejecuta en Docker." >&2
    exit 1
fi
if ! docker info >/dev/null 2>&1; then
    echo "Docker no responde: ¿está arrancado y puede usarlo este usuario sin sudo?" >&2
    exit 1
fi

docker build --quiet --tag "$IMAGE" - >/dev/null <<'EOF'
# Entorno para compilar y ejecutar SIADEX (HPDL-Planner), que necesita Python 2.7.
FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake flex bison libfl-dev libreadline-dev libncurses-dev \
        python2.7-dev python-dev-is-python2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
EOF

if [ ! -d "$SRC/.git" ]; then
    git clone https://github.com/UGR-IntelligentSystemsGroup/HPDL-Planner.git "$SRC"
fi
git -C "$SRC" fetch --quiet origin
git -C "$SRC" checkout --quiet --force "$REF"
# El enlazado de CMakeLists.txt pega ${EXTRALIBS} (-ll) y ${PYTHON_EXTRA_LIBS} (-lpython2.7)
# sin espacio entre ellos, y el enlazador no encuentra «-ll-lpython2.7».
sed -i 's/\${EXTRALIBS}\${PYTHON_EXTRA_LIBS}/${EXTRALIBS} ${PYTHON_EXTRA_LIBS}/' "$SRC/CMakeLists.txt"

docker run --rm --user "$(id -u):$(id -g)" -v "$SRC":/work "$IMAGE" \
    bash -c 'cmake . > cmake.log 2>&1 && make -j"$(nproc)" > make.log 2>&1' \
    || { echo "La compilación falló: ver $SRC/cmake.log y $SRC/make.log" >&2; exit 1; }

mkdir -p "$BIN"
cat > "$BIN/siadex" <<EOF
#!/usr/bin/env bash
# Generado por scripts/build_siadex.sh: ejecuta SIADEX (HPDL-Planner, $(git -C "$SRC" rev-parse --short HEAD)) en Docker.
#
# Uso: siadex [--time S] [--memory MB] [--depth_limit N | --no-depth-limit]
#             -d DOMINIO.hpdl -p PROBLEMA.hpdl [opciones de SIADEX]
#
# Siempre con -t. Sale con 124 si se acaba el tiempo y con 2 si los argumentos no son válidos.
set -euo pipefail
IMAGE=$IMAGE
PLANNER="$SRC"
EOF
cat >> "$BIN/siadex" <<'EOF'
usage() { sed -n '4,7p' "$0" | sed 's/^# \{0,1\}//'; }
time=60 memory=2048 depth=2000 domain="" problem="" rest=()
while [ $# -gt 0 ]; do
    case "$1" in
        --time|--memory|--depth_limit|-d|--domain_file|-p|--problem_file)
            [ $# -ge 2 ] || { echo "siadex: falta el valor de $1" >&2; exit 2; }
            case "$1" in
                --time) time="$2" ;;
                --memory) memory="$2" ;;
                --depth_limit) depth="$2" ;;
                -d|--domain_file) domain="$2" ;;
                -p|--problem_file) problem="$2" ;;
            esac
            shift 2 ;;
        --no-depth-limit) depth=""; shift ;;
        -t) shift ;;
        -x|--xml_file) echo "siadex: -x no está permitido (SIADEX da un fallo de segmentación)" >&2; exit 2 ;;
        -o|--output_file) echo "siadex: -o no está permitido: el plan sale por la salida estándar" >&2; exit 2 ;;
        -h|--help) usage; exit 0 ;;
        *) rest+=("$1"); shift ;;
    esac
done
if [ -z "$domain" ] || [ -z "$problem" ]; then
    usage >&2
    exit 2
fi
for file in "$domain" "$problem"; do
    [ -f "$file" ] || { echo "siadex: no existe $file" >&2; exit 2; }
done
[[ "$memory" =~ ^[0-9]+$ ]] || { echo "siadex: --memory tiene que ser un número de MB" >&2; exit 2; }
command -v docker >/dev/null || { echo "siadex: necesita Docker" >&2; exit 2; }
domain="$(realpath "$domain")"
problem="$(realpath "$problem")"
options=(-t)
[ -z "$depth" ] || options+=(--depth_limit "$depth")
# El contenedor tiene algo más de memoria que el ulimit, para que SIADEX se quede sin memoria
# (bad_alloc) antes de que Docker lo mate.
exec docker run --rm --init --network none --memory "$((memory + 512))m" \
    --user "$(id -u):$(id -g)" \
    -v "$PLANNER":/siadex:ro \
    -v "$(dirname "$domain")":/in/domain:ro \
    -v "$(dirname "$problem")":/in/problem:ro \
    "$IMAGE" bash -c 'ulimit -v "$1"; exec timeout "$2" /siadex/planner "${@:3}"' siadex \
    "$((memory * 1024))" "$time" "${options[@]}" \
    -d "/in/domain/$(basename "$domain")" -p "/in/problem/$(basename "$problem")" ${rest[@]+"${rest[@]}"}
EOF
chmod +x "$BIN/siadex"
echo "SIADEX compilado en $SRC (commit $(git -C "$SRC" rev-parse --short HEAD)); envoltorio en $BIN/siadex"
