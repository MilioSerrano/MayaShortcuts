"""Capture commands from Maya menus, shelf buttons, toolbar icons, and tools."""

from __future__ import annotations

import ast
from collections import deque
import ctypes
import functools
import inspect
import sys
import textwrap
import time
from typing import Any

import maya.cmds as cmds
import maya.OpenMayaUI as omui
import shiboken6

from . import commands
from . import config
from . import qtcompat as qt

#: Maya UI object names belonging to this tool, ignored while picking.
_OWN_NAMES = frozenset({
    "MayaShortcutsPanel",
    "MayaShortcutsOverlay",
    "MayaShortcutsWorkspaceControl",
})

#: Echoed Script Editor lines that are Maya UI bookkeeping rather than tools.
_ECHO_NOISE_PREFIXES = (
    "scriptEditorInfo",
    "refresh",
    "updateAE",
    "autoUpdateAttrEd",
    "toolPropertyShow",
    "updateObjectSelectionMasks",
    "dR_update",
    "checkBox -e",
    "iconTextCheckBox -e",
    "symbolCheckBox -e",
    "button -e",
    "menuItem -e",
)

#: Maya control types that expose a command (and optional sourceType/label).
_COMMAND_CONTROLS = (
    ("shelfButton", ("command",), True, ("imageOverlayLabel", "label")),
    ("iconTextButton", ("command",), True, ("label",)),
    ("iconTextCheckBox", ("command", "onCommand", "changeCommand"), True, ("label",)),
    ("symbolButton", ("command",), False, ()),
    ("symbolCheckBox", ("command", "onCommand", "changeCommand"), False, ()),
    ("button", ("command",), False, ("label",)),
)


def _left_mouse_down() -> bool:
    if sys.platform == "win32":
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    return bool(qt.QtGui.QGuiApplication.mouseButtons() & qt.LEFT_BUTTON)


def _escape_down() -> bool:
    if sys.platform == "win32":
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
    return False


def _cpp_ptr(widget) -> int | None:
    if not isinstance(widget, qt.QtWidgets.QWidget) or not qt.alive(widget):
        return None
    try:
        ptr = shiboken6.getCppPointer(widget)
        return int(ptr[0]) if ptr else None
    except Exception:
        return None


def _maya_candidates(widget) -> list[str]:
    """Return candidate Maya control names for a live QWidget."""
    ptr = _cpp_ptr(widget)
    if not ptr:
        return []
    candidates = []
    try:
        full_name = omui.MQtUtil.fullName(ptr) or ""
        if full_name.strip("|"):
            candidates.append(full_name)
    except Exception:
        pass

    try:
        obj_name = widget.objectName() or ""
    except Exception:
        obj_name = ""
    if obj_name and not obj_name.startswith("qt_"):
        if obj_name not in candidates:
            candidates.append(obj_name)
        try:
            suffix = f"|{obj_name}"
            for ctrl in cmds.lsUI(controls=True, long=True) or []:
                if ctrl == obj_name or ctrl.endswith(suffix):
                    ctrl_ptr = omui.MQtUtil.findControl(ctrl)
                    if ctrl_ptr and int(ctrl_ptr) == ptr and ctrl not in candidates:
                        candidates.insert(0, ctrl)
                        break
        except Exception:
            pass
    return candidates


def _maya_name(widget) -> str:
    """Return Maya's full UI path for a single live QWidget."""
    candidates = _maya_candidates(widget)
    return candidates[0] if candidates else ""


def _safe_query(cmd_fn, name: str, flag: str, default: Any = "") -> Any:
    try:
        value = cmd_fn(name, query=True, **{flag: True})
        return default if value is None else value
    except Exception:
        return default


def _clean_label(text: str) -> str:
    base = (text or "").split("\t", 1)[0]
    return base.replace("&", "").strip()


