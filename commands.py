"""Run the MEL and Python commands saved on shortcut buttons."""

import maya.cmds as cmds

from . import config


def controls():
    try:
        return set(cmds.lsUI(type="workspaceControl", long=False) or [])
    except Exception:
        return set()


def control_visible(name):
    try:
        return bool(cmds.workspaceControl(name, query=True, exists=True)
                    and cmds.workspaceControl(name, query=True, visible=True))
    except Exception:
        return False


def raise_control(name):
    try:
        if not cmds.workspaceControl(name, query=True, exists=True):
            return False
        cmds.workspaceControl(name, edit=True, visible=True, restore=True)
    except Exception:
        return False
    try:
        import maya.OpenMayaUI as omui
        from . import qtcompat as qt
        pointer = omui.MQtUtil.findControl(name)
        if pointer:
            widget = qt.wrapInstance(int(pointer), qt.QtWidgets.QWidget)
            window = qt.call(widget, "window", default=None)
            for target in (window, widget):
                qt.call(target, "raise_")
                qt.call(target, "activateWindow")
    except Exception:
        pass
    return control_visible(name)


def _new_control(before):
    appeared = sorted(controls() - before)
    return appeared[0] if len(appeared) == 1 else ""


def run(record, raise_if_open=True):
    """Run a shortcut and return ``(ok, message)``."""
    original = record if isinstance(record, dict) else {}
    record = config.normalise(record)
    command = record["command"].strip()
    if not command:
        return False, "No command set."

    stored = record.get("workspace_control") or ""
    if raise_if_open and stored and raise_control(stored):
        return True, f"Raised {stored}"

    before = controls()
    try:
        if record["kind"] == config.KIND_MEL:
            import maya.mel as mel
            mel.eval(command)
            success = "ran MEL"
        else:
            exec(command, {"__name__": "__main__"})
            success = "ran Python"
    except Exception as error:
        return False, str(error) or "The command failed."

    learned = _new_control(before)
    if learned:
        original["workspace_control"] = learned
        return True, f"Opened {learned}"
    return True, success
