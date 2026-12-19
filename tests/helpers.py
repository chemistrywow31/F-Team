"""Shared test helpers: hermetic subprocess environments and script loading."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def clean_env(home: Path, extra_path: Path | None = None) -> dict[str, str]:
    """Build a subprocess env from scratch so nothing leaks in from the developer machine.

    Inheriting XDG_*, FTEAM_*, TT_* or a runner's own config-dir variables could redirect
    writes into the real HOME, so only PATH / HOME / locale are provided.
    """
    dirs: list[str] = []
    if extra_path is not None:
        dirs.append(str(extra_path))
    dirs.append(str(Path(sys.executable).parent))
    for tool in ("bash", "git", "sh"):
        found = shutil.which(tool)
        if found:
            dirs.append(str(Path(found).parent))
    dirs.extend(p for p in os.defpath.split(os.pathsep) if p)
    seen: list[str] = []
    for d in dirs:
        if d not in seen:
            seen.append(d)
    return {
        "PATH": os.pathsep.join(seen),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def load_script(name: str, path: Path):
    """Import an extension-less CLI script as a module without writing bytecode."""
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def snapshot_tree(root: Path) -> dict[str, str]:
    """Map every file/symlink under root to its content (or link target) for idempotency checks."""
    out: dict[str, str] = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = "-> " + os.readlink(p)
            else:
                try:
                    out[rel] = p.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    out[rel] = "<binary>"
    return out