def _infer_kind(cmd: str, explicit: Any = "") -> str:
    """Determine MEL vs Python from Maya's sourceType or command syntax."""
    if isinstance(explicit, str):
        low = explicit.strip().lower()
        if low == "python":
            return config.KIND_PYTHON
        if low == "mel":
            return config.KIND_MEL

    stripped = textwrap.dedent(cmd or "").strip()
    if not stripped:
        return config.KIND_MEL
    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        return config.KIND_MEL

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Attribute)):
            return config.KIND_PYTHON
        if isinstance(node, ast.Call):
            # MEL uses python("...") to invoke Python from MEL.
            if isinstance(node.func, ast.Name) and node.func.id == "python":
                return config.KIND_MEL
            return config.KIND_PYTHON
    return config.KIND_MEL


def _callable_to_python(fn: Any) -> str:
    """Best-effort conversion of a Python callable (from menuItem/shelfButton) to code."""
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = {}
    if isinstance(fn, functools.partial) or (hasattr(fn, "func") and hasattr(fn, "args")):
        args = getattr(fn, "args", ()) or ()
        kwargs = getattr(fn, "keywords", None) or getattr(fn, "kwargs", None) or {}
        fn = fn.func

    simple = (str, int, float, bool, type(None))
    simple_args = all(isinstance(a, simple) for a in args) and all(isinstance(v, simple) for v in kwargs.values())
    arg_str = ", ".join([repr(a) for a in args] + [f"{k}={v!r}" for k, v in kwargs.items()])

    if inspect.ismethod(fn) and isinstance(fn.__self__, type) and simple_args:
        cls = fn.__self__
        mod = getattr(cls, "__module__", "") or ""
        qual = getattr(cls, "__qualname__", "") or ""
        if mod and qual and "<locals>" not in qual:
            return f"import {mod}\n{mod}.{qual}.{fn.__name__}({arg_str})"

    mod = getattr(fn, "__module__", "") or ""
    qual = getattr(fn, "__qualname__", "") or ""
    if mod and qual and "<locals>" not in qual and "<lambda>" not in qual and not inspect.ismethod(fn):
        if simple_args:
            return f"import {mod}\n{mod}.{qual}({arg_str})"

    try:
        src = textwrap.dedent(inspect.getsource(fn)).strip()
    except Exception:
        return ""

    if "<lambda>" in qual:
        try:
            tree = ast.parse(src)
            target_line = getattr(getattr(fn, "__code__", None), "co_firstlineno", None)
            lambdas = [n for n in ast.walk(tree) if isinstance(n, ast.Lambda)]
            chosen = lambdas[0] if len(lambdas) == 1 else next(
                (n for n in lambdas if getattr(n, "lineno", None) == target_line),
                lambdas[0] if lambdas else None,
            )
            if chosen is not None:
                return ast.unparse(chosen.body)
        except Exception:
            pass

    if src and not src.startswith("def "):
        return src
    if src.startswith("def ") and not getattr(fn, "__closure__", None):
        try:
            tree = ast.parse(src)
            if tree.body and isinstance(tree.body[0], ast.FunctionDef):
                body = [ast.unparse(stmt) for stmt in tree.body[0].body]
                if body:
                    return "\n".join(body)
        except Exception:
            pass
    return ""


def _record_from_maya(label: str, cmd: Any, source_type: Any, tooltip: str) -> dict | None:
    kind = _infer_kind("", source_type) if isinstance(source_type, str) and source_type.strip() else ""
    if callable(cmd):
        cmd_text = _callable_to_python(cmd)
        if not cmd_text:
            return None
        kind = config.KIND_PYTHON
    elif isinstance(cmd, str) and cmd.strip():
        cmd_text = cmd.strip()
        if not kind:
            kind = _infer_kind(cmd_text)
    else:
        return None

    clean_tip = (tooltip or "").strip()
    clean_lbl = _clean_label(label)
    if not clean_lbl and clean_tip:
        clean_lbl = clean_tip.splitlines()[0][:32]
    return {
        "label": clean_lbl,
        "kind": kind,
        "command": cmd_text,
        "tooltip": clean_tip,
    }


def _menu_children(menu_name: str) -> list[str]:
    """Return full Maya paths of direct menuItems under a menu or submenu."""
    menu_cmd = getattr(cmds, "menu", None)
    if menu_cmd is not None:
        items = _safe_query(menu_cmd, menu_name, "itemArray", [])
        if isinstance(items, (list, tuple)) and items:
            return [f"{menu_name}|{item}" for item in items]

    prefix = f"{menu_name}|"
    try:
        all_items = cmds.lsUI(menuItems=True, long=True) or []
    except Exception:
        return []
    return [m for m in all_items if m.startswith(prefix) and "|" not in m[len(prefix):]]


