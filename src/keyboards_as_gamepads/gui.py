#!/usr/bin/env python3
"""PySide6 GUI for keyboards-as-gamepads with live device identification."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import selectors
import subprocess
import sys
import threading
import time

import evdev
from evdev import ecodes as e
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .backends import get_backend
from .backends.base import DeviceInfo
from .block_dialog import BlockInputsDialog
from .config import (
    PROFILE_NAMES,
    format_key_name,
    load_blocked_inputs,
    load_blocked_replacements,
    load_player_bindings,
    save_blocked_inputs,
    save_blocked_replacements,
    save_player_bindings,
)
from .mapping_dialog import MappingDialog

_BACKEND = get_backend()
HIGHLIGHT_MS = 380


class DeviceMonitorThread(QThread):
    """Passively monitors unassigned keyboards and controllers so any input highlights them."""

    device_activity = Signal(str, str)  # (device_path, input_label)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._monitor = _BACKEND.DeviceMonitor()

    def set_paths(self, paths: list[str]) -> None:
        self._monitor.set_paths(paths)

    def stop(self) -> None:
        self._monitor.stop()

    def run(self) -> None:
        self._monitor.run(lambda path, label: self.device_activity.emit(path, label))


class ControllerThread(QThread):
    """Wraps ControllerWorker (keyboard) or GamepadBridgeWorker (controller) in a Qt thread."""

    status_changed = Signal(str, str)  # (state, detail)
    log_message = Signal(str)
    device_activity = Signal(str, str)  # (device_path, input_label)

    def __init__(
        self,
        dev_info: DeviceInfo,
        name: str,
        profile: str,
        bindings: dict[str, str] | None = None,
        toggle_keys: list[str] | None = None,
        blocked_inputs: list[str] | None = None,
        blocked_replacements: dict[str, str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if dev_info.kind == "gamepad":
            self.worker = _BACKEND.GamepadBridgeWorker(
                dev_info.path,
                name=name,
                profile=profile,
                on_status=lambda state, detail: self.status_changed.emit(state, detail),
                on_log=lambda msg: self.log_message.emit(msg),
                blocked_inputs=blocked_inputs,
                blocked_replacements=blocked_replacements,
                on_activity=lambda path, label: self.device_activity.emit(path, label),
            )
        else:
            self.worker = _BACKEND.ControllerWorker(
                dev_info.path,
                name=name,
                profile=profile,
                on_status=lambda state, detail: self.status_changed.emit(state, detail),
                on_log=lambda msg: self.log_message.emit(msg),
                bindings=bindings,
                toggle_keys=toggle_keys,
                on_activity=lambda path, label: self.device_activity.emit(path, label),
            )

    def run(self) -> None:
        self.worker.run()

    def stop(self) -> None:
        self.worker.stop()

    def toggle_mode(self) -> None:
        self.worker.toggle_mode()


class DeviceCardWidget(QFrame):
    """Selectable card representing one unassigned detected keyboard or controller."""

    add_requested = Signal(object)  # (DeviceInfo)

    def __init__(self, dev: DeviceInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dev = dev
        self._active = False
        self.setObjectName("DeviceCard")
        self.setProperty("active", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setBlurRadius(18)
        self._glow.setOffset(0, 0)
        self._glow.setColor(QColor(251, 191, 36, 130))
        self._glow.setEnabled(False)
        self.setGraphicsEffect(self._glow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(10)

        # Activity dot / key pill
        self.activity_pill = QLabel("Idle")
        self.activity_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity_pill.setFixedWidth(108)
        self.activity_pill.setObjectName("ActivityIdle")
        layout.addWidget(self.activity_pill)

        # Type badge
        is_pad = dev.kind == "gamepad"
        type_badge = QLabel("CONTROLLER" if is_pad else "KEYBOARD")
        type_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        type_badge.setFixedWidth(88)
        type_badge.setObjectName("TypeController" if is_pad else "TypeKeyboard")
        layout.addWidget(type_badge)

        # Device name & details
        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        name_lbl = QLabel(dev.name)
        name_lbl.setObjectName("DeviceName")
        details = dev.path
        if dev.by_id:
            details += f"  •  {dev.by_id}"
        sub_lbl = QLabel(details)
        sub_lbl.setObjectName("DeviceSub")
        text_col.addWidget(name_lbl)
        text_col.addWidget(sub_lbl)
        layout.addLayout(text_col, stretch=1)

        # Add button
        add_btn = QPushButton("+ Add Player")
        add_btn.setObjectName("SecondaryButton")
        add_btn.setFixedWidth(110)
        add_btn.clicked.connect(lambda: self.add_requested.emit(self.dev))
        layout.addWidget(add_btn)

    def set_activity(self, label: str | None) -> None:
        active = label is not None
        if active:
            self.activity_pill.setText(f"● {label}")
            self.activity_pill.setObjectName("ActivityLive")
        else:
            self.activity_pill.setText("Idle")
            self.activity_pill.setObjectName("ActivityIdle")
        self.activity_pill.style().unpolish(self.activity_pill)
        self.activity_pill.style().polish(self.activity_pill)

        if self._active != active:
            self._active = active
            self._glow.setEnabled(active)
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.add_requested.emit(self.dev)
        super().mouseDoubleClickEvent(event)


class PlayerCardWidget(QFrame):
    """Card representing one assigned player slot."""

    running_changed = Signal(str, bool)  # (device_path, is_running)
    remove_requested = Signal(object)  # (self)
    log_message = Signal(str)

    def __init__(
        self,
        dev: DeviceInfo,
        slot_num: int,
        default_name: str,
        default_profile: str = "x360",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.dev = dev
        self.is_gamepad = dev.kind == "gamepad"
        self._config_key = dev.by_id or dev.name
        self._bindings, self._toggle_keys = load_player_bindings(self._config_key)
        self._blocked_inputs = load_blocked_inputs(self._config_key)
        self._blocked_replacements = load_blocked_replacements(self._config_key)
        self._thread: ControllerThread | None = None
        self._state = "stopped"
        self._active = False

        self.setObjectName("PlayerCard")
        self.setProperty("active", False)

        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setBlurRadius(18)
        self._glow.setOffset(0, 0)
        self._glow.setColor(QColor(251, 191, 36, 130))
        self._glow.setEnabled(False)
        self.setGraphicsEffect(self._glow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Player number pill
        slot_pill = QLabel(f"P{slot_num}")
        slot_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        slot_pill.setFixedSize(36, 36)
        slot_pill.setObjectName("SlotBadge")
        layout.addWidget(slot_pill)

        # Left: editable controller name + device subtitle
        info_col = QVBoxLayout()
        info_col.setSpacing(3)
        self.name_edit = QLineEdit(default_name)
        self.name_edit.setPlaceholderText("Virtual controller name")
        self.name_edit.setFixedHeight(28)
        self.name_edit.setMaximumWidth(260)
        self.name_edit.setMinimumWidth(160)
        kind_tag = "Controller" if self.is_gamepad else "Keyboard"
        sub_lbl = QLabel(f"{kind_tag}  •  {dev.name}  ({dev.path})")
        sub_lbl.setObjectName("DeviceSub")
        info_col.addWidget(self.name_edit)
        info_col.addWidget(sub_lbl)
        layout.addLayout(info_col)
        layout.addStretch(1)

        # Right: uniformly aligned controls (all 32px tall)
        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # Profile selector
        self.profile_combo = QComboBox()
        self.profile_combo.setFixedSize(96, 32)
        for prof in PROFILE_NAMES:
            self.profile_combo.addItem(prof, prof)
        idx = self.profile_combo.findData(default_profile)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.setToolTip(
            "x360: Xbox 360 (045e:028e), WASD = D-pad + Left Stick\n"
            "tekken: Xbox 360 (045e:028e), WASD = D-pad only\n"
            "sony: DualShock 4 v2 (054c:09cc)"
        )
        controls.addWidget(self.profile_combo)

        # Status pill
        self.status_badge = QLabel("STOPPED")
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_badge.setFixedSize(104, 32)
        self.status_badge.setObjectName("StatusStopped")
        controls.addWidget(self.status_badge)

        # Configure button mapping (keyboard) or block faulty inputs (controller)
        self.map_btn = QPushButton("Block Keys" if self.is_gamepad else "Map Keys")
        self.map_btn.setObjectName("SecondaryButton")
        self.map_btn.setFixedSize(92, 32)
        self.map_btn.clicked.connect(self._on_open_mapping)
        controls.addWidget(self.map_btn)

        # Toggle Gamepad / Passthrough (keyboard only)
        self.mode_btn = QPushButton("Passthrough")
        self.mode_btn.setObjectName("SecondaryButton")
        self.mode_btn.setFixedSize(108, 32)
        self.mode_btn.setVisible(not self.is_gamepad)
        self.mode_btn.clicked.connect(self._on_toggle_mode)
        controls.addWidget(self.mode_btn)
        self._update_mapping_tooltips()

        # Start / Stop button
        self.start_btn = QPushButton("Start")
        self.start_btn.setFixedSize(74, 32)
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.clicked.connect(self._on_start_stop)
        controls.addWidget(self.start_btn)

        # Remove button
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setFixedSize(76, 32)
        self.remove_btn.setObjectName("DangerGhostButton")
        self.remove_btn.setToolTip("Remove from players and return device to Available Devices")
        self.remove_btn.clicked.connect(self._on_remove)
        controls.addWidget(self.remove_btn)

        layout.addLayout(controls)

        self._apply_state("stopped")

    def set_activity(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._glow.setEnabled(active)
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def _set_badge_style(self, text: str, obj_name: str, tooltip: str = "") -> None:
        self.status_badge.setText(text)
        self.status_badge.setObjectName(obj_name)
        self.status_badge.setToolTip(tooltip)
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

    def _set_start_btn(self, text: str, obj_name: str) -> None:
        self.start_btn.setText(text)
        self.start_btn.setObjectName(obj_name)
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)

    def _update_mapping_tooltips(self) -> None:
        toggles = " / ".join(format_key_name(k) for k in self._toggle_keys if k) or "none"
        self.mode_btn.setToolTip(
            f"Switch between Gamepad and Passthrough mode (toggle keys: {toggles}).\n"
            "Keeps the virtual XInput slot reserved; click Stop to remove it."
        )
        self.map_btn.setToolTip(f"Edit 2D controller keybindings & toggle keys ({toggles})")

    def _on_open_mapping(self) -> None:
        player_name = self.name_edit.text().strip() or self.dev.name
        if self.is_gamepad:
            dlg = BlockInputsDialog(
                player_name,
                self.dev.path,
                self._blocked_inputs,
                blocked_replacements=self._blocked_replacements,
                parent=self,
            )
            if dlg.exec():
                self._blocked_inputs = dlg.result_blocked()
                self._blocked_replacements = dlg.result_replacements()
                save_blocked_inputs(self._config_key, self._blocked_inputs)
                save_blocked_replacements(self._config_key, self._blocked_replacements)
                self.log_message.emit(
                    f"[{player_name}] Saved blocked inputs: {', '.join(self._blocked_inputs) or 'none'}"
                    + (f" (replacements: {self._blocked_replacements})" if self._blocked_replacements else ".")
                )
            return

        dlg = MappingDialog(player_name, self._bindings, self._toggle_keys, parent=self)
        if dlg.exec():
            self._bindings, self._toggle_keys = dlg.result_bindings()
            save_player_bindings(self._config_key, self._bindings, self._toggle_keys)
            self._update_mapping_tooltips()
            toggles = " / ".join(format_key_name(k) for k in self._toggle_keys if k) or "none"
            self.log_message.emit(f"[{player_name}] Saved button bindings (toggle keys: {toggles}).")

    def _apply_state(self, state: str, detail: str = "") -> None:
        self._state = state
        if state == "gamepad":
            self._set_badge_style("GAMEPAD", "StatusGamepad")
            self.mode_btn.setText("Passthrough")
            self.mode_btn.setEnabled(True)
            self.map_btn.setEnabled(False)
            self._set_start_btn("Stop", "StopButton")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "bridged":
            self._set_badge_style("BRIDGED", "StatusBridged")
            self.mode_btn.setEnabled(False)
            self.map_btn.setEnabled(False)
            self._set_start_btn("Stop", "StopButton")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "passthrough":
            self._set_badge_style("PASSTHROUGH", "StatusPassthrough")
            self.mode_btn.setText("To Gamepad")
            self.mode_btn.setEnabled(True)
            self.map_btn.setEnabled(False)
            self._set_start_btn("Stop", "StopButton")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "error":
            self._set_badge_style("ERROR", "StatusError", detail)
            self.mode_btn.setEnabled(False)
            self.map_btn.setEnabled(True)
            self._set_start_btn("Start", "PrimaryButton")
            self.name_edit.setEnabled(True)
            self.profile_combo.setEnabled(True)
        else:
            self._set_badge_style("STOPPED", "StatusStopped")
            self.mode_btn.setText("Passthrough")
            self.mode_btn.setEnabled(False)
            self.map_btn.setEnabled(True)
            self._set_start_btn("Start", "PrimaryButton")
            self.name_edit.setEnabled(True)
            self.profile_combo.setEnabled(True)

    def start(self) -> None:
        if self.is_running():
            return
        name = self.name_edit.text().strip() or f"Virtual Pad ({self.dev.path})"
        profile = str(self.profile_combo.currentData())

        self.running_changed.emit(self.dev.path, True)
        thread = ControllerThread(
            self.dev,
            name,
            profile,
            bindings=self._bindings,
            toggle_keys=self._toggle_keys,
            blocked_inputs=self._blocked_inputs,
            blocked_replacements=self._blocked_replacements,
            parent=self,
        )
        thread.status_changed.connect(self._on_status_changed)
        thread.log_message.connect(self.log_message.emit)
        thread.device_activity.connect(lambda _path, _label: self.window()._on_device_activity(self.dev.path, ""))
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        thread.start()

    def stop(self, wait: bool = False) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.stop()
            if wait:
                self._thread.wait(2000)

    def _on_start_stop(self) -> None:
        if self.is_running():
            self.stop()
        else:
            self.start()

    def _on_toggle_mode(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.toggle_mode()

    def _on_status_changed(self, state: str, detail: str) -> None:
        self._apply_state(state, detail)

    def _on_thread_finished(self) -> None:
        if self._state != "error":
            self._apply_state("stopped")
        self._thread = None
        self.running_changed.emit(self.dev.path, False)

    def _on_remove(self) -> None:
        if self.is_running():
            self.stop(wait=True)
        self.remove_requested.emit(self)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Keyboards as Gamepads")
        self._icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.svg"
        if not self._icon_path.exists():
            self._icon_path = Path(__file__).resolve().parent / "assets" / "icon.svg"
        if self._icon_path.exists():
            self.setWindowIcon(QIcon(str(self._icon_path)))
        self.resize(980, 660)
        self.setMinimumSize(780, 500)

        self._all_devices: list[DeviceInfo] = []
        self._device_cards: dict[str, DeviceCardWidget] = {}
        self._assigned_paths: set[str] = set()
        self._last_hit: dict[str, float] = {}
        self._player_cards: list[PlayerCardWidget] = []
        self._running_paths: set[str] = set()
        self._next_player_num = 1

        self._monitor = DeviceMonitorThread(self)
        self._monitor.device_activity.connect(self._on_device_activity)
        self._monitor.start()

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(120)
        self._fade_timer.timeout.connect(self._update_highlights)
        self._fade_timer.start()

        self._build_ui()
        self._apply_styles()
        self.refresh_devices()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("AppRoot")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # --- Header Bar ---
        header = QHBoxLayout()
        header.setSpacing(12)

        if self._icon_path.exists():
            logo = QLabel()
            pix = QPixmap(str(self._icon_path)).scaled(
                36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo.setPixmap(pix)
            header.addWidget(logo)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        app_title = QLabel("Keyboards as Gamepads")
        app_title.setObjectName("AppTitle")
        app_sub = QLabel("Map physical keyboards and wired/wireless controllers to virtual X360 or DS4 pads")
        app_sub.setObjectName("AppSubtitle")
        title_col.addWidget(app_title)
        title_col.addWidget(app_sub)
        header.addLayout(title_col, stretch=1)

        self.summary_pill = QLabel("0 available • 0 players")
        self.summary_pill.setObjectName("SummaryPill")
        header.addWidget(self.summary_pill)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("SecondaryButton")
        self.refresh_btn.setFixedWidth(90)
        self.refresh_btn.clicked.connect(self.refresh_devices)
        header.addWidget(self.refresh_btn)

        root.addLayout(header)

        # --- Permission Banner ---
        self.perm_banner = QFrame()
        self.perm_banner.setObjectName("PermBanner")
        perm_layout = QHBoxLayout(self.perm_banner)
        perm_layout.setContentsMargins(10, 8, 10, 8)
        perm_layout.setSpacing(10)
        self.perm_label = QLabel()
        self.perm_label.setWordWrap(True)
        self.perm_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.perm_label.setStyleSheet("background: transparent; border: none; color: #fde68a;")
        perm_layout.addWidget(self.perm_label, stretch=1)
        self.fix_perm_btn = QPushButton("Fix Permissions")
        self.fix_perm_btn.setObjectName("PrimaryButton")
        self.fix_perm_btn.setFixedHeight(32)
        self.fix_perm_btn.clicked.connect(self._fix_permissions_clicked)
        self.fix_perm_btn.setVisible(sys.platform.startswith("linux"))
        perm_layout.addWidget(self.fix_perm_btn)
        self.perm_banner.setVisible(False)
        root.addWidget(self.perm_banner)

        # --- Vertical Splitter ---
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(8)
        root.addWidget(splitter, stretch=1)

        # --- Available Devices Section ---
        avail_card = QFrame()
        avail_card.setObjectName("SectionCard")
        avail_layout = QVBoxLayout(avail_card)
        avail_layout.setContentsMargins(14, 12, 14, 12)
        avail_layout.setSpacing(8)

        avail_header = QHBoxLayout()
        avail_title = QLabel("Available Devices")
        avail_title.setObjectName("SectionTitle")
        avail_hint = QLabel("Press any key, button, or move a stick to light it up • Added devices move to Players")
        avail_hint.setObjectName("SectionHint")
        avail_header.addWidget(avail_title)
        avail_header.addWidget(avail_hint)
        avail_header.addStretch(1)
        avail_layout.addLayout(avail_header)

        self.avail_scroll = QScrollArea()
        self.avail_scroll.setWidgetResizable(True)
        self.avail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.avail_scroll.setObjectName("TransparentScroll")
        self.avail_inner = QWidget()
        self.avail_inner.setObjectName("TransparentInner")
        self.avail_list_layout = QVBoxLayout(self.avail_inner)
        self.avail_list_layout.setContentsMargins(0, 0, 2, 0)
        self.avail_list_layout.setSpacing(6)
        self.empty_avail_lbl = QLabel("No unassigned devices found. Plug in a device or click Refresh.")
        self.empty_avail_lbl.setObjectName("EmptyState")
        self.empty_avail_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avail_list_layout.addWidget(self.empty_avail_lbl)
        self.avail_list_layout.addStretch(1)
        self.avail_scroll.setWidget(self.avail_inner)
        avail_layout.addWidget(self.avail_scroll)
        splitter.addWidget(avail_card)

        # --- Players Section ---
        players_card = QFrame()
        players_card.setObjectName("SectionCard")
        players_layout = QVBoxLayout(players_card)
        players_layout.setContentsMargins(14, 12, 14, 12)
        players_layout.setSpacing(8)

        players_header = QHBoxLayout()
        players_title = QLabel("Players")
        players_title.setObjectName("SectionTitle")
        players_hint = QLabel("Keyboards: F10 / NumLock toggles passthrough • Stop removes virtual pad")
        players_hint.setObjectName("SectionHint")
        players_header.addWidget(players_title)
        players_header.addWidget(players_hint)
        players_header.addStretch(1)
        players_layout.addLayout(players_header)

        self.players_scroll = QScrollArea()
        self.players_scroll.setWidgetResizable(True)
        self.players_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.players_scroll.setObjectName("TransparentScroll")
        self.players_inner = QWidget()
        self.players_inner.setObjectName("TransparentInner")
        self.players_list_layout = QVBoxLayout(self.players_inner)
        self.players_list_layout.setContentsMargins(0, 0, 2, 0)
        self.players_list_layout.setSpacing(6)
        self.empty_players_lbl = QLabel('No players yet. Click "+ Add Player" (or double-click) on a device above.')
        self.empty_players_lbl.setObjectName("EmptyState")
        self.empty_players_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.players_list_layout.addWidget(self.empty_players_lbl)
        self.players_list_layout.addStretch(1)
        self.players_scroll.setWidget(self.players_inner)
        players_layout.addWidget(self.players_scroll)
        splitter.addWidget(players_card)

        # --- Log Section ---
        log_card = QFrame()
        log_card.setObjectName("SectionCard")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(14, 10, 14, 10)
        log_layout.setSpacing(6)

        log_header = QHBoxLayout()
        log_title = QLabel("Activity Log")
        log_title.setObjectName("SectionTitle")
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("GhostButton")
        clear_btn.setFixedWidth(64)
        log_header.addWidget(log_title)
        log_header.addStretch(1)
        log_header.addWidget(clear_btn)
        log_layout.addLayout(log_header)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogConsole")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(300)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        clear_btn.clicked.connect(self.log_view.clear)
        log_layout.addWidget(self.log_view)
        splitter.addWidget(log_card)

        splitter.setSizes([210, 220, 115])
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 1)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            #AppRoot, QMainWindow, QDialog, QMessageBox, QInputDialog {
                background-color: #0b1220;
                color: #e2e8f0;
            }
            QLabel {
                color: #e2e8f0;
                background: transparent;
            }
            #AppTitle {
                font-size: 18px;
                font-weight: 700;
                color: #f8fafc;
            }
            #AppSubtitle {
                font-size: 12px;
                color: #94a3b8;
            }
            #SummaryPill {
                background-color: #162032;
                border: 1px solid #2a3950;
                border-radius: 12px;
                padding: 4px 12px;
                font-size: 12px;
                color: #cbd5e1;
            }
            #SectionCard {
                background-color: #111b2e;
                border: 1px solid #223047;
                border-radius: 10px;
            }
            #SectionTitle {
                font-size: 13px;
                font-weight: 700;
                color: #f1f5f9;
            }
            #SectionHint {
                font-size: 11px;
                color: #64748b;
            }
            #TransparentScroll, #TransparentInner {
                background: transparent;
                border: none;
            }
            #EmptyState {
                color: #64748b;
                font-size: 12px;
                padding: 20px;
                border: 1px dashed #243248;
                border-radius: 8px;
            }
            #DeviceCard {
                background-color: #172338;
                border: 1px solid #26354d;
                border-radius: 8px;
            }
            #DeviceCard:hover {
                border: 1px solid #3b82f6;
                background-color: #1b2942;
            }
            #DeviceCard[active="true"] {
                background-color: #1b273c;
                border: 1px solid #f59e0b;
            }
            #PlayerCard {
                background-color: #172338;
                border: 1px solid #2a3a54;
                border-radius: 8px;
            }
            #PlayerCard[active="true"] {
                background-color: #1b273c;
                border: 1px solid #f59e0b;
            }
            #DeviceName {
                font-size: 13px;
                font-weight: 600;
                color: #f1f5f9;
            }
            #DeviceSub {
                font-size: 11px;
                color: #94a3b8;
            }
            #ActivityIdle {
                background-color: #0f172a;
                color: #64748b;
                border: 1px solid #243248;
                border-radius: 6px;
                padding: 4px 6px;
                font-size: 11px;
                font-weight: 600;
            }
            #ActivityLive {
                background-color: #2a200c;
                color: #fcd34d;
                border: 1px solid #f59e0b;
                border-radius: 6px;
                padding: 4px 6px;
                font-size: 11px;
                font-weight: 700;
            }
            #TypeKeyboard {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 3px 6px;
                font-size: 10px;
                font-weight: 700;
            }
            #TypeController {
                background-color: #0c4a6e;
                color: #bae6fd;
                border: 1px solid #0284c7;
                border-radius: 6px;
                padding: 3px 6px;
                font-size: 10px;
                font-weight: 700;
            }
            #SlotBadge {
                background-color: #0f172a;
                color: #38bdf8;
                border: 1px solid #1e3a5f;
                border-radius: 8px;
                font-size: 13px;
                font-weight: 800;
            }
            #StatusStopped {
                background-color: #1e293b;
                color: #94a3b8;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 11px;
                font-weight: 700;
            }
            #StatusGamepad {
                background-color: #14532d;
                color: #bbf7d0;
                border: 1px solid #22c55e;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 11px;
                font-weight: 700;
            }
            #StatusBridged {
                background-color: #0c4a6e;
                color: #bae6fd;
                border: 1px solid #38bdf8;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 11px;
                font-weight: 700;
            }
            #StatusPassthrough {
                background-color: #78350f;
                color: #fde68a;
                border: 1px solid #f59e0b;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 11px;
                font-weight: 700;
            }
            #StatusError {
                background-color: #7f1d1d;
                color: #fecaca;
                border: 1px solid #ef4444;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 11px;
                font-weight: 700;
            }
            QLineEdit, QComboBox {
                background-color: #0f172a;
                color: #f1f5f9;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 8px;
                font-size: 12px;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #38bdf8;
            }
            QLineEdit:disabled, QComboBox:disabled {
                color: #64748b;
                background-color: #0d1524;
                border-color: #1e293b;
            }
            QComboBox {
                padding-right: 22px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox QAbstractItemView {
                background-color: #0f172a;
                color: #f1f5f9;
                border: 1px solid #334155;
                outline: 0px;
                padding: 4px;
                selection-background-color: #1e3a5f;
                selection-color: #f8fafc;
            }
            QFrame QComboBox QAbstractItemView {
                border-radius: 6px;
            }
            #PrimaryButton {
                background-color: #16a34a;
                color: #ffffff;
                border: 1px solid #22c55e;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            #PrimaryButton:hover {
                background-color: #15803d;
            }
            #StopButton {
                background-color: #334155;
                color: #f8fafc;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            #StopButton:hover {
                background-color: #475569;
            }
            #SecondaryButton {
                background-color: #1e293b;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 500;
            }
            #SecondaryButton:hover {
                background-color: #273449;
                border-color: #475569;
            }
            #SecondaryButton:disabled {
                color: #475569;
                background-color: #131c2b;
                border-color: #1e293b;
            }
            #DangerGhostButton {
                background-color: transparent;
                color: #fca5a5;
                border: 1px solid #4c2329;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 12px;
            }
            #DangerGhostButton:hover {
                background-color: #7f1d1d;
                color: #ffffff;
                border-color: #ef4444;
            }
            #GhostButton {
                background-color: transparent;
                color: #94a3b8;
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 3px 8px;
                font-size: 11px;
            }
            #GhostButton:hover {
                color: #f1f5f9;
                background-color: #1e293b;
            }
            #LogConsole {
                background-color: #090e1a;
                color: #cbd5e1;
                border: 1px solid #1e293b;
                border-radius: 6px;
                font-family: monospace;
                font-size: 11px;
                padding: 4px;
            }
            #PermBanner {
                background-color: #451a03;
                color: #fef3c7;
                border: 1px solid #d97706;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 12px;
            }
            QSplitter::handle {
                background-color: transparent;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
            }
            QScrollBar::handle:vertical {
                background: #2c3e58;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
            """
        )

    def _append_log(self, msg: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {msg}")

    def _update_summary(self) -> None:
        avail_count = len(self._device_cards)
        player_count = len(self._player_cards)
        self.summary_pill.setText(f"{avail_count} available  •  {player_count} player{'s' if player_count != 1 else ''}")

    def _check_permissions(self, denied_events: list[str]) -> None:
        msg = _BACKEND.check_permissions(denied_events)
        if msg:
            self.perm_label.setText(msg)
            self.perm_banner.setVisible(True)
        else:
            self.perm_banner.setVisible(False)

    def _fix_permissions_clicked(self) -> None:
        user = os.environ.get("USER") or os.getlogin()
        cmd = (
            f'usermod -aG input "{user}" && '
            "printf '%s\\n%s\\n' "
            '\'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"\' '
            '\'SUBSYSTEM=="hidraw", GROUP="input", MODE="0660"\' '
            "> /etc/udev/rules.d/99-uinput.rules && "
            "udevadm control --reload-rules && udevadm trigger && modprobe uinput"
        )
        try:
            proc = subprocess.run(
                ["pkexec", "sh", "-c", cmd],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                start_new_session=True,
            )
        except FileNotFoundError:
            proc = None

        if proc is None or proc.returncode != 0:
            # Fallback to a native Qt password dialog + sudo -S (works even without a graphical Polkit agent)
            if proc is not None and proc.returncode == 126 and "dismissed" in (proc.stderr or "").lower():
                self._append_log("Permission setup was cancelled.")
                return
            password, ok = QInputDialog.getText(
                self,
                "Administrator Password Required",
                "Enter your sudo password to configure input permissions:",
                QLineEdit.EchoMode.Password,
            )
            if not ok or not password:
                self._append_log("Permission setup was cancelled.")
                return
            proc = subprocess.run(
                ["sudo", "-S", "sh", "-c", cmd],
                input=password + "\n",
                capture_output=True,
                text=True,
            )

        if proc.returncode == 0:
            self._append_log("Permissions updated. Log out and back in (or reboot) if input devices still require access.")
            QMessageBox.information(
                self,
                "Permissions Updated",
                "Input group and udev rules have been configured.\n\n"
                "Please log out and back in (or reboot if your desktop session keeps background processes alive) for the 'input' group to take effect.",
            )
            self.refresh_devices()
        else:
            err = (proc.stderr or proc.stdout or "").strip()
            QMessageBox.warning(
                self,
                "Permission Setup Failed",
                f"Command exited with code {proc.returncode}.\n{err}",
            )

    def _rebuild_available_list(self) -> None:
        # Clear existing device cards.
        for card in list(self._device_cards.values()):
            self.avail_list_layout.removeWidget(card)
            card.deleteLater()
        self._device_cards.clear()

        available = [d for d in self._all_devices if d.path not in self._assigned_paths]
        for dev in available:
            card = DeviceCardWidget(dev, self)
            card.add_requested.connect(self._add_device_as_player)
            self._device_cards[dev.path] = card
            self.avail_list_layout.insertWidget(self.avail_list_layout.count() - 1, card)

        if not available:
            if self._all_devices:
                self.empty_avail_lbl.setText("All detected devices are assigned to players.")
            else:
                self.empty_avail_lbl.setText("No unassigned devices found. Plug in a device or click Refresh.")
            self.empty_avail_lbl.setVisible(True)
        else:
            self.empty_avail_lbl.setVisible(False)

        self._monitor.set_paths([d.path for d in self._all_devices if d.path not in self._running_paths])
        self._update_summary()

    def refresh_devices(self) -> None:
        devices, denied = _BACKEND.list_input_devices()
        self._all_devices = devices
        self._check_permissions(denied)
        self._rebuild_available_list()

        kbd_count = sum(1 for d in devices if d.kind == "keyboard")
        pad_count = sum(1 for d in devices if d.kind == "gamepad")
        self._append_log(f"Detected {kbd_count} keyboard(s) and {pad_count} controller(s).")

    def _on_device_activity(self, path: str, label: str) -> None:
        matched = False
        card = self._device_cards.get(path)
        if card is not None:
            card.set_activity(label)
            matched = True
        for player in self._player_cards:
            if player.dev.path == path:
                if label and label in player._blocked_inputs:
                    continue
                player.set_activity(True)
                matched = True
        if matched:
            self._last_hit[path] = time.monotonic()

    def _update_highlights(self) -> None:
        now = time.monotonic()
        expired = [path for path, ts in self._last_hit.items() if (now - ts) * 1000 >= HIGHLIGHT_MS]
        for path in expired:
            self._last_hit.pop(path, None)
            card = self._device_cards.get(path)
            if card is not None:
                card.set_activity(None)
            for player in self._player_cards:
                if player.dev.path == path:
                    player.set_activity(False)

    def _add_device_as_player(self, dev: DeviceInfo) -> None:
        if dev.path in self._assigned_paths:
            return
        self._assigned_paths.add(dev.path)
        self._last_hit.pop(dev.path, None)

        slot_num = self._next_player_num
        self._next_player_num += 1
        default_name = f"Virtual X360 P{slot_num}"

        player = PlayerCardWidget(dev, slot_num=slot_num, default_name=default_name, default_profile="x360", parent=self)
        player.running_changed.connect(self._on_player_running_changed)
        player.remove_requested.connect(self._on_remove_player)
        player.log_message.connect(self._append_log)

        self._player_cards.append(player)
        self.empty_players_lbl.setVisible(False)
        self.players_list_layout.insertWidget(self.players_list_layout.count() - 1, player)

        self._rebuild_available_list()
        self._append_log(f"Added {default_name} using {dev.name} ({dev.path}).")

    def _on_player_running_changed(self, path: str, is_running: bool) -> None:
        if is_running:
            self._running_paths.add(path)
        else:
            self._running_paths.discard(path)
        avail_paths = [d.path for d in self._all_devices if d.path not in self._running_paths]
        self._monitor.set_paths(avail_paths)

    def _on_remove_player(self, player: PlayerCardWidget) -> None:
        if player in self._player_cards:
            self._player_cards.remove(player)
        self.players_list_layout.removeWidget(player)
        dev_path = player.dev.path
        dev_name = player.dev.name
        player.deleteLater()

        self._assigned_paths.discard(dev_path)
        self._running_paths.discard(dev_path)
        if not self._player_cards:
            self.empty_players_lbl.setVisible(True)

        self._rebuild_available_list()
        self._append_log(f"Removed {dev_name} ({dev_path}) — returned to Available Devices.")

    def closeEvent(self, event) -> None:  # noqa: N802
        self._fade_timer.stop()
        for player in list(self._player_cards):
            player.stop(wait=True)
        self._monitor.stop()
        self._monitor.wait(2000)
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
