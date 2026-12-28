"""Interactive 2D controller button mapping dialog with Xbox & PlayStation labels."""

from __future__ import annotations

from dataclasses import dataclass
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import (
    DEFAULT_BINDINGS,
    DEFAULT_TOGGLE_KEYS,
    format_key_name,
)


@dataclass(frozen=True)
class ControlRegion:
    action: str
    label: str  # Dual Xbox / PlayStation label shown on the 2D controller
    rect: QRectF
    shape: str  # "circle" | "pill" | "dpad" | "trigger"
    accent: str


# Layout coordinates live in a 760x440 virtual canvas with generous spacing
# so every control sits cleanly inside the controller silhouette.
CANVAS_W = 760.0
CANVAS_H = 440.0

CONTROL_REGIONS: tuple[ControlRegion, ...] = (
    # Triggers (top outer)
    ControlRegion("lt", "LT / L2", QRectF(86, 14, 148, 38), "trigger", "#38bdf8"),
    ControlRegion("rt", "RT / R2", QRectF(526, 14, 148, 38), "trigger", "#38bdf8"),
    # Bumpers (top inner)
    ControlRegion("lb", "LB / L1", QRectF(86, 60, 148, 36), "pill", "#818cf8"),
    ControlRegion("rb", "RB / R1", QRectF(526, 60, 148, 36), "pill", "#818cf8"),
    # Center system buttons (inside center panel y=126..244)
    ControlRegion("select", "Back / Share", QRectF(300, 152, 160, 38), "pill", "#94a3b8"),
    ControlRegion("start", "Start / Opt", QRectF(300, 198, 160, 38), "pill", "#94a3b8"),
    # D-pad (left cross, x=84..244)
    ControlRegion("up", "▲", QRectF(138, 134, 52, 52), "dpad", "#cbd5e1"),
    ControlRegion("down", "▼", QRectF(138, 238, 52, 52), "dpad", "#cbd5e1"),
    ControlRegion("left", "◀", QRectF(84, 186, 52, 52), "dpad", "#cbd5e1"),
    ControlRegion("right", "▶", QRectF(192, 186, 52, 52), "dpad", "#cbd5e1"),
    # Face buttons (right diamond, x=502..686) with dual Xbox / PlayStation markings
    ControlRegion("north", "Y / △", QRectF(564, 126, 60, 60), "circle", "#facc15"),
    ControlRegion("west", "X / □", QRectF(502, 184, 60, 60), "circle", "#3b82f6"),
    ControlRegion("east", "B / ○", QRectF(626, 184, 60, 60), "circle", "#ef4444"),
    ControlRegion("south", "A / ✕", QRectF(564, 242, 60, 60), "circle", "#22c55e"),
    # Right stick (cleanly inside the lower center bridge, y=260..398)
    ControlRegion("rs_up", "▲", QRectF(357, 260, 46, 46), "dpad", "#a78bfa"),
    ControlRegion("rs_down", "▼", QRectF(357, 352, 46, 46), "dpad", "#a78bfa"),
    ControlRegion("rs_left", "◀", QRectF(311, 306, 46, 46), "dpad", "#a78bfa"),
    ControlRegion("rs_right", "▶", QRectF(403, 306, 46, 46), "dpad", "#a78bfa"),
)


_QT_KEY_TO_EVDEV: dict[int, str] = {
    Qt.Key.Key_Return: "KEY_ENTER",
    Qt.Key.Key_Enter: "KEY_KPENTER",
    Qt.Key.Key_Backspace: "KEY_BACKSPACE",
    Qt.Key.Key_Tab: "KEY_TAB",
    Qt.Key.Key_Space: "KEY_SPACE",
    Qt.Key.Key_CapsLock: "KEY_CAPSLOCK",
    Qt.Key.Key_NumLock: "KEY_NUMLOCK",
    Qt.Key.Key_ScrollLock: "KEY_SCROLLLOCK",
    Qt.Key.Key_Pause: "KEY_PAUSE",
    Qt.Key.Key_Insert: "KEY_INSERT",
    Qt.Key.Key_Delete: "KEY_DELETE",
    Qt.Key.Key_Home: "KEY_HOME",
    Qt.Key.Key_End: "KEY_END",
    Qt.Key.Key_PageUp: "KEY_PAGEUP",
    Qt.Key.Key_PageDown: "KEY_PAGEDOWN",
    Qt.Key.Key_Up: "KEY_UP",
    Qt.Key.Key_Down: "KEY_DOWN",
    Qt.Key.Key_Left: "KEY_LEFT",
    Qt.Key.Key_Right: "KEY_RIGHT",
    Qt.Key.Key_Minus: "KEY_MINUS",
    Qt.Key.Key_Equal: "KEY_EQUAL",
    Qt.Key.Key_BracketLeft: "KEY_LEFTBRACE",
    Qt.Key.Key_BracketRight: "KEY_RIGHTBRACE",
    Qt.Key.Key_Backslash: "KEY_BACKSLASH",
    Qt.Key.Key_Semicolon: "KEY_SEMICOLON",
    Qt.Key.Key_Apostrophe: "KEY_APOSTROPHE",
    Qt.Key.Key_Comma: "KEY_COMMA",
    Qt.Key.Key_Period: "KEY_DOT",
    Qt.Key.Key_Slash: "KEY_SLASH",
    Qt.Key.Key_QuoteLeft: "KEY_GRAVE",
}