def _is_maya_menu(name: str) -> bool:
    if not name:
        return False
    try:
        if hasattr(cmds, "menu") and cmds.menu(name, query=True, exists=True):
            return True
    except Exception:
        pass
    try:
        if hasattr(cmds, "menuItem") and cmds.menuItem(name, query=True, exists=True):
            return True
    except Exception:
        pass
    return False


def _resolve_menu_name(menu, action=None) -> str:
    """Resolve Maya's UI path for a QMenu (or QAction's parent QMenu)."""
    candidates = []
    if action is not None and hasattr(action, "parent"):
        act_parent = action.parent()
        if isinstance(act_parent, qt.QtWidgets.QWidget) and act_parent is not menu:
            candidates.append(act_parent)
    if menu is not None:
        candidates.append(menu)

    for widget in candidates:
        for name in _maya_candidates(widget):
            if _is_maya_menu(name):
                return name
        try:
            obj_name = widget.objectName() or ""
        except Exception:
            obj_name = ""
        if obj_name and not obj_name.startswith("qt_"):
            suffix = f"|{obj_name}"
            for ls_flag in ("menus", "menuItems"):
                try:
                    for item in cmds.lsUI(**{ls_flag: True, "long": True}) or []:
                        if (item == obj_name or item.endswith(suffix)) and _is_maya_menu(item):
                            return item
                except Exception:
                    pass

    titles = []
    for widget in candidates:
        for attr in ("title", "windowTitle"):
            try:
                text = _clean_label(getattr(widget, attr)() or "")
            except Exception:
                text = ""
            if text and text not in titles:
                titles.append(text)

    for title in titles:
        try:
            for candidate in cmds.lsUI(menus=True, long=True) or []:
                if _clean_label(_safe_query(cmds.menu, candidate, "label", "")) == title:
                    return candidate
        except Exception:
            pass
        try:
            for candidate in cmds.lsUI(menuItems=True, long=True) or []:
                if (_safe_query(cmds.menuItem, candidate, "subMenu", False)
                        and _clean_label(_safe_query(cmds.menuItem, candidate, "label", "")) == title):
                    return candidate
        except Exception:
            pass
    return ""


def _find_menu_item_path(menu, action) -> str:
    """Resolve Maya's menuItem path from a QMenu (widget) and QAction."""
    menu_name = _resolve_menu_name(menu, action)
    try:
        act_name = action.objectName() or ""
    except Exception:
        act_name = ""

    candidates = []
    if menu_name and act_name:
        candidates.append(f"{menu_name}|{act_name}")
    if act_name:
        candidates.append(act_name)

    for candidate in candidates:
        try:
            if cmds.menuItem(candidate, query=True, exists=True):
                return candidate
        except Exception:
            pass

    target_label = _clean_label(action.text() or "")
    if menu_name and target_label:
        for full in _menu_children(menu_name):
            if _clean_label(_safe_query(cmds.menuItem, full, "label", "")) == target_label:
                return full

    if target_label and not menu_name:
        try:
            matches = [
                m for m in (cmds.lsUI(menuItems=True, long=True) or [])
                if _clean_label(_safe_query(cmds.menuItem, m, "label", "")) == target_label
            ]
            if len(matches) == 1:
                return matches[0]
        except Exception:
            pass
    return ""


def _runtime_command_fallback(cmd_fn, full_name: str) -> tuple[str, str]:
    rtc = _safe_query(cmd_fn, full_name, "runTimeCommand", "")
    if not isinstance(rtc, str) or not rtc.strip():
        return "", ""
    rtc = rtc.strip()
    try:
        if cmds.runTimeCommand(rtc, query=True, exists=True):
            cmd = cmds.runTimeCommand(rtc, query=True, command=True) or ""
            lang = cmds.runTimeCommand(rtc, query=True, commandLanguage=True) or "mel"
            if isinstance(cmd, str) and cmd.strip():
                return cmd.strip(), lang
    except Exception:
        pass
    return f"{rtc};", "mel"


