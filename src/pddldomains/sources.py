"""Los ficheros originales de cada colección: compararlos con el catálogo y traer más problemas.

La sección ``[origin]`` de la ficha (``info.toml``) dice de dónde sale una colección:
repositorio, commit, ruta y los patrones de los nombres de los ficheros, donde ``{n}`` es el
número del problema y ``{nn}``, el mismo con dos cifras::

    [origin]
    repository = "https://github.com/potassco/pddl-instances"
    commit = "cf19edf"
    path = "ipc-2006/domains/trucks-time-constraints"
    domain = "domain.pddl"
    problems = "instances/instance-{n}.pddl"

El problema ``pNN.pddl`` del catálogo es el ``n = NN`` del origen; si el patrón del dominio
lleva ``{n}``, cada problema tiene su dominio (``domain-pNN.pddl``).

Cuando los nombres del origen no llevan un número que encaje (``1obs-1sat-1mod.hddl``…), el
patrón de los problemas tiene comodines (``problems = "*.hddl"``): los problemas del origen
son los ficheros que encajan (salvo los que encajan con el patrón del dominio), en orden
natural, y ``pNN`` es el NN-ésimo. Los patrones del dominio y de los planes pueden usar
entonces ``{stem}``, el nombre del problema de origen sin extensión
(``domain = "{stem}-domain.hddl"``).

Con ``convert``, cada problema del catálogo es la salida de un script de Python del origen
(relativo a ``path``) aplicado al fichero de origen: ``convert = "cnf2hddl.py"`` con
``problems = "cnfs/*.cnf"``.

Las colecciones jerárquicas usan la extensión ``.hddl`` (la del dominio de origen) en lugar
de ``.pddl``.

Los repositorios se clonan sin contenido (``--filter=blob:none``) en ``tools/fuentes/`` y
cada fichero se lee con ``git show <commit>:<ruta>``, que solo descarga lo que hace falta.

Comparar el catálogo con el origen (:func:`compare`) dice qué ficheros se han corregido; cada
diferencia tiene que estar documentada en las erratas de la ficha (su lista ``files``, que
admite comodines como ``p*.pddl``).
"""

import difflib
import fnmatch
import posixpath
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pddldomains.catalog import ROOT, CatalogError, Collection, natural_key
from pddldomains.i18n import _

#: Directorio de los clones de los repositorios de origen.
SOURCES_DIR = ROOT / "tools" / "fuentes"


class SourceError(Exception):
    """No se puede leer el origen de una colección."""


def problem_number(name: str) -> int | None:
    """El número de un problema por su nombre (``p07`` → 7); ``None`` si no lo tiene."""
    match = re.fullmatch(r"p(\d+)", name)
    return int(match.group(1)) if match else None


@dataclass(frozen=True)
class Origin:
    """La sección ``[origin]`` de una ficha."""

    repository: str
    commit: str
    path: str
    domain: str
    problems: str
    plans: str | None = None
    instances: int | None = None
    convert: str | None = None

    @staticmethod
    def from_info(info: dict[str, Any]) -> "Origin | None":
        """El origen de una ficha, o ``None`` si no tiene repositorio (una colección propia)."""
        origin = info.get("origin", {})
        if "repository" not in origin:
            return None
        return Origin(
            origin["repository"],
            origin["commit"],
            origin["path"],
            origin["domain"],
            origin["problems"],
            origin.get("plans"),
            origin.get("instances"),
            origin.get("convert"),
        )

    @property
    def per_problem_domain(self) -> bool:
        """Si cada problema tiene su propio dominio."""
        return "{n" in self.domain or "{stem}" in self.domain

    @property
    def listed(self) -> bool:
        """Si los problemas se eligen por comodines (por orden) y no por su número."""
        return any(c in self.problems for c in "*?[")

    @property
    def suffix(self) -> str:
        """La extensión de los ficheros en el catálogo: la del dominio (``.pddl`` o ``.hddl``)."""
        return ".hddl" if self.domain.endswith(".hddl") else ".pddl"

    def file(self, pattern: str, number: int | None, stem: str = "") -> str:
        """Ruta en el repositorio del fichero de ``pattern`` para el problema ``number`` (cuyo
        fichero de origen se llama ``stem``, sin extensión)."""
        if number is None:
            name = pattern
        else:
            name = pattern.format(n=number, nn=f"{number:02d}", stem=stem)
        return f"{self.path}/{name}" if self.path else name