for _ch in range(ord("A"), ord("Z") + 1):
    _QT_KEY_TO_EVDEV[getattr(Qt.Key, f"Key_{chr(_ch)}")] = f"KEY_{chr(_ch)}"
for _d in range(10):
    _QT_KEY_TO_EVDEV[getattr(Qt.Key, f"Key_{_d}")] = f"KEY_{_d}"
for _fn in range(1, 25):
    _key_attr = getattr(Qt.Key, f"Key_F{_fn}", None)
    if _key_attr is not None:
        _QT_KEY_TO_EVDEV[_key_attr] = f"KEY_F{_fn}"


def qt_event_to_evdev_name(event: QKeyEvent) -> str | None:
    """Convert a QKeyEvent into a canonical KEY_* name."""
    if sys.platform.startswith("linux"):
        from evdev import ecodes as e

        # On Linux X11/Wayland, nativeScanCode - 8 usually equals the exact evdev keycode
        # (distinguishing Left/Right modifiers and Numpad keys accurately).
        scancode = event.nativeScanCode()
        if scancode and scancode >= 8:
            ev_code = scancode - 8
            name = e.KEY.get(ev_code)
            if isinstance(name, list):
                return name[0]
            if isinstance(name, str) and name.startswith("KEY_"):
                return name

    key = event.key()
    if key in _QT_KEY_TO_EVDEV:
        return _QT_KEY_TO_EVDEV[key]
    if key == Qt.Key.Key_Shift:
        return "KEY_LEFTSHIFT"
    if key == Qt.Key.Key_Control:
        return "KEY_LEFTCTRL"
    if key == Qt.Key.Key_Alt:
        return "KEY_LEFTALT"
    return None


