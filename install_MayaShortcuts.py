"""Drag-and-drop installer for Maya Shortcuts.

Drag this file into Maya's viewport from any folder (local drive, cloud drive,
or an unzipped GitHub download) to install Maya Shortcuts into Maya's scripts
folder, add a launcher button to the active shelf, and open the bar.
"""

from __future__ import annotations

import inspect
import os
import shutil
import sys
import traceback
from pathlib import Path

PACKAGE_NAME = "MayaShortcuts"

_IGNORE_DIRS = frozenset({".git", ".github", ".vscode", ".idea", "__pycache__"})
_IGNORE_FILES = frozenset({
    ".gitignore",
    ".gitattributes",
    ".DS_Store",
    "Thumbs.db",
    "install.py",
    "install_MayaShortcuts.py",
})
_IGNORE_SUFFIXES = (".pyc", ".pyo")


def _norm(path: Path) -> str:
    """Case/separator-normalised path without calling ``resolve()`` on virtual drives."""
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def _self_dir() -> Path:
    raw = globals().get("__file__")
    if not raw:
        raw = inspect.getfile(_self_dir)
    return Path(os.path.abspath(raw)).parent


def _find_package_source(base_dir: Path) -> Path:
    """Locate the package root whether this script is inside or beside it."""
    if (base_dir / "__init__.py").is_file():
        return base_dir
    nested = base_dir / PACKAGE_NAME
    if (nested / "__init__.py").is_file():
        return nested
    raise RuntimeError(
        f"Could not find {PACKAGE_NAME} (__init__.py) in:\n{base_dir}"
    )


def _maya_app_dir() -> Path:
    root = ""
    try:
        import maya.cmds as cmds

        root = cmds.internalVar(userAppDir=True) or ""
    except Exception:
        root = ""
    if not root:
        root = os.environ.get("MAYA_APP_DIR") or "~/maya"
    return Path(os.path.abspath(os.path.expanduser(root)))


def _should_skip(name: str, is_dir: bool) -> bool:
    if is_dir:
        return name in _IGNORE_DIRS
    return name in _IGNORE_FILES or name.endswith(_IGNORE_SUFFIXES)


def _sync_package(source_dir: Path, target_dir: Path) -> None:
    """Copy package files into ``target_dir``, removing stale files safely."""
    if _norm(source_dir) == _norm(target_dir):
        return

    target_dir.mkdir(parents=True, exist_ok=True)
    expected: set[str] = set()

    for root, dirs, files in os.walk(source_dir):
        rel_root = Path(root).relative_to(source_dir)
        dirs[:] = [d for d in dirs if not _should_skip(d, is_dir=True)]
        dest_root = target_dir / rel_root
        dest_root.mkdir(parents=True, exist_ok=True)
        expected.add(_norm(dest_root))

        for filename in files:
            if _should_skip(filename, is_dir=False):
                continue
            src_file = Path(root) / filename
            dst_file = dest_root / filename
            shutil.copy2(src_file, dst_file)
            expected.add(_norm(dst_file))

    for root, dirs, files in os.walk(target_dir, topdown=False):
        for filename in files:
            candidate = Path(root) / filename
            if _norm(candidate) not in expected:
                try:
                    candidate.unlink()
                except OSError:
                    pass
        for dirname in dirs:
            candidate = Path(root) / dirname
            if _norm(candidate) not in expected:
                try:
                    shutil.rmtree(candidate)
                except OSError:
                    pass


def _unload_existing() -> None:
    existing = sys.modules.get(PACKAGE_NAME)
    if existing is not None:
        try:
            existing.close()
        except Exception:
            pass
    for name in list(sys.modules):
        if name == PACKAGE_NAME or name.startswith(f"{PACKAGE_NAME}."):
            del sys.modules[name]


def _other_copies_on_path(target_dir: Path) -> list[Path]:
    target_norm = _norm(target_dir)
    others = []
    for entry in sys.path:
        if not entry:
            continue
        candidate = Path(entry) / PACKAGE_NAME
        try:
            if (candidate / "__init__.py").is_file() and _norm(candidate) != target_norm:
                others.append(candidate)
        except OSError:
            pass
    return others


def _notify(title: str, message: str) -> None:
    try:
        import maya.cmds as cmds

        cmds.confirmDialog(title=title, message=message, button=["OK"], defaultButton="OK")
    except Exception:
        print(f"[{title}] {message}")


def install(show_dialog: bool = True, open_bar: bool = True) -> Path:
    """Install Maya Shortcuts into Maya's scripts folder, shelf, and UI."""
    try:
        source_dir = _find_package_source(_self_dir())

        try:
            import PySide6  # noqa: F401
        except ImportError as error:
            raise RuntimeError(
                "Maya Shortcuts requires Maya 2025 or newer (PySide6).\n\n"
                f"Import error: {error}"
            ) from error

        scripts_dir = _maya_app_dir() / "scripts"
        target_dir = scripts_dir / PACKAGE_NAME

        _unload_existing()
        _sync_package(source_dir, target_dir)

        scripts_str = str(scripts_dir)
        target_norm = _norm(scripts_dir)
        sys.path[:] = [p for p in sys.path if _norm(Path(p)) != target_norm]
        sys.path.insert(0, scripts_str)

        import MayaShortcuts

        shelf_ok = False
        shelf_msg = ""
        try:
            shelf_ok, shelf_msg = MayaShortcuts.add_to_shelf()
        except Exception as error:
            shelf_msg = f"Could not add a shelf button: {error}"

        if open_bar:
            MayaShortcuts.show()

        lines = [
            "Maya Shortcuts is installed.",
            "",
            f"From: {source_dir}",
            f"To:   {target_dir}",
        ]
        if shelf_msg:
            lines.append(f"Shelf: {shelf_msg}")
        if not shelf_ok:
            lines.append(
                "Tip: run 'import MayaShortcuts; MayaShortcuts.show()' in the Script Editor."
            )
        others = _other_copies_on_path(target_dir)
        if others:
            lines.append("")
            lines.append("Note: another copy exists on sys.path (may shadow updates):")
            lines.extend(f"  {other}" for other in others[:3])
        lines.append("")
        lines.append("Use '...' > Hotkeys... in the bar to bind show/hide shortcuts.")
        summary = "\n".join(lines)
        print(summary)

        if show_dialog:
            _notify("Maya Shortcuts Installed", summary)
        return target_dir
    except Exception as error:
        traceback.print_exc()
        if show_dialog:
            _notify("Maya Shortcuts Install Failed", str(error))
        raise


def onMayaDroppedPythonFile(*_args, **_kwargs) -> None:
    """Entry point invoked by Maya when this file is dragged onto the viewport."""
    install(show_dialog=True, open_bar=True)