def inspect_action(menu, action) -> tuple[dict, str] | None:
    """Extract a command record from a clicked QMenu QAction, if Maya owns it."""
    if menu is None or action is None or not hasattr(cmds, "menuItem"):
        return None
    full_name = _find_menu_item_path(menu, action)
    if not full_name:
        return None
    cmd = _safe_query(cmds.menuItem, full_name, "command", "")
    source_type = _safe_query(cmds.menuItem, full_name, "sourceType", "")
    if not (callable(cmd) or (isinstance(cmd, str) and cmd.strip())):
        cmd, source_type = _runtime_command_fallback(cmds.menuItem, full_name)
    label = _safe_query(cmds.menuItem, full_name, "label", "") or action.text()
    tooltip = _safe_query(cmds.menuItem, full_name, "annotation", "")
    record = _record_from_maya(label, cmd, source_type, tooltip)
    return (record, "menu item") if record else None


def _inspect_single_widget(widget, full_name: str) -> tuple[dict, str] | None:
    try:
        if cmds.toolButton(full_name, query=True, exists=True):
            tool = _safe_query(cmds.toolButton, full_name, "tool", "")
            if isinstance(tool, str) and tool.strip():
                title = _safe_query(cmds.contextInfo, tool, "title", "") or tool
                ann = _safe_query(cmds.toolButton, full_name, "annotation", "")
                return ({
                    "label": _clean_label(title),
                    "kind": config.KIND_MEL,
                    "command": f"setToolTo {tool.strip()};",
                    "tooltip": (ann or "").strip(),
                }, "tool button")
    except Exception:
        pass

    for ctrl_type, cmd_flags, has_source_type, label_flags in _COMMAND_CONTROLS:
        cmd_fn = getattr(cmds, ctrl_type, None)
        if cmd_fn is None:
            continue
        try:
            if not cmd_fn(full_name, query=True, exists=True):
                continue
        except Exception:
            continue

        cmd: Any = ""
        for flag in cmd_flags:
            candidate = _safe_query(cmd_fn, full_name, flag, "")
            if callable(candidate) or (isinstance(candidate, str) and candidate.strip()):
                cmd = candidate
                break

        source_type = _safe_query(cmd_fn, full_name, "sourceType", "") if has_source_type else ""
        if not cmd and ctrl_type == "shelfButton":
            cmd, source_type = _runtime_command_fallback(cmd_fn, full_name)
        if not cmd:
            continue

        label = ""
        for flag in label_flags:
            candidate = _safe_query(cmd_fn, full_name, flag, "")
            if isinstance(candidate, str) and candidate.strip():
                label = candidate
                break
        if not label and hasattr(widget, "text"):
            try:
                label = widget.text() or ""
            except Exception:
                label = ""
        tooltip = _safe_query(cmd_fn, full_name, "annotation", "")
        if not tooltip and hasattr(widget, "toolTip"):
            try:
                tooltip = widget.toolTip() or ""
            except Exception:
                tooltip = ""

        record = _record_from_maya(label, cmd, source_type, tooltip)
        if record:
            return record, ctrl_type
    return None


def inspect_widget(widget) -> tuple[dict, str] | None:
    """Walk up from ``widget`` to find the enclosing Maya command control."""
    current = widget
    for _ in range(8):
        if not isinstance(current, qt.QtWidgets.QWidget) or not qt.alive(current):
            break
        for candidate in _maya_candidates(current):
            found = _inspect_single_widget(current, candidate)
            if found is not None:
                return found
        current = current.parentWidget()
    return None


_ECHO_PYTHON_OUTPUT_PREFIXES = (
    "# Warning:",
    "# Error:",
    "# Result:",
    "# Traceback",
    "#   File ",
)


def _clean_echo(chunk: str) -> str:
    """Drop Maya comments, Script Editor prefixes, and UI noise, keeping indentation."""
    kept = []
    for raw in (chunk or "").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if any(stripped.startswith(prefix) for prefix in _ECHO_PYTHON_OUTPUT_PREFIXES):
            continue
        if any(stripped.startswith(prefix) for prefix in _ECHO_NOISE_PREFIXES):
            continue
        kept.append(raw.rstrip())
    return textwrap.dedent("\n".join(kept)).strip()


