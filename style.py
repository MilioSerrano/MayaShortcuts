"""Look and feel.

The palette is kept in step with the other panels this bar is usually docked
beside, so they read as one toolset: the near-black background, the dark green
primary, and the red kept for the one destructive action. The stylesheet is
self-contained rather than imported from another tool, because tools are
deployed and updated independently, and a panel that silently loses its
styling when its neighbour is removed is worse than a duplicated string.

The colours are the toolset's; the sizes are not. This one is a bar meant to be
docked into a Maya workspace, so it carries no logo or header, and its
padding is cut to what still leaves a button easy to hit.
"""

from __future__ import annotations

from . import qtcompat as qt

PRIMARY = "#24493E"

#: Offered first when colouring a button. Dark and muted on purpose, so white
#: labels stay readable and a coloured bar still sits with the other panels;
#: anything else is a click away under Custom.
BUTTON_COLORS = (
    ("Green", "#24493e"),
    ("Teal", "#1f5c63"),
    ("Blue", "#2b4a75"),
    ("Purple", "#523a73"),
    ("Red", "#7a2a27"),
    ("Orange", "#8a521c"),
    ("Olive", "#5e5a1e"),
    ("Slate", "#4a525c"),
)

#: Where something being dragged will land. Light, so it reads against any
#: button colour an artist has chosen.
DROP_MARK = "#ffffff"

STYLESHEET = """
QWidget#MayaShortcutsPanel {
    background-color: #1e1e1e;
}
/* Painted rather than left transparent. A transparent viewport takes its
   colour from Maya's own palette, not from the panel behind it, so the button
   area came out a different grey from everything around it. */
QScrollArea {
    background-color: #1e1e1e;
    border: none;
}
QScrollArea > QWidget#qt_scrollarea_viewport {
    background-color: #1e1e1e;
}
QWidget#buttonCanvas {
    background-color: #1e1e1e;
}
QLabel {
    color: #ffffff;
    background: transparent;
}
QLabel:disabled {
    color: #6f6f6f;
}
QLabel#titleLabel {
    font-size: 16px;
    font-weight: bold;
    color: #ffffff;
}
QLabel#subtitleLabel {
    font-size: 11px;
    color: #b8b8b8;
}
QLabel#pathLabel {
    font-size: 10px;
    color: #8f8f8f;
}
QLabel#groupLabel {
    font-size: 10px;
    font-weight: bold;
    color: #8f8f8f;
    padding: 1px 0 0 1px;
}
QLabel#statusLabel {
    font-size: 10px;
    color: #ffffff;
    padding: 2px 6px;
    background-color: #262626;
    border: 1px solid #333333;
    border-radius: 3px;
}
QFrame#headerFrame {
    background-color: #242424;
    border: 1px solid #333333;
    border-radius: 8px;
}
QPushButton {
    background-color: #3a3a3a;
    color: #ffffff;
    border: 1px solid #4a4a4a;
    border-radius: 4px;
    padding: 3px 8px;
}
QPushButton:hover {
    background-color: #1e3f35;
    border-color: #24493E;
}
QPushButton:pressed {
    background-color: #182f29;
}
QPushButton:disabled {
    color: #8a8a8a;
}

QPushButton#shortcutButton {
    background-color: #3a3a3a;
    color: #ffffff;
    border: 1px solid #4a4a4a;
    border-radius: 4px;
    padding: 3px 6px;
    text-align: center;
}
QPushButton#shortcutButton:hover {
    background-color: #1e3f35;
    border-color: #24493E;
}
QPushButton#shortcutButton:pressed {
    background-color: #182f29;
}
QPushButton#shortcutButton[dropTarget="before"] {
    border-left: 3px solid #ffffff;
}
QPushButton#shortcutButton[dropTarget="after"] {
    border-right: 3px solid #ffffff;
}
QLabel#groupLabel[dropTarget="before"] {
    border-top: 2px solid #ffffff;
}
QLabel#groupLabel[dropTarget="into"] {
    background-color: #24493E;
    color: #ffffff;
}

QComboBox {
    background-color: #262626;
    color: #ffffff;
    border: 1px solid #3a3a3a;
    border-radius: 6px;
    padding: 5px 8px;
}
QComboBox:hover {
    border-color: #24493E;
}
QComboBox QAbstractItemView {
    background-color: #262626;
    color: #ffffff;
    border: 1px solid #3a3a3a;
    selection-background-color: #24493E;
    outline: none;
}
QGroupBox {
    background-color: #242424;
    color: #d0d0d0;
    font-weight: bold;
    border: 1px solid #333333;
    border-radius: 8px;
    margin-top: 10px;
    padding: 10px 8px 8px 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: #d0d0d0;
}
QLineEdit, QPlainTextEdit {
    background-color: #262626;
    color: #ffffff;
    border: 1px solid #3a3a3a;
    border-radius: 6px;
    padding: 4px;
}
QLineEdit:focus, QPlainTextEdit:focus {
    border-color: #24493E;
}
QMenu {
    background-color: #262626;
    color: #ffffff;
    border: 1px solid #3a3a3a;
    padding: 4px;
    border-radius: 6px;
}
QMenu::item {
    padding: 6px 18px;
}
QMenu::item:selected {
    background-color: #24493E;
}
QMenu::separator {
    height: 1px;
    background: #3a3a3a;
    margin: 4px 8px;
}
QToolTip {
    background-color: #242424;
    color: #ffffff;
    border: 1px solid #333333;
    padding: 4px;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: transparent;
    width: 8px;
    height: 8px;
    margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #3a3a3a;
    border-radius: 4px;
    min-height: 20px;
    min-width: 20px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
    background: #24493E;
}
QScrollBar::add-line, QScrollBar::sub-line {
    height: 0;
    width: 0;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
}
"""


