from __future__ import annotations

import ast
import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

GENERIC_TOP_LEVEL_MODULES = (
    "_operation.py",
    "_storage.py",
    "_strategy_evidence.py",
    "checkpoints.py",
    "components.py",
    "contextual.py",
    "epistemics.py",
    "errors.py",
    "evaluation.py",
    "evaluators.py",
    "experiments.py",
    "hypotheses.py",
    "identity.py",
    "kernel.py",
    "knowledge.py",
    "longitudinal.py",
    "models.py",
    "objectives.py",
    "portfolios.py",
    "ports.py",
    "programs.py",
    "records.py",
    "recursion.py",
    "reviews.py",
    "selections.py",
    "selector_policies.py",
    "sqlite_knowledge.py",
    "sqlite_schema.py",
    "sqlite_support.py",
    "strategy_memory.py",
    "targets.py",
)
GENERIC_PACKAGES = (
    "application",
    "capabilities",
    "comparison",
    "discovery",
    "distributed",
    "exchange",
    "experimental",
    "governance",
    "improvement",
    "intake",
    "intent",
    "interventions",
    "investigation",
    "lifecycle",
    "projections",
    "protocol",
    "reasoning",
    "representations",
    "resources",
    "rsi",
    "runtime",
    "search",
    "service",
    "sessions",
    "symbolic",
    "validation",
)
# Concrete composition joins the public facade and its local stores. Keep
# algorithms in these same packages under the full domain-neutrality audit.
COMPOSITION_FILES = frozenset(
    {
        "discovery/_worker.py",
        "discovery/bindings.py",
        "discovery/client.py",
        "discovery/consumer.py",
        "discovery/handoff.py",
        "discovery/isolation.py",
        "discovery/onboarding.py",
        "discovery/project.py",
        "exchange/__main__.py",
        "exchange/api.py",
        "exchange/bridge.py",
        "exchange/client.py",
        "exchange/demo.py",
        "lifecycle/__init__.py",
        "lifecycle/controller.py",
        "representations/__init__.py",
        "representations/learning.py",
        "service/autonomous.py",
        "service/discovery.py",
        "sessions/controller.py",
        "sessions/publication.py",
        "sessions/studies.py",
    }
)
FORBIDDEN_ADAPTER_IMPORTS = (
    "ctypes",
    "dulwich",
    "git",
    "gitpython",
    "librsi.autonomous",
    "librsi.cli",
    "librsi.conformance",
    "librsi.discovery._worker",
    "librsi.discovery.bindings",
    "librsi.discovery.isolation",
    "librsi.discovery.onboarding",
    "librsi.discovery.project",
    "librsi.discovery.consumer",
    "librsi.discovery.handoff",
    "librsi.discovery.client",
    "librsi.exchange.__main__",
    "librsi.exchange.api",
    "librsi.exchange.bridge",
    "librsi.exchange.client",
    "librsi.exchange.demo",
    "librsi.expert",
    "librsi.facade",
    "librsi.http",
    "librsi.lifecycle.controller",
    "librsi.local",
    "librsi.mcp",
    "librsi.providers",
    "librsi.representations.learning",
    "pygit2",
    "socket",
    "subprocess",
)
SOFTWARE_TARGET_KINDS = {
    "git-repository",
    "repository",
    "software-repository",
    "source-tree",
    "worktree",
}


@dataclass(frozen=True, order=True)
class DomainLeak:
    module: str
    line: int
    detail: str


@dataclass(frozen=True)
class DomainAudit:
    paths: tuple[str, ...]
    source_root: str
    leaks: tuple[DomainLeak, ...]


def _module_name(path: Path, source_root: Path) -> str:
    relative = path.relative_to(source_root).with_suffix("")
    return ".".join(relative.parts)