class ControllerDiagramWidget(QWidget):
    """Custom-painted 2D controller with clickable dual-label buttons."""

    control_clicked = Signal(str)  # action name

    def __init__(self, bindings: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._bindings = dict(bindings)
        self._hovered: str | None = None
        self._listening: str | None = None
        self.setMinimumSize(600, 320)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_bindings(self, bindings: dict[str, str]) -> None:
        self._bindings = dict(bindings)
        self.update()

    def set_listening(self, action: str | None) -> None:
        self._listening = action
        self.update()

    def _transform(self) -> tuple[float, float, float]:
        scale = min(self.width() / CANVAS_W, self.height() / CANVAS_H)
        ox = (self.width() - CANVAS_W * scale) / 2.0
        oy = (self.height() - CANVAS_H * scale) / 2.0
        return scale, ox, oy

    def _to_canvas(self, pos: QPointF) -> QPointF:
        scale, ox, oy = self._transform()
        return QPointF((pos.x() - ox) / scale, (pos.y() - oy) / scale)

    def _hit_test(self, pos: QPointF) -> ControlRegion | None:
        pt = self._to_canvas(pos)
        for region in CONTROL_REGIONS:
            if region.rect.contains(pt):
                return region
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        hit = self._hit_test(event.position())
        new_hover = hit.action if hit is not None else None
        if new_hover != self._hovered:
            self._hovered = new_hover
            self.update()
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if hit is not None else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hovered is not None:
            self._hovered = None
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_test(event.position())
            if hit is not None:
                self.control_clicked.emit(hit.action)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        scale, ox, oy = self._transform()
        painter.translate(ox, oy)
        painter.scale(scale, scale)

        # Controller body silhouette (deep enough in the center to enclose RS cleanly)
        body = QPainterPath()
        body.moveTo(148, 108)
        body.lineTo(612, 108)
        body.cubicTo(695, 108, 736, 198, 722, 304)
        body.cubicTo(712, 372, 662, 396, 616, 376)
        body.cubicTo(570, 356, 534, 412, 492, 414)
        body.lineTo(268, 414)
        body.cubicTo(226, 412, 190, 356, 144, 376)
        body.cubicTo(98, 396, 48, 372, 38, 304)
        body.cubicTo(24, 198, 65, 108, 148, 108)
        body.closeSubpath()

        painter.setBrush(QColor("#162235"))
        painter.setPen(QPen(QColor("#334155"), 2.5))
        painter.drawPath(body)

        # Clean center panel framed between D-pad and face buttons
        painter.setBrush(QColor("#111b2e"))
        painter.setPen(QPen(QColor("#24344d"), 1.5))
        painter.drawRoundedRect(QRectF(280, 124, 200, 122), 14, 14)

        # Legend inside top center
        painter.setFont(QFont("Sans Serif", 9, QFont.Weight.DemiBold))
        painter.setPen(QColor("#64748b"))
        painter.drawText(QRectF(280, 128, 200, 22), Qt.AlignmentFlag.AlignCenter, "XBOX  /  PLAYSTATION")

        # D-pad center hub
        painter.setBrush(QColor("#0f172a"))
        painter.setPen(QPen(QColor("#24344d"), 1.5))
        painter.drawRect(QRectF(138, 186, 52, 52))

        # Right stick center hub (RS label)
        painter.setBrush(QColor("#0f172a"))
        painter.setPen(QPen(QColor("#4c1d95"), 1.5))
        painter.drawEllipse(QRectF(357, 306, 46, 46))
        painter.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
        painter.setPen(QColor("#c4b5fd"))
        painter.drawText(QRectF(357, 306, 46, 46), Qt.AlignmentFlag.AlignCenter, "RS")

        for region in CONTROL_REGIONS:
            self._draw_region(painter, region)

        painter.end()

    def _draw_region(self, painter: QPainter, region: ControlRegion) -> None:
        is_listening = self._listening == region.action
        is_hovered = self._hovered == region.action
        accent = QColor(region.accent)

        if is_listening:
            fill = QColor("#0d3326")
            border = QColor("#22c55e")
            pen_w = 3.0
        elif is_hovered:
            fill = QColor("#1f314d")
            border = accent
            pen_w = 2.5
        else:
            fill = QColor("#0f172a")
            border = accent.darker(135)
            pen_w = 2.0

        painter.setBrush(fill)
        painter.setPen(QPen(border, pen_w))

        r = region.rect
        if region.shape == "circle":
            painter.drawEllipse(r)
        elif region.shape == "trigger":
            painter.drawRoundedRect(r, 12, 12)
        elif region.shape == "dpad":
            painter.drawRoundedRect(r, 8, 8)
        else:
            painter.drawRoundedRect(r, 10, 10)

        key_text = "..." if is_listening else format_key_name(self._bindings.get(region.action))

        if region.shape in ("trigger", "pill"):
            # Side-by-side label + bound key (zero vertical overflow!)
            left_rect = QRectF(r.x() + 12, r.y(), r.width() * 0.58 - 8, r.height())
            right_rect = QRectF(r.x() + r.width() * 0.58, r.y(), r.width() * 0.42 - 10, r.height())
            painter.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
            painter.setPen(QColor("#e2e8f0"))
            painter.drawText(left_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, region.label)
            painter.setFont(QFont("Sans Serif", 10, QFont.Weight.ExtraBold))
            painter.setPen(QColor("#4ade80" if is_listening else "#38bdf8"))
            painter.drawText(right_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, key_text)
        else:
            # Stacked dual marking + bound key
            top_rect = QRectF(r.x() + 2, r.y() + 6, r.width() - 4, r.height() * 0.46)
            bot_rect = QRectF(r.x() + 2, r.y() + r.height() * 0.50, r.width() - 4, r.height() * 0.40)
            label_font_size = 11 if region.shape == "dpad" else 10
            painter.setFont(QFont("Sans Serif", label_font_size, QFont.Weight.Bold))
            painter.setPen(QColor("#f1f5f9"))
            painter.drawText(top_rect, Qt.AlignmentFlag.AlignCenter, region.label)
            painter.setFont(QFont("Sans Serif", 9, QFont.Weight.ExtraBold))
            painter.setPen(QColor("#4ade80" if is_listening else "#38bdf8"))
            painter.drawText(bot_rect, Qt.AlignmentFlag.AlignCenter, key_text)


class MappingDialog(QDialog):
    """Per-player dialog for mapping keyboard keys onto a 2D controller + 2 toggle keys."""

    def __init__(
        self,
        player_name: str,
        bindings: dict[str, str],
        toggle_keys: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Button Mapping — {player_name}")
        self.resize(800, 560)
        self.setModal(True)

        self._bindings = dict(DEFAULT_BINDINGS)
        self._bindings.update(bindings)
        self._toggles = list(toggle_keys[:2])
        while len(self._toggles) < 2:
            self._toggles.append("")

        self._listening_target: str | None = None  # action name or "toggle:0" / "toggle:1"

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        header = QLabel(f"Configure Controls — {player_name}")
        header.setObjectName("DialogTitle")
        sub = QLabel(
            "Click any button on the controller (or a toggle key below), then press the keyboard key you want. Press Esc to cancel."
        )
        sub.setObjectName("DialogSub")
        sub.setWordWrap(True)
        root.addWidget(header)
        root.addWidget(sub)

        # 2D Controller Canvas Card
        canvas_card = QFrame()
        canvas_card.setObjectName("CanvasCard")
        canvas_layout = QVBoxLayout(canvas_card)
        canvas_layout.setContentsMargins(12, 10, 12, 10)
        self.diagram = ControllerDiagramWidget(self._bindings, self)
        self.diagram.control_clicked.connect(self._start_listen_action)
        canvas_layout.addWidget(self.diagram)
        root.addWidget(canvas_card, stretch=1)

        # Status prompt
        self.status_lbl = QLabel("Click a button to rebind.")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setObjectName("DialogSub")
        root.addWidget(self.status_lbl)

        # Connect / Disconnect Toggle Keys Card
        toggle_card = QFrame()
        toggle_card.setObjectName("ToggleCard")
        toggle_layout = QHBoxLayout(toggle_card)
        toggle_layout.setContentsMargins(14, 10, 14, 10)
        toggle_layout.setSpacing(10)

        toggle_title = QLabel("Connect / Disconnect Keys:")
        toggle_title.setObjectName("ToggleTitle")
        toggle_layout.addWidget(toggle_title)

        self.toggle_btns: list[QPushButton] = []
        for idx in range(2):
            btn = QPushButton()
            btn.setFixedHeight(32)
            btn.setMinimumWidth(132)
            btn.clicked.connect(lambda _=False, i=idx: self._start_listen_toggle(i))
            self.toggle_btns.append(btn)
            toggle_layout.addWidget(btn)

            clear_btn = QPushButton("×")
            clear_btn.setFixedSize(32, 32)
            clear_btn.setToolTip(f"Clear Toggle Key {idx + 1}")
            clear_btn.setObjectName("ClearBtn")
            clear_btn.clicked.connect(lambda _=False, i=idx: self._clear_toggle(i))
            toggle_layout.addWidget(clear_btn)

        toggle_layout.addStretch(1)
        root.addWidget(toggle_card)

        # Footer Buttons
        footer = QHBoxLayout()
        footer.setSpacing(8)
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.setFixedHeight(34)
        reset_btn.setObjectName("DialogSecondaryBtn")
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(reset_btn)
        footer.addStretch(1)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(34)
        cancel_btn.setObjectName("DialogSecondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        save_btn = QPushButton("Save Bindings")
        save_btn.setFixedHeight(34)
        save_btn.setObjectName("DialogPrimaryBtn")
        save_btn.clicked.connect(self.accept)
        footer.addWidget(save_btn)
        root.addLayout(footer)

        self.setStyleSheet(
            """
            QDialog { background-color: #0b1220; color: #e2e8f0; }
            QLabel { background: transparent; border: none; }
            #DialogTitle { font-size: 16px; font-weight: 700; color: #f8fafc; }
            #DialogSub { font-size: 12px; color: #94a3b8; }
            #ToggleTitle { font-size: 12px; font-weight: 700; color: #f1f5f9; }
            #CanvasCard, #ToggleCard {
                background-color: #111b2e;
                border: 1px solid #223047;
                border-radius: 10px;
            }
            #ClearBtn {
                background-color: #1e293b;
                color: #94a3b8;
                border: 1px solid #334155;
                border-radius: 6px;
                font-size: 14px;
            }
            #ClearBtn:hover {
                background-color: #7f1d1d;
                color: #ffffff;
                border-color: #ef4444;
            }
            #DialogSecondaryBtn {
                background-color: #1e293b;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 0 14px;
                font-size: 12px;
            }
            #DialogSecondaryBtn:hover {
                background-color: #273449;
                border-color: #475569;
            }
            #DialogPrimaryBtn {
                background-color: #16a34a;
                color: #ffffff;
                border: 1px solid #22c55e;
                border-radius: 6px;
                padding: 0 16px;
                font-size: 12px;
                font-weight: 600;
            }
            #DialogPrimaryBtn:hover {
                background-color: #15803d;
            }
            """
        )
        self._refresh_toggle_buttons()

    def result_bindings(self) -> tuple[dict[str, str], list[str]]:
        return dict(self._bindings), list(self._toggles)

    def _refresh_toggle_buttons(self) -> None:
        for idx, btn in enumerate(self.toggle_btns):
            target = f"toggle:{idx}"
            if self._listening_target == target:
                btn.setText(f"Toggle {idx + 1}: ...")
                btn.setStyleSheet(
                    "background:#0d3326; color:#4ade80; border:2px solid #22c55e; border-radius:6px; padding:5px 10px; font-weight:700;"
                )
            else:
                label = format_key_name(self._toggles[idx]) if self._toggles[idx] else "None"
                btn.setText(f"Toggle {idx + 1}: {label}")
                btn.setStyleSheet(
                    "background:#0f172a; color:#38bdf8; border:1px solid #334155; border-radius:6px; padding:5px 10px; font-weight:600;"
                )

    def _start_listen_action(self, action: str) -> None:
        self._listening_target = action
        self.diagram.set_listening(action)
        self._refresh_toggle_buttons()
        self.status_lbl.setText(f"Press a keyboard key for '{action}' (Esc to cancel)...")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #4ade80; font-weight: 600;")
        self.setFocus()

    def _start_listen_toggle(self, idx: int) -> None:
        self._listening_target = f"toggle:{idx}"
        self.diagram.set_listening(None)
        self._refresh_toggle_buttons()
        self.status_lbl.setText(f"Press a keyboard key for Connect/Disconnect Toggle {idx + 1} (Esc to cancel)...")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #4ade80; font-weight: 600;")
        self.setFocus()

    def _clear_toggle(self, idx: int) -> None:
        self._toggles[idx] = ""
        if self._listening_target == f"toggle:{idx}":
            self._listening_target = None
        self._refresh_toggle_buttons()

    def _reset_defaults(self) -> None:
        self._bindings = dict(DEFAULT_BINDINGS)
        self._toggles = list(DEFAULT_TOGGLE_KEYS)
        self._listening_target = None
        self.diagram.set_listening(None)
        self.diagram.set_bindings(self._bindings)
        self._refresh_toggle_buttons()
        self.status_lbl.setText("Reset to default bindings.")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if self._listening_target is None:
            super().keyPressEvent(event)
            return

        if event.key() == Qt.Key.Key_Escape:
            self._listening_target = None
            self.diagram.set_listening(None)
            self._refresh_toggle_buttons()
            self.status_lbl.setText("Cancelled. Click a button to rebind.")
            self.status_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
            return

        key_name = qt_event_to_evdev_name(event)
        if not key_name:
            self.status_lbl.setText("Unsupported key — try another key (Esc to cancel).")
            self.status_lbl.setStyleSheet("font-size: 12px; color: #fbbf24;")
            return

        target = self._listening_target
        self._listening_target = None
        self.diagram.set_listening(None)

        if target.startswith("toggle:"):
            idx = int(target.split(":")[1])
            self._toggles[idx] = key_name
            self.status_lbl.setText(f"Set Toggle {idx + 1} to {format_key_name(key_name)}.")
        else:
            self._bindings[target] = key_name
            self.diagram.set_bindings(self._bindings)
            self.status_lbl.setText(f"Mapped '{target}' to {format_key_name(key_name)}.")

        self.status_lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        self._refresh_toggle_buttons()