class _EchoSession:
    """Temporarily enables Script Editor echo around a single click."""

    def __init__(self):
        self._active = False
        self._was_echo = False
        self._offsets = {}

    def begin(self) -> None:
        if self._active:
            return
        self._active = True
        try:
            self._was_echo = bool(cmds.scriptEditorInfo(query=True, echoAllCommands=True))
        except Exception:
            self._was_echo = False
        try:
            reporters = cmds.lsUI(type="cmdScrollFieldReporter") or []
        except Exception:
            reporters = []
        self._offsets = {}
        for reporter in reporters:
            text = _safe_query(cmds.cmdScrollFieldReporter, reporter, "text", "")
            self._offsets[reporter] = len(text) if isinstance(text, str) else 0
        if not self._was_echo:
            try:
                cmds.scriptEditorInfo(echoAllCommands=True)
            except Exception:
                pass

    def finish(self) -> str:
        if not self._active:
            return ""
        self._active = False
        try:
            if not self._was_echo:
                cmds.scriptEditorInfo(echoAllCommands=False)
        except Exception:
            pass

        chunks = []
        for reporter, offset in self._offsets.items():
            text = _safe_query(cmds.cmdScrollFieldReporter, reporter, "text", "")
            if isinstance(text, str) and len(text) > offset:
                cleaned = _clean_echo(text[offset:])
                if cleaned:
                    chunks.append(cleaned)
        self._offsets = {}
        return "\n".join(chunks)


_CALL_SKIP_PREFIXES = (
    "MayaShortcuts",
    "PySide6",
    "shiboken6",
    "maya.utils",
    "maya.cmds",
    "maya.mel",
    "maya.OpenMaya",
    "maya.api",
    "maya.standalone",
    "pymel.core.uitypes",
    "pymel.internal",
    "pymel.util",
    "functools",
    "inspect",
    "ctypes",
    "logging",
    "importlib",
    "threading",
    "traceback",
    "collections",
    "contextlib",
    "warnings",
    "weakref",
    "typing",
    "pathlib",
    "json",
    "ast",
    "textwrap",
    "re",
    "os",
    "sys",
    "_",
)

_CALL_SKIP_NAMES = frozenset({
    "<lambda>",
    "<listcomp>",
    "<dictcomp>",
    "<setcomp>",
    "<genexpr>",
    "<module>",
    "__init__",
    "__new__",
    "__call__",
    "__enter__",
    "__exit__",
})

_DUMMY_ARG_NAMES = frozenset({"checked", "state", "triggered", "unused", "_"})


def _stack_depth(frame) -> int:
    depth = 0
    cur = frame.f_back
    while cur is not None:
        depth += 1
        cur = cur.f_back
    return depth


def _format_call_from_frame(frame) -> tuple[str, str] | None:
    """Build runnable Python code from a live call frame if it is a clean entry point."""
    code = frame.f_code
    name = code.co_name
    if not name or name in _CALL_SKIP_NAMES:
        return None
    mod = frame.f_globals.get("__name__") or ""
    if not mod or mod == "__main__" or mod.startswith(_CALL_SKIP_PREFIXES):
        return None

    qual = getattr(code, "co_qualname", "") or name
    if "<locals>" in qual or "<lambda>" in qual:
        return None

    argcount = code.co_argcount
    varnames = code.co_varnames[:argcount]
    locals_ = frame.f_locals

    if "." in qual:
        if not varnames:
            target = f"{mod}.{qual}"
            args_list = []
        elif varnames[0] == "cls" and isinstance(locals_.get("cls"), type):
            target = f"{mod}.{qual}"
            args_list = list(varnames[1:])
        else:
            # Instance method (self) or unknown nested qualname; cannot call statically.
            return None
    else:
        target = f"{mod}.{name}"
        args_list = list(varnames)

    if len(args_list) == 1 and args_list[0] in _DUMMY_ARG_NAMES and locals_.get(args_list[0]) in (False, True, None):
        args_list = []

    simple = (str, int, float, bool, type(None))
    formatted = []
    for var in args_list:
        val = locals_.get(var)
        if not isinstance(val, simple):
            return None
        formatted.append(repr(val))

    return f"import {mod}\n{target}({', '.join(formatted)})", mod