def _resolve_import(module_name: str, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    package = module_name.split(".")[:-1]
    keep = len(package) - (node.level - 1)
    prefix = package[: max(0, keep)]
    suffix = [] if node.module is None else node.module.split(".")
    return ".".join((*prefix, *suffix))


def _forbidden_import(name: str, module_name: str) -> bool:
    # Public packages can expose the listed adapters. Generic owners cannot
    # reach those adapters through either their modules or the public aliases.
    if module_name == "librsi.exchange.__init__" and name in {
        "librsi.exchange.client",
        "librsi.exchange.client.Client",
        "librsi.exchange.bridge",
        "librsi.exchange.bridge.Observation",
        "librsi.exchange.bridge.Recipient",
        "librsi.exchange.bridge.Selection",
        "librsi.exchange.bridge.shortlist",
    }:
        return False
    if name.lower() in {
        "librsi.exchange.*",
        "librsi.exchange.client",
        "librsi.exchange.observation",
        "librsi.exchange.recipient",
        "librsi.exchange.selection",
        "librsi.exchange.shortlist",
    }:
        return True
    if module_name == "librsi.discovery.__init__" and name in {
        "librsi.discovery.client",
        "librsi.discovery.client.Discovery",
    }:
        return False
    if name.lower() == "librsi.discovery.discoveryclient":
        return True
    # Only the public service boundary wires a registered discovery host.
    if module_name not in {"librsi.service.facade", "librsi.service.__init__"} and (
        name.lower() in {"librsi.service.discovery", "librsi.service.registereddiscovery"}
        or name.startswith("librsi.service.discovery.")
    ):
        return True
    return any(
        name == prefix or name.startswith(f"{prefix}.") for prefix in FORBIDDEN_ADAPTER_IMPORTS
    )


def _identifier_words(name: str) -> tuple[str, ...]:
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    separated = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", separated)
    return tuple(item for item in re.split(r"[^a-z0-9]+", separated.lower()) if item)


def _software_identifier(name: str) -> bool:
    words = _identifier_words(name)
    tokens = set(words)
    return bool(
        tokens & {"git", "github", "patch", "repo", "repository", "worktree"}
        or ({"build", "command"} <= tokens)
        or ("commit" in tokens and bool(tokens & {"hash", "id", "ref", "root", "sha"}))
        or ({"pull", "request"} <= tokens)
        or {"source", "tree"} <= tokens
        or {"software", "repository"} <= tokens
    )


def audit_source(source: str, *, module_name: str) -> tuple[DomainLeak, ...]:
    tree = ast.parse(source, filename=module_name)
    leaks: set[DomainLeak] = set()
    docstrings: set[int] = set()
    owners = (
        tree,
        *(
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        ),
    )
    for owner in owners:
        if (
            owner.body
            and isinstance(owner.body[0], ast.Expr)
            and isinstance(owner.body[0].value, ast.Constant)
            and isinstance(owner.body[0].value.value, str)
        ):
            docstrings.add(id(owner.body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "librsi":
                    leaks.add(
                        DomainLeak(
                            module_name,
                            node.lineno,
                            "forbidden package aggregation import: librsi",
                        )
                    )
                elif _forbidden_import(alias.name, module_name):
                    leaks.add(
                        DomainLeak(
                            module_name,
                            node.lineno,
                            f"forbidden adapter import: {alias.name}",
                        )
                    )
                elif _software_identifier(alias.name):
                    leaks.add(
                        DomainLeak(
                            module_name,
                            node.lineno,
                            f"software-specific dependency import: {alias.name}",
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            imported = _resolve_import(module_name, node)
            if imported == "librsi":
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        "forbidden package aggregation import: librsi",
                    )
                )
            candidates = (imported, *(f"{imported}.{alias.name}" for alias in node.names))
            for candidate in candidates:
                if _forbidden_import(candidate, module_name):
                    leaks.add(
                        DomainLeak(
                            module_name,
                            node.lineno,
                            f"forbidden adapter import: {candidate}",
                        )
                    )
                elif _software_identifier(candidate):
                    leaks.add(
                        DomainLeak(
                            module_name,
                            node.lineno,
                            f"software-specific dependency import: {candidate}",
                        )
                    )
        elif isinstance(node, (ast.Name, ast.Attribute, ast.arg, ast.keyword)):
            name = (
                node.id
                if isinstance(node, ast.Name)
                else node.attr
                if isinstance(node, ast.Attribute)
                else node.arg
            )
            if name is None:
                continue
            if _software_identifier(name):
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        f"software-specific generic identifier: {name}",
                    )
                )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings:
                continue
            value = node.value.lower()
            if value in SOFTWARE_TARGET_KINDS:
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        f"software-only target branch: {value}",
                    )
                )
            elif value == "librsi":
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        "forbidden dynamic package aggregation import: librsi",
                    )
                )
            elif _forbidden_import(value, module_name):
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        f"forbidden dynamic adapter import: {value}",
                    )
                )
            elif _software_identifier(node.value):
                leaks.add(
                    DomainLeak(
                        module_name,
                        node.lineno,
                        f"software-specific generic string: {node.value}",
                    )
                )
        elif isinstance(node, ast.Dict):
            for key in node.keys:
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and _software_identifier(key.value)
                ):
                    leaks.add(
                        DomainLeak(
                            module_name,
                            key.lineno,
                            f"software-specific generic field: {key.value}",
                        )
                    )
    return tuple(sorted(leaks))