def _repo_dir(url: str) -> Path:
    owner_repo = url.rstrip("/").removesuffix(".git").split("/")[-2:]
    return SOURCES_DIR / "__".join(owner_repo)


class SourceRepo:
    """Un repositorio de origen clonado sin contenido."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.dir = _repo_dir(url)

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["git", "-C", str(self.dir), *args], capture_output=True, check=check)

    def ensure(self, commit: str) -> None:
        """Clona el repositorio si hace falta y se asegura de tener el commit."""
        if not (self.dir / ".git").exists() and not (self.dir / "HEAD").exists():
            self.dir.parent.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(
                [
                    "git",
                    "clone",
                    "--quiet",
                    "--filter=blob:none",
                    "--no-checkout",
                    self.url,
                    str(self.dir),
                ],
                capture_output=True,
            )
            if result.returncode != 0:
                raise SourceError(
                    _(
                        "no se ha podido clonar {url}: {detail}",
                        url=self.url,
                        detail=result.stderr.decode().strip(),
                    )
                )
        if self._git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode != 0:
            self._git("fetch", "--quiet", "origin", check=False)
            if self._git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode != 0:
                raise SourceError(
                    _("{url} no tiene el commit {commit}", url=self.url, commit=commit)
                )

    def read(self, commit: str, path: str) -> bytes | None:
        """El contenido de ``path`` en ``commit``; ``None`` si no existe."""
        result = self._git("show", f"{commit}:{path}", check=False)
        return result.stdout if result.returncode == 0 else None

    def exists(self, commit: str, path: str) -> bool:
        """Si ``path`` existe en ``commit`` (sin descargar su contenido)."""
        return self._git("cat-file", "-e", f"{commit}:{path}", check=False).returncode == 0

    def files(self, commit: str, directory: str) -> list[str]:
        """Los ficheros (no los directorios) de ``directory`` en ``commit``, con su ruta."""
        result = self._git("ls-tree", commit, f"{directory}/" if directory else "", check=False)
        names = []
        for line in result.stdout.decode().splitlines():
            meta, _tab, name = line.partition("\t")
            if meta.split()[1:2] == ["blob"]:
                names.append(name)
        return names


class _Problems:
    """Los problemas del origen de una colección: el fichero de cada número."""

    def __init__(self, origin: Origin, repo: SourceRepo) -> None:
        self.origin = origin
        self.repo = repo
        self._listed: list[str] | None = None

    def listed(self) -> list[str]:
        """Los ficheros que encajan con el patrón de los problemas, en orden natural."""
        if self._listed is None:
            origin = self.origin
            directory = posixpath.join(origin.path, posixpath.dirname(origin.problems))
            pattern = posixpath.basename(origin.problems)
            domains = posixpath.basename(origin.domain).format(n="*", nn="*", stem="*")
            names = [
                name
                for name in self.repo.files(origin.commit, directory.rstrip("/"))
                if fnmatch.fnmatch(posixpath.basename(name), pattern)
                and not fnmatch.fnmatch(posixpath.basename(name), domains)
            ]
            self._listed = sorted(names, key=lambda n: natural_key(posixpath.basename(n)))
        return self._listed

    def problem(self, number: int) -> str | None:
        """La ruta del problema ``number`` en el origen (``None`` si no hay tantos)."""
        if not self.origin.listed:
            return self.origin.file(self.origin.problems, number)
        listed = self.listed()
        return listed[number - 1] if 1 <= number <= len(listed) else None

    def stem(self, number: int) -> str:
        problem = self.problem(number)
        return posixpath.splitext(posixpath.basename(problem))[0] if problem else ""

    def domain(self, number: int) -> str:
        return self.origin.file(self.origin.domain, number, self.stem(number))

    def plan(self, number: int) -> str | None:
        if not self.origin.plans:
            return None
        return self.origin.file(self.origin.plans, number, self.stem(number))

    def read_problem(self, number: int) -> bytes | None:
        """El problema ``number`` tal como queda en el catálogo (convertido si hace falta)."""
        path = self.problem(number)
        content = self.repo.read(self.origin.commit, path) if path else None
        if content is None or not self.origin.convert:
            return content
        return self._convert(path or "", content)

    def _convert(self, path: str, content: bytes) -> bytes:
        origin = self.origin
        script = self.repo.read(origin.commit, origin.file(origin.convert or "", None))
        if script is None:
            raise SourceError(_("no existe el conversor {path} en el origen", path=origin.convert))
        # Se ejecuta como en el origen: desde el directorio de la colección y con la ruta
        # relativa del fichero (``cnfs/x.cnf``), que algunos conversores copian en el problema.
        relative = posixpath.relpath(path, origin.path) if origin.path else path
        if relative.startswith("../"):
            relative = posixpath.basename(path)
        with tempfile.TemporaryDirectory() as directory:
            script_path = Path(directory) / posixpath.basename(origin.convert or "convert.py")
            input_path = Path(directory) / relative
            script_path.write_bytes(script)
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_bytes(content)
            result = subprocess.run(
                [sys.executable, "-I", script_path.name, relative],
                cwd=directory,
                capture_output=True,
                check=False,
            )
        if result.returncode != 0:
            raise SourceError(
                _(
                    "el conversor {script} ha fallado con {path}: {detail}",
                    script=origin.convert,
                    path=path,
                    detail=result.stderr.decode(errors="replace").strip()[-300:],
                )
            )
        return result.stdout


def origin_of(collection: Collection) -> Origin:
    """El origen de una colección; error si es propia."""
    origin = Origin.from_info(collection.info)
    if origin is None:
        raise CatalogError(
            _("'{collection}' no tiene repositorio de origen en su ficha", collection=collection.id)
        )
    return origin


def _open(origin: Origin) -> SourceRepo:
    repo = SourceRepo(origin.repository)
    repo.ensure(origin.commit)
    return repo


@dataclass(frozen=True)
class FileComparison:
    """Un fichero del catálogo frente a su original.

    Attributes:
        name: nombre en el catálogo (``domain.pddl``, ``p03.pddl``…).
        status: ``"same"`` (igual), ``"changed"`` (corregido) o ``"missing"`` (sin original).
        documented: si la diferencia está en las erratas de la ficha.
        diff: diferencias (original → catálogo) en formato unificado.
    """

    name: str
    status: str
    documented: bool = True
    diff: str = ""


def documented_files(collection: Collection) -> list[str]:
    """Los patrones de los ficheros corregidos según las erratas de la ficha."""
    return [f for errata in collection.info.get("errata", []) for f in errata.get("files", [])]


def _origin_files(
    collection: Collection, problems: _Problems
) -> list[tuple[str, Path, str, int | None]]:
    """Cada fichero del catálogo con su ruta en el origen: (nombre, ruta local, ruta de
    origen, número si es un problema)."""
    origin = problems.origin
    files: list[tuple[str, Path, str, int | None]] = []
    if not origin.per_problem_domain:
        domain = f"domain{origin.suffix}"
        files.append((domain, collection.path / domain, origin.file(origin.domain, None), None))
    for task in collection.tasks:
        number = problem_number(task.name)
        if number is None:
            continue
        remote = problems.problem(number) or ""
        if origin.per_problem_domain:
            files.append((task.domain.name, task.domain, problems.domain(number), None))
        files.append((task.problem.name, task.problem, remote, number))
        plan = problems.plan(number)
        if plan and task.plan is not None:
            files.append((task.plan.name, task.plan, plan, None))
    return files


def originals(collection: Collection) -> list[tuple[str, str, bytes | None]]:
    """Cada fichero del catálogo con su ruta en el origen y su contenido original (``None`` si
    no está en el origen)."""
    origin = origin_of(collection)
    problems = _Problems(origin, _open(origin))
    result = []
    for name, _local, remote, number in _origin_files(collection, problems):
        if number is not None:
            result.append((name, remote, problems.read_problem(number)))
        else:
            result.append((name, remote, problems.repo.read(origin.commit, remote)))
    return result


def compare(collection: Collection) -> list[FileComparison]:
    """Compara los ficheros de una colección con sus originales."""
    patterns = documented_files(collection)
    result = []
    for name, remote, original in originals(collection):
        local = collection.path / name
        if original is None:
            result.append(FileComparison(name, "missing", False))
            continue
        current = local.read_bytes()
        if current == original:
            result.append(FileComparison(name, "same"))
            continue
        documented = any(fnmatch.fnmatch(name, pattern) for pattern in patterns)
        diff = "".join(
            difflib.unified_diff(
                original.decode("utf-8", errors="replace").splitlines(keepends=True),
                current.decode("utf-8", errors="replace").splitlines(keepends=True),
                f"original/{remote}",
                f"catálogo/{collection.id}/{name}",
            )
        )
        result.append(FileComparison(name, "changed", documented, diff))
    return result


def available_problems(collection: Collection) -> list[int]:
    """Los números de los problemas del origen (hasta ``instances`` o el primero que falte)."""
    origin = origin_of(collection)
    repo = _open(origin)
    if origin.listed:
        return list(range(1, len(_Problems(origin, repo).listed()) + 1))
    limit = origin.instances or 999
    numbers = []
    for number in range(1, limit + 1):
        if not repo.exists(origin.commit, origin.file(origin.problems, number)):
            if origin.instances is None:
                break
            continue
        numbers.append(number)
    return numbers


def fetch_problems(
    collection: Collection, numbers: list[int], *, overwrite: bool = False
) -> list[Path]:
    """Copia del origen los problemas ``numbers`` (con su dominio y su plan, si los hay).

    Los ficheros se copian sin modificar: si necesitan erratas, hay que corregirlas y
    documentarlas a mano (``pddldomains lint`` las encuentra). Devuelve los ficheros escritos.
    """
    origin = origin_of(collection)
    repo = _open(origin)
    problems = _Problems(origin, repo)
    written = []

    def copy(remote: str, local: Path, required: bool = True, number: int | None = None) -> None:
        if local.exists() and not overwrite:
            return
        if number is not None:
            content = problems.read_problem(number)
        else:
            content = repo.read(origin.commit, remote)
        if content is None:
            if required:
                raise SourceError(
                    _(
                        "no existe {path} en {repository}@{commit}",
                        path=remote,
                        repository=origin.repository,
                        commit=origin.commit,
                    )
                )
            return
        local.write_bytes(content)
        written.append(local)

    suffix = origin.suffix
    if not origin.per_problem_domain:
        copy(origin.file(origin.domain, None), collection.path / f"domain{suffix}")
    for number in numbers:
        name = f"p{number:02d}"
        remote = problems.problem(number)
        if remote is None:
            raise SourceError(
                _(
                    "el origen de {collection} no tiene el problema {number}",
                    collection=collection.id,
                    number=number,
                )
            )
        if origin.per_problem_domain:
            copy(problems.domain(number), collection.path / f"domain-{name}{suffix}")
        copy(remote, collection.path / f"{name}{suffix}", number=number)
        plan = problems.plan(number)
        if plan:
            copy(plan, collection.path / f"{name}.plan", required=False)
    return written