class _CallCapture:
    """Temporarily records the top-level Python entry point invoked by a Maya click."""

    def __init__(self):
        self._active = False
        self._installed = False
        self._calls: deque[tuple[float, int, str, str]] = deque(maxlen=64)
        self._press_time = 0.0

    def begin(self) -> None:
        if self._active:
            return
        self._active = True
        self._calls.clear()
        self._press_time = 0.0
        if sys.getprofile() is None:
            self._installed = True
            sys.setprofile(self._on_profile)

    def mark_press(self) -> None:
        self._press_time = time.monotonic()
        self._calls.clear()

    def finish(self) -> str:
        if not self._active:
            return ""
        self._active = False
        if self._installed:
            self._installed = False
            sys.setprofile(None)

        if not self._calls:
            return ""
        last_ts = self._calls[-1][0]
        cutoff = max(self._press_time - 0.02, last_ts - 0.25) if self._press_time else last_ts - 0.25
        recent = [entry for entry in self._calls if entry[0] >= cutoff]
        self._calls.clear()
        if not recent:
            return ""
        min_depth = min(entry[1] for entry in recent)
        for _ts, depth, code_text, _mod in recent:
            if depth == min_depth:
                return code_text
        return recent[0][2]

    def _on_profile(self, frame, event, _arg) -> None:
        if event != "call" or not self._active:
            return
        formatted = _format_call_from_frame(frame)
        if formatted is None:
            return
        code_text, _mod = formatted
        self._calls.append((time.monotonic(), _stack_depth(frame), code_text, _mod))