def generic_source_paths(source_root: Path) -> tuple[Path, ...]:
    librsi_root = source_root / "librsi"
    paths = [librsi_root / name for name in GENERIC_TOP_LEVEL_MODULES]
    for package in GENERIC_PACKAGES:
        paths.extend(
            path
            for path in (librsi_root / package).rglob("*.py")
            if path.relative_to(librsi_root).as_posix() not in COMPOSITION_FILES
        )
    return tuple(sorted(set(paths)))


def recorded_sources(manifest: Path) -> dict[str, str]:
    """Reconstruct the generic roster from one historical source manifest."""
    entries = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        fingerprint, path = line.split("  ", 1)
        if not path.startswith("src/librsi/") or not path.endswith(".py"):
            continue
        relative = path.removeprefix("src/librsi/")
        if relative in GENERIC_TOP_LEVEL_MODULES or (
            relative.partition("/")[0] in GENERIC_PACKAGES and relative not in COMPOSITION_FILES
        ):
            entries[path.removeprefix("src/")] = fingerprint
    return entries


def source_digest(entries: Mapping[str, str]) -> str:
    rows = (f"{name}\0{entries[name]}" for name in sorted(entries))
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def audit_generic_tree(source_root: Path) -> DomainAudit:
    paths = generic_source_paths(source_root)
    missing = tuple(path for path in paths if not path.is_file())
    if missing:
        raise FileNotFoundError(f"generic source audit paths are missing: {missing}")
    leaks: list[DomainLeak] = []
    source_entries = {}
    for path in paths:
        source = path.read_text(encoding="utf-8")
        relative = path.relative_to(source_root).as_posix()
        source_entries[relative] = hashlib.sha256(source.encode()).hexdigest()
        leaks.extend(audit_source(source, module_name=_module_name(path, source_root)))
    return DomainAudit(
        paths=tuple(path.relative_to(source_root).as_posix() for path in paths),
        source_root=source_digest(source_entries),
        leaks=tuple(sorted(leaks)),
    )


if __name__ == "__main__":
    # Report the candidate digest for review. Never overwrite the accepted pin.
    result = audit_generic_tree(Path(__file__).resolve().parents[1] / "src")
    print(f"{len(result.paths)} modules, SHA-256 {result.source_root}")
    for leak in result.leaks:
        print(f"{leak.module}:{leak.line} {leak.detail}")
    raise SystemExit(int(bool(result.leaks)))