def stylesheet() -> str:
    return STYLESHEET


def _text_for(color) -> str:
    """Black or white, whichever reads on ``color``."""
    # Rec. 709 luma: green counts most, blue least, as the eye weighs them.
    luma = 0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()
    return "#000000" if luma > 0.55 else "#ffffff"


def button_sheet(color: str) -> str:
    """A shortcut button's own stylesheet for a custom colour, or "" for none.

    Only colours are set here; padding and radius still come from the panel's
    sheet. The drop-target rules are repeated because a widget's own sheet wins
    over its parent's, and without them a coloured button would lose its drag
    marker.
    """
    if not color:
        return ""
    base = qt.QtGui.QColor(color)
    if not base.isValid():
        return ""
    hover = base.lighter(125).name()
    pressed = base.darker(125).name()
    border = base.darker(140).name()
    return f"""
QPushButton#shortcutButton {{
    background-color: {base.name()};
    color: {_text_for(base)};
    border: 1px solid {border};
}}
QPushButton#shortcutButton:hover {{
    background-color: {hover};
    border-color: #ffffff;
}}
QPushButton#shortcutButton:pressed {{
    background-color: {pressed};
}}
QPushButton#shortcutButton[dropTarget="before"] {{
    border-left: 3px solid {DROP_MARK};
}}
QPushButton#shortcutButton[dropTarget="after"] {{
    border-right: 3px solid {DROP_MARK};
}}
"""


def swatch(color: str, size: int = 14):
    """A small filled square for menus, or an empty frame for "no colour"."""
    pixmap = qt.QtGui.QPixmap(size, size)
    pixmap.fill(qt.QtGui.QColor(0, 0, 0, 0))
    painter = qt.QtGui.QPainter(pixmap)
    try:
        painter.setPen(qt.QtGui.QColor("#8a8a8a"))
        if color:
            painter.setBrush(qt.QtGui.QColor(color))
        painter.drawRect(0, 0, size - 1, size - 1)
    finally:
        painter.end()
    return qt.QtGui.QIcon(pixmap)


def repolish(widget) -> None:
    """Re-apply the stylesheet after a dynamic property used in it changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def build_header(title: str, subtitle: str):
    """The header block for the dialogs: tool name and one line of purpose."""
    frame = qt.QtWidgets.QFrame()
    frame.setObjectName("headerFrame")
    layout = qt.QtWidgets.QVBoxLayout(frame)
    layout.setContentsMargins(12, 8, 12, 8)
    layout.setSpacing(4)

    title_label = qt.QtWidgets.QLabel(title)
    title_label.setObjectName("titleLabel")
    title_label.setAlignment(qt.ALIGN_CENTER)
    layout.addWidget(title_label)

    subtitle_label = qt.QtWidgets.QLabel(subtitle)
    subtitle_label.setObjectName("subtitleLabel")
    subtitle_label.setAlignment(qt.ALIGN_CENTER)
    subtitle_label.setWordWrap(True)
    layout.addWidget(subtitle_label)
    return frame


def apply(widget) -> None:
    """Dress a widget and its children in the toolset palette."""
    widget.setStyleSheet(stylesheet())


def overlay_sheet(background: int) -> str:
    """Panel rules for the overlay window, on top of the normal stylesheet.

    ``background`` is the percent of the usual background left showing. At 0
    the background is not painted at all, which on Windows also lets clicks in
    the gaps between buttons fall through to Maya underneath; any alpha above
    zero catches them. Buttons, headings and the status line stay solid, or
    they would be unreadable over a busy viewport.
    """
    alpha = round(255 * max(0, min(100, background)) / 100)
    fill = f"rgba(30, 30, 30, {alpha})"
    return stylesheet() + f"""
QWidget#MayaShortcutsPanel,
QScrollArea,
QScrollArea > QWidget#qt_scrollarea_viewport,
QWidget#buttonCanvas {{
    background-color: {fill};
}}
QLabel#groupLabel {{
    background-color: #1e1e1e;
    border-radius: 3px;
    padding: 1px 5px;
}}
QLabel#moveGrip, QLabel#resizeGrip {{
    background-color: #262626;
    color: #8f8f8f;
    border: 1px solid #333333;
    border-radius: 4px;
    padding: 0;
    font-size: 13px;
}}
QLabel#moveGrip:hover, QLabel#resizeGrip:hover {{
    color: #ffffff;
    border-color: #24493E;
}}
"""