class MayaPicker(qt.QtCore.QObject):
    """Watch the next click in Maya and extract its command, tool context, or panel.

    Connects directly to active popup QMenus (for reliable menu/submenu item
    capture) and uses a fast mouse timer for shelf/toolbar clicks without a
    global QApplication event filter.
    """

    def __init__(self, owner_window, on_picked, on_status=None, on_cancelled=None, parent=None):
        super().__init__(parent or owner_window)
        self._owner_window = owner_window
        self._on_picked = on_picked
        self._on_status = on_status
        self._on_cancelled = on_cancelled
        self._active = False
        self._armed = False
        self._menu_pending = False
        self._was_down = False
        self._direct = None
        self._ctx_before = ""
        self._controls_before = set()
        self._hint_label = ""
        self._hint_tooltip = ""
        self._hooked_menus: dict[int, Any] = {}
        self._hooked_bars: dict[int, Any] = {}
        self._echo = _EchoSession()
        self._calls = _CallCapture()
        self._timer = qt.QtCore.QTimer(self)
        self._timer.setInterval(10)
        self._timer.timeout.connect(self._poll)

    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._armed = False
        self._menu_pending = False
        self._was_down = _left_mouse_down()
        self._direct = None
        self._hook_menubars()
        qt.QtWidgets.QApplication.setOverrideCursor(
            qt.QtGui.QCursor(qt.QtCore.Qt.CursorShape.CrossCursor))
        self._timer.start()

    def stop(self) -> None:
        if not self._active:
            return
        self._active = False
        self._armed = False
        self._menu_pending = False
        self._timer.stop()
        self._echo.finish()
        self._calls.finish()
        self._unhook_menus()
        while qt.QtWidgets.QApplication.overrideCursor() is not None:
            qt.QtWidgets.QApplication.restoreOverrideCursor()

    def _hook_menubars(self) -> None:
        roots = list(qt.QtWidgets.QApplication.topLevelWidgets())
        try:
            ptr = omui.MQtUtil.mainWindow()
            main_win = qt.wrapInstance(int(ptr), qt.QtWidgets.QWidget) if ptr else None
            if main_win is not None and main_win not in roots:
                roots.append(main_win)
        except Exception:
            pass

        bars = []
        for root in roots:
            if not qt.alive(root) or self._is_own_ui(root):
                continue
            if isinstance(root, qt.QtWidgets.QMenuBar):
                bars.append(root)
            try:
                bars.extend(root.findChildren(qt.QtWidgets.QMenuBar))
            except Exception:
                pass

        for bar in bars:
            if qt.alive(bar) and id(bar) not in self._hooked_bars and not self._is_own_ui(bar):
                self._hooked_bars[id(bar)] = bar
                bar.triggered.connect(self._on_menu_triggered)

    def _hook_menu(self, menu) -> None:
        if not isinstance(menu, qt.QtWidgets.QMenu) or not qt.alive(menu) or self._is_own_ui(menu):
            return
        key = id(menu)
        if key not in self._hooked_menus:
            self._hooked_menus[key] = menu
            menu.triggered.connect(self._on_menu_triggered)

    def _unhook_menus(self) -> None:
        for bar in list(self._hooked_bars.values()):
            if qt.alive(bar):
                try:
                    bar.triggered.disconnect(self._on_menu_triggered)
                except Exception:
                    pass
        self._hooked_bars.clear()
        for menu in list(self._hooked_menus.values()):
            if qt.alive(menu):
                try:
                    menu.triggered.disconnect(self._on_menu_triggered)
                except Exception:
                    pass
        self._hooked_menus.clear()

    def _hook_popup(self) -> None:
        for key, menu in list(self._hooked_menus.items()):
            if not qt.alive(menu):
                del self._hooked_menus[key]

        popup = qt.QtWidgets.QApplication.activePopupWidget()
        if not isinstance(popup, qt.QtWidgets.QMenu) or not qt.alive(popup):
            if not self._armed and not self._menu_pending and not _left_mouse_down():
                if self._echo._active:
                    self._echo.finish()
                if self._calls._active:
                    self._calls.finish()
            return
        if self._is_own_ui(popup):
            return
        self._hook_menu(popup)
        if not self._echo._active:
            try:
                self._ctx_before = cmds.currentCtx() or ""
            except Exception:
                self._ctx_before = ""
            self._controls_before = commands.controls()
            self._echo.begin()
        self._calls.begin()

    def _menu_for_action(self, action):
        parent = action.parent() if hasattr(action, "parent") else None
        if isinstance(parent, qt.QtWidgets.QMenu) and qt.alive(parent):
            return parent
        popup = qt.QtWidgets.QApplication.activePopupWidget()
        if isinstance(popup, qt.QtWidgets.QMenu) and qt.alive(popup) and action in popup.actions():
            return popup
        for menu in reversed(list(self._hooked_menus.values())):
            if qt.alive(menu) and action in menu.actions():
                return menu
        return None

    def _on_menu_triggered(self, action) -> None:
        if not self._active or self._menu_pending or action is None:
            return
        if action.isSeparator() or action.menu() is not None:
            return
        self._menu_pending = True
        self._armed = False
        menu = self._menu_for_action(action)
        self._direct = inspect_action(menu, action)
        self._hint_label = _clean_label(action.text())
        self._hint_tooltip = (action.toolTip() or "").strip()
        if self._on_status and self._hint_label:
            self._on_status(f"Capturing {self._hint_label}...")
        qt.QtCore.QTimer.singleShot(80, self._complete_capture)

    def _is_own_ui(self, widget) -> bool:
        current = widget
        while current is not None and qt.alive(current):
            if current is self._owner_window or current.objectName() in _OWN_NAMES:
                return True
            current = current.parentWidget()
        return False

    @staticmethod
    def _is_navigation_widget(widget) -> bool:
        current = widget
        while current is not None and qt.alive(current):
            if isinstance(current, (qt.QtWidgets.QMenuBar,
                                    qt.QtWidgets.QTabBar,
                                    qt.QtWidgets.QScrollBar,
                                    qt.QtWidgets.QSizeGrip)):
                return True
            current = current.parentWidget()
        return False

    def _begin_capture(self, direct, label: str, tooltip: str) -> None:
        self._armed = True
        self._direct = direct
        self._hint_label = label
        self._hint_tooltip = tooltip
        try:
            self._ctx_before = cmds.currentCtx() or ""
        except Exception:
            self._ctx_before = ""
        self._controls_before = commands.controls()
        if self._direct is None:
            self._echo.begin()
            self._calls.begin()
            self._calls.mark_press()

    def _arm_at(self, pos) -> None:
        widget = qt.QtWidgets.QApplication.widgetAt(pos)
        if widget is None or not qt.alive(widget):
            return
        if self._is_own_ui(widget) or self._is_navigation_widget(widget):
            return

        if isinstance(widget, qt.QtWidgets.QMenu):
            action = widget.actionAt(widget.mapFromGlobal(pos))
            if (action is None or action.isSeparator()
                    or action.menu() is not None or not action.isEnabled()):
                return
            self._begin_capture(
                inspect_action(widget, action),
                _clean_label(action.text()),
                (action.toolTip() or "").strip(),
            )
            return

        label = ""
        if hasattr(widget, "text"):
            try:
                label = _clean_label(widget.text() or "")
            except Exception:
                pass
        tooltip = ""
        if hasattr(widget, "toolTip"):
            try:
                tooltip = (widget.toolTip() or "").strip()
            except Exception:
                pass
        self._begin_capture(inspect_widget(widget), label, tooltip)

    def _poll(self) -> None:
        if not self._active:
            return
        if _escape_down():
            self.stop()
            if self._on_cancelled:
                self._on_cancelled()
            return

        self._hook_popup()

        down = _left_mouse_down()
        if down and not self._was_down:
            self._armed = False
            if self._calls._active:
                self._calls.mark_press()
            self._arm_at(qt.QtGui.QCursor.pos())
        elif not down and self._was_down and self._armed and not self._menu_pending:
            self._armed = False
            qt.QtCore.QTimer.singleShot(80, self._complete_capture)
        self._was_down = down

    def _complete_capture(self) -> None:
        if not self._active:
            return
        self._menu_pending = False
        echoed = self._echo.finish()
        called = self._calls.finish()

        try:
            ctx_after = cmds.currentCtx() or ""
        except Exception:
            ctx_after = ""
        appeared = sorted(commands.controls() - self._controls_before)
        learned_control = appeared[0] if len(appeared) == 1 else ""

        result = self._resolve(self._direct, echoed, called, ctx_after, learned_control)
        self._direct = None

        if result is None:
            if self._on_status:
                label = f" ({self._hint_label})" if self._hint_label else ""
                self._on_status(
                    f"Could not capture command{label} — it may use an internal Python callback. "
                    "Click another item or Esc to cancel."
                )
            return

        record, source = result
        if learned_control and not record.get("workspace_control"):
            record["workspace_control"] = learned_control
        self.stop()
        self._on_picked(record, source)

    def _resolve(self, direct, echoed: str, called: str, ctx_after: str, learned_control: str):
        if direct is not None:
            return dict(direct[0]), direct[1]

        if echoed:
            label = self._hint_label or echoed.splitlines()[0][:32]
            return {
                "label": label,
                "kind": _infer_kind(echoed),
                "command": echoed,
                "tooltip": self._hint_tooltip,
            }, "Maya command echo"

        if called:
            label = self._hint_label or called.splitlines()[-1][:32]
            return {
                "label": label,
                "kind": config.KIND_PYTHON,
                "command": called,
                "tooltip": self._hint_tooltip,
            }, "Python callback"

        if ctx_after and ctx_after != self._ctx_before:
            title = _safe_query(cmds.contextInfo, ctx_after, "title", "") or ctx_after
            return {
                "label": self._hint_label or _clean_label(title),
                "kind": config.KIND_PYTHON,
                "command": f"import maya.cmds as cmds\ncmds.setToolTo({ctx_after!r})",
                "tooltip": self._hint_tooltip or f"Activate {title}",
            }, "active tool context"

        if learned_control:
            return {
                "label": self._hint_label or learned_control,
                "kind": config.KIND_PYTHON,
                "command": (
                    "import maya.cmds as cmds\n"
                    f"cmds.workspaceControl({learned_control!r}, edit=True, visible=True, restore=True)"
                ),
                "tooltip": self._hint_tooltip,
                "workspace_control": learned_control,
            }, "opened panel"

        return None
