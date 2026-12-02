"""Qt access for the panel.

Maya 2026 and 2027 both ship PySide6 and Qt 6, the versions this tool supports,
so there is no Qt 5 fallback here. Enums are named at their real nested locations
rather than looked up through a helper, and ``exec`` is called directly rather
than probed for, both of which only existed to keep Qt 5 working.

What stays is the part worth sharing: two guards around wrappers whose C++
object Maya may already have deleted.
"""

from __future__ import annotations

from typing import Any

from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import isValid, wrapInstance

__all__ = [
    "QtCore", "QtGui", "QtWidgets", "wrapInstance",
    "ALIGN_CENTER", "ALIGN_LEFT", "CUSTOM_CONTEXT_MENU", "SCROLLBAR_OFF",
    "LEFT_BUTTON", "MOVE_ACTION", "ACTION_ROLE",
    "BUTTON_CANCEL", "BUTTON_OK", "BUTTON_YES",
    "MESSAGE_ACCEPT_ROLE", "MESSAGE_ACTION_ROLE", "MESSAGE_CANCEL",
    "alive", "call", "exec_menu", "submenu",
]

ALIGN_CENTER = QtCore.Qt.AlignmentFlag.AlignCenter
ALIGN_LEFT = QtCore.Qt.AlignmentFlag.AlignLeft
CUSTOM_CONTEXT_MENU = QtCore.Qt.ContextMenuPolicy.CustomContextMenu
SCROLLBAR_OFF = QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
LEFT_BUTTON = QtCore.Qt.MouseButton.LeftButton
MOVE_ACTION = QtCore.Qt.DropAction.MoveAction

ACTION_ROLE = QtWidgets.QDialogButtonBox.ButtonRole.ActionRole
BUTTON_CANCEL = QtWidgets.QDialogButtonBox.StandardButton.Cancel
BUTTON_OK = QtWidgets.QDialogButtonBox.StandardButton.Ok
BUTTON_YES = QtWidgets.QMessageBox.StandardButton.Yes

# QMessageBox has its own copies of the roles and buttons above, and PySide6
# refuses the QDialogButtonBox ones there.
MESSAGE_ACCEPT_ROLE = QtWidgets.QMessageBox.ButtonRole.AcceptRole
MESSAGE_ACTION_ROLE = QtWidgets.QMessageBox.ButtonRole.ActionRole
MESSAGE_CANCEL = QtWidgets.QMessageBox.StandardButton.Cancel


def alive(widget: Any) -> bool:
    """Whether this wrapper's C++ object is still there.

    shiboken reports plain Python objects as valid, since there is no C++
    object to have been destroyed; only wrappers can answer False.
    """
    if widget is None:
        return False
    try:
        return bool(isValid(widget))
    except Exception:
        return False


def call(obj: Any, name: str, *args: Any, default: Any = None, **kwargs: Any) -> Any:
    """Call a Qt method defensively, answering ``default`` if it cannot be called.

    Maya can destroy the C++ object behind a wrapper at any time, and a dead
    wrapper raises rather than answering. Here the useful result is "skip it".
    """
    if not alive(obj):
        return default
    method = getattr(obj, name, None)
    if not callable(method):
        return default
    try:
        return method(*args, **kwargs)
    except Exception:
        return default


def exec_menu(menu: QtWidgets.QMenu, global_position: QtCore.QPoint) -> Any:
    """Show ``menu`` until it closes, then free it.

    Menus are built fresh on every right-click and parented to a long-lived
    panel, so without this each one would stay alive for the whole session.
    """
    try:
        return menu.exec(global_position)
    finally:
        menu.deleteLater()


def submenu(menu: QtWidgets.QMenu, title: str) -> QtWidgets.QMenu:
    """A submenu owned by ``menu`` on the C++ side.

    PySide can free the menu ``addMenu(title)`` returns while the parent menu
    is still in use.
    """
    child = QtWidgets.QMenu(title, menu)
    menu.addMenu(child)
    return child
