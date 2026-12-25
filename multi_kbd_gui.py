#!/usr/bin/env python3
"""PySide6 GUI for multi_kbd_controller with live keyboard identification."""

from __future__ import annotations

import os
from pathlib import Path
import selectors
import sys
import threading
import time

import evdev
from evdev import ecodes as e
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from multi_kbd_controller import (
    HAT,
    PROFILES,
    STICKS,
    TRIGGERS,
    ControllerWorker,
    DeviceInfo,
    GamepadBridgeWorker,
    list_input_devices,
)

HIGHLIGHT_MS = 1200


class KeyboardMonitorThread(QThread):
    """Passively monitors ungrabbed keyboards and controllers so any input highlights them."""

    key_activity = Signal(str, str)  # (device_path, input_label)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._paths_lock = threading.Lock()
        self._paths: set[str] = set()
        self._dirty = threading.Event()

    def set_paths(self, paths: list[str]) -> None:
        with self._paths_lock:
            self._paths = set(paths)
        self._dirty.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._dirty.set()

    def _event_label(self, ev_type: int, code: int) -> str:
        if ev_type == e.EV_KEY:
            name = e.KEY.get(code) or e.BTN.get(code)
            if isinstance(name, list):
                return name[0]
            return name or f"BTN_{code}"
        name = e.ABS.get(code)
        if isinstance(name, list):
            return name[0]
        return name or f"ABS_{code}"

    def _close_devices(
        self,
        selector: selectors.BaseSelector,
        open_devs: dict[str, evdev.InputDevice],
    ) -> None:
        for path in list(open_devs.keys()):
            dev = open_devs.pop(path)
            try:
                selector.unregister(dev)
            except (KeyError, ValueError, OSError):
                pass
            try:
                dev.close()
            except OSError:
                pass

    def run(self) -> None:
        open_devs: dict[str, evdev.InputDevice] = {}
        abs_ranges: dict[str, dict[int, tuple[int, int, int]]] = {}  # path -> {axis: (min, center, max)}
        with selectors.DefaultSelector() as selector:
            try:
                while not self._stop_event.is_set():
                    if self._dirty.is_set():
                        self._dirty.clear()
                        with self._paths_lock:
                            desired = set(self._paths)

                        # Close removed devices.
                        for path in list(open_devs.keys()):
                            if path not in desired:
                                dev = open_devs.pop(path)
                                abs_ranges.pop(path, None)
                                try:
                                    selector.unregister(dev)
                                except (KeyError, ValueError, OSError):
                                    pass
                                try:
                                    dev.close()
                                except OSError:
                                    pass

                        # Open newly added devices.
                        for path in desired:
                            if path in open_devs:
                                continue
                            try:
                                dev = evdev.InputDevice(path)
                                ranges: dict[int, tuple[int, int, int]] = {}
                                for axis, info in dev.capabilities(absinfo=True).get(e.EV_ABS, ()):
                                    if axis in STICKS + TRIGGERS + HAT:
                                        center = 0 if axis in TRIGGERS else (info.min + info.max) // 2
                                        ranges[axis] = (info.min, center, info.max)
                                abs_ranges[path] = ranges
                                selector.register(dev, selectors.EVENT_READ, data=path)
                                open_devs[path] = dev
                            except OSError:
                                continue

                    if not open_devs:
                        self._dirty.wait(timeout=0.15)
                        continue

                    try:
                        ready = selector.select(timeout=0.15)
                    except (OSError, ValueError):
                        self._dirty.set()
                        continue

                    for key, _ in ready:
                        dev = key.fileobj
                        path = key.data
                        try:
                            events = dev.read()
                        except BlockingIOError:
                            continue
                        except OSError:
                            open_devs.pop(path, None)
                            abs_ranges.pop(path, None)
                            try:
                                selector.unregister(dev)
                            except (KeyError, ValueError, OSError):
                                pass
                            try:
                                dev.close()
                            except OSError:
                                pass
                            continue

                        ranges = abs_ranges.get(path, {})
                        for event in events:
                            if event.type == e.EV_KEY and event.value == 1:
                                self.key_activity.emit(path, self._event_label(e.EV_KEY, event.code))
                            elif event.type == e.EV_ABS and event.code in ranges:
                                amin, center, amax = ranges[event.code]
                                span = max(1, amax - amin)
                                if event.code in HAT and event.value != 0:
                                    self.key_activity.emit(path, self._event_label(e.EV_ABS, event.code))
                                elif event.code in TRIGGERS and (event.value - amin) > span * 0.25:
                                    self.key_activity.emit(path, self._event_label(e.EV_ABS, event.code))
                                elif event.code in STICKS and abs(event.value - center) > span * 0.25:
                                    self.key_activity.emit(path, self._event_label(e.EV_ABS, event.code))
            finally:
                self._close_devices(selector, open_devs)


class ControllerThread(QThread):
    """Wraps ControllerWorker (keyboard) or GamepadBridgeWorker (controller) in a Qt thread."""

    status_changed = Signal(str, str)  # (state, detail)
    log_message = Signal(str)

    def __init__(
        self,
        dev_info: DeviceInfo,
        name: str,
        profile: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        worker_cls = GamepadBridgeWorker if dev_info.kind == "gamepad" else ControllerWorker
        self.worker = worker_cls(
            dev_info.path,
            name=name,
            profile=profile,
            on_status=lambda state, detail: self.status_changed.emit(state, detail),
            on_log=lambda msg: self.log_message.emit(msg),
        )

    def run(self) -> None:
        self.worker.run()

    def stop(self) -> None:
        self.worker.stop()

    def toggle_mode(self) -> None:
        self.worker.toggle_mode()


class PlayerRowWidget(QFrame):
    """UI card representing one keyboard or controller -> virtual gamepad slot."""

    running_changed = Signal(str, bool)  # (device_path, is_running)
    remove_requested = Signal(object)  # (self)
    log_message = Signal(str)

    def __init__(
        self,
        kbd: DeviceInfo,
        default_name: str,
        default_profile: str = "x360",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.kbd = kbd
        self.is_gamepad = kbd.kind == "gamepad"
        self._thread: ControllerThread | None = None
        self._state = "stopped"

        self.setObjectName("PlayerRow")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        # Left: editable controller name + device path
        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        self.name_edit = QLineEdit(default_name)
        self.name_edit.setPlaceholderText("Virtual controller name")
        self.name_edit.setMinimumWidth(160)
        kind_tag = "Controller" if self.is_gamepad else "Keyboard"
        kbd_label = QLabel(f"[{kind_tag}] {kbd.name}  ({kbd.path})")
        kbd_label.setObjectName("MutedLabel")
        info_col.addWidget(self.name_edit)
        info_col.addWidget(kbd_label)
        layout.addLayout(info_col, stretch=2)

        # Profile selector
        self.profile_combo = QComboBox()
        for prof in PROFILES:
            self.profile_combo.addItem(prof, prof)
        idx = self.profile_combo.findData(default_profile)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.setToolTip(
            "x360: Xbox 360 (045e:028e), best for Blur & XInput games\n"
            "tekken: Xbox 360 (D-pad only for keyboards)\n"
            "sony: DualShock 4 v2 (054c:09cc)"
        )
        layout.addWidget(self.profile_combo)

        # Status badge
        self.status_badge = QLabel("STOPPED")
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_badge.setMinimumWidth(112)
        self.status_badge.setObjectName("StatusBadge")
        layout.addWidget(self.status_badge)

        # Toggle Gamepad / Passthrough (keyboard only)
        self.mode_btn = QPushButton("Passthrough")
        self.mode_btn.setEnabled(False)
        self.mode_btn.setVisible(not self.is_gamepad)
        self.mode_btn.setToolTip(
            "Switch between Gamepad and Passthrough mode (same as F10/NumLock).\n"
            "Keeps the virtual XInput slot reserved; click Stop to remove it."
        )
        self.mode_btn.clicked.connect(self._on_toggle_mode)
        layout.addWidget(self.mode_btn)

        # Start / Stop
        self.start_btn = QPushButton("Start")
        self.start_btn.setMinimumWidth(72)
        self.start_btn.clicked.connect(self._on_start_stop)
        layout.addWidget(self.start_btn)

        # Remove
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.clicked.connect(self._on_remove)
        layout.addWidget(self.remove_btn)

        self._apply_state("stopped")

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def _apply_state(self, state: str, detail: str = "") -> None:
        self._state = state
        if state == "gamepad":
            self.status_badge.setText("GAMEPAD")
            self.status_badge.setStyleSheet(
                "background:#166534; color:#dcfce7; border-radius:6px; padding:4px 8px; font-weight:600;"
            )
            self.mode_btn.setText("To Passthrough")
            self.mode_btn.setEnabled(True)
            self.start_btn.setText("Stop")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "bridged":
            self.status_badge.setText("BRIDGED")
            self.status_badge.setStyleSheet(
                "background:#0369a1; color:#e0f2fe; border-radius:6px; padding:4px 8px; font-weight:600;"
            )
            self.mode_btn.setEnabled(False)
            self.start_btn.setText("Stop")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "passthrough":
            self.status_badge.setText("PASSTHROUGH")
            self.status_badge.setStyleSheet(
                "background:#92400e; color:#fef3c7; border-radius:6px; padding:4px 8px; font-weight:600;"
            )
            self.mode_btn.setText("To Gamepad")
            self.mode_btn.setEnabled(True)
            self.start_btn.setText("Stop")
            self.name_edit.setEnabled(False)
            self.profile_combo.setEnabled(False)
        elif state == "error":
            self.status_badge.setText("ERROR")
            self.status_badge.setStyleSheet(
                "background:#991b1b; color:#fee2e2; border-radius:6px; padding:4px 8px; font-weight:600;"
            )
            if detail:
                self.status_badge.setToolTip(detail)
            self.mode_btn.setEnabled(False)
            self.start_btn.setText("Start")
            self.name_edit.setEnabled(True)
            self.profile_combo.setEnabled(True)
        else:
            self.status_badge.setText("STOPPED")
            self.status_badge.setStyleSheet(
                "background:#374151; color:#e5e7eb; border-radius:6px; padding:4px 8px; font-weight:600;"
            )
            self.mode_btn.setText("Passthrough")
            self.mode_btn.setEnabled(False)
            self.start_btn.setText("Start")
            self.name_edit.setEnabled(True)
            self.profile_combo.setEnabled(True)

    def start(self) -> None:
        if self.is_running():
            return
        name = self.name_edit.text().strip() or f"Virtual Pad ({self.kbd.path})"
        profile = str(self.profile_combo.currentData())

        self.running_changed.emit(self.kbd.path, True)
        thread = ControllerThread(self.kbd, name, profile, self)
        thread.status_changed.connect(self._on_status_changed)
        thread.log_message.connect(self.log_message.emit)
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
        self.running_changed.emit(self.kbd.path, False)

    def _on_remove(self) -> None:
        if self.is_running():
            self.stop(wait=True)
        self.remove_requested.emit(self)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Keyboards as Gamepads")
        icon_path = Path(__file__).resolve().parent / "assets" / "icon.svg"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(880, 620)

        self._keyboards: list[DeviceInfo] = []
        self._row_by_path: dict[str, int] = {}
        self._last_hit: dict[str, float] = {}
        self._player_rows: list[PlayerRowWidget] = []
        self._running_paths: set[str] = set()
        self._next_player_num = 1

        self._monitor = KeyboardMonitorThread(self)
        self._monitor.key_activity.connect(self._on_key_activity)
        self._monitor.start()

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(120)
        self._fade_timer.timeout.connect(self._update_highlights)
        self._fade_timer.start()

        self._build_ui()
        self._apply_styles()
        self.refresh_keyboards()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Permission warning banner (shown only when access is missing)
        self.perm_banner = QLabel()
        self.perm_banner.setObjectName("PermBanner")
        self.perm_banner.setWordWrap(True)
        self.perm_banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.perm_banner.setVisible(False)
        root.addWidget(self.perm_banner)

        splitter = QSplitter(Qt.Orientation.Vertical)
        root.addWidget(splitter, stretch=1)

        # --- Top section: Detected Keyboards & Controllers ---
        kbd_container = QWidget()
        kbd_layout = QVBoxLayout(kbd_container)
        kbd_layout.setContentsMargins(0, 0, 0, 0)
        kbd_layout.setSpacing(6)

        kbd_header = QHBoxLayout()
        title_lbl = QLabel("Detected Keyboards & Controllers")
        title_lbl.setObjectName("SectionTitle")
        hint_lbl = QLabel("Press any key/button or move a stick to light up its row")
        hint_lbl.setObjectName("MutedLabel")
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_keyboards)
        self.add_btn = QPushButton("Add as Player")
        self.add_btn.clicked.connect(self._add_selected_keyboard)
        kbd_header.addWidget(title_lbl)
        kbd_header.addWidget(hint_lbl)
        kbd_header.addStretch(1)
        kbd_header.addWidget(self.refresh_btn)
        kbd_header.addWidget(self.add_btn)
        kbd_layout.addLayout(kbd_header)

        self.kbd_table = QTableWidget(0, 5)
        self.kbd_table.setHorizontalHeaderLabels(["Activity", "Type", "Device", "Event Path", "ID Symlink"])
        self.kbd_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.kbd_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.kbd_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.kbd_table.verticalHeader().setVisible(False)
        self.kbd_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.kbd_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.kbd_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.kbd_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.kbd_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.kbd_table.itemDoubleClicked.connect(lambda _: self._add_selected_keyboard())
        kbd_layout.addWidget(self.kbd_table)
        splitter.addWidget(kbd_container)

        # --- Middle section: Player Slots ---
        players_container = QWidget()
        players_layout = QVBoxLayout(players_container)
        players_layout.setContentsMargins(0, 6, 0, 0)
        players_layout.setSpacing(6)

        players_header = QHBoxLayout()
        players_title = QLabel("Players")
        players_title.setObjectName("SectionTitle")
        players_hint = QLabel("Keyboards: F10/NumLock toggles passthrough • Stop removes a virtual pad")
        players_hint.setObjectName("MutedLabel")
        players_header.addWidget(players_title)
        players_header.addWidget(players_hint)
        players_header.addStretch(1)
        players_layout.addLayout(players_header)

        self.players_scroll = QScrollArea()
        self.players_scroll.setWidgetResizable(True)
        self.players_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.players_inner = QWidget()
        self.players_list_layout = QVBoxLayout(self.players_inner)
        self.players_list_layout.setContentsMargins(0, 0, 0, 0)
        self.players_list_layout.setSpacing(6)
        self.empty_players_lbl = QLabel('No players added yet. Select a keyboard or controller above and click "Add as Player" (or double-click it).')
        self.empty_players_lbl.setObjectName("MutedLabel")
        self.empty_players_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.players_list_layout.addWidget(self.empty_players_lbl)
        self.players_list_layout.addStretch(1)
        self.players_scroll.setWidget(self.players_inner)
        players_layout.addWidget(self.players_scroll)
        splitter.addWidget(players_container)

        # --- Bottom section: Log ---
        log_container = QWidget()
        log_layout = QVBoxLayout(log_container)
        log_layout.setContentsMargins(0, 6, 0, 0)
        log_layout.setSpacing(4)
        log_title = QLabel("Log")
        log_title.setObjectName("SectionTitle")
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(300)
        log_layout.addWidget(log_title)
        log_layout.addWidget(self.log_view)
        splitter.addWidget(log_container)

        splitter.setSizes([210, 220, 120])

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            #SectionTitle {
                font-size: 14px;
                font-weight: 700;
            }
            #MutedLabel {
                color: #9ca3af;
                font-size: 12px;
            }
            #PermBanner {
                background: #78350f;
                color: #fef3c7;
                border: 1px solid #d97706;
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 12px;
            }
            #PlayerRow {
                border: 1px solid palette(mid);
                border-radius: 8px;
            }
            """
        )

    def _append_log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)

    def _check_permissions(self, denied_events: list[str]) -> None:
        uinput_ok = os.access("/dev/uinput", os.R_OK | os.W_OK)
        issues: list[str] = []
        if denied_events:
            issues.append(f"Cannot read {len(denied_events)} /dev/input/event* device(s).")
        if not uinput_ok:
            issues.append("No read/write access to /dev/uinput.")

        if issues:
            cmd = (
                'sudo usermod -aG input "$USER" && '
                "echo 'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\", OPTIONS+=\"static_node=uinput\"' "
                "| sudo tee /etc/udev/rules.d/99-uinput.rules && "
                "sudo udevadm control --reload-rules && sudo udevadm trigger"
            )
            self.perm_banner.setText(
                "Permission needed (no-sudo mode): "
                + " ".join(issues)
                + f"\nRun once, then log out and back in:\n{cmd}"
            )
            self.perm_banner.setVisible(True)
        else:
            self.perm_banner.setVisible(False)

    def _sync_monitor_paths(self) -> None:
        paths = [k.path for k in self._keyboards if k.path not in self._running_paths]
        self._monitor.set_paths(paths)

    def refresh_keyboards(self) -> None:
        devices, denied = list_input_devices()
        self._keyboards = devices
        self._row_by_path.clear()
        self._check_permissions(denied)

        self.kbd_table.setRowCount(len(devices))
        for row, dev in enumerate(devices):
            self._row_by_path[dev.path] = row
            act_item = QTableWidgetItem("Idle")
            act_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            type_label = "Controller" if dev.kind == "gamepad" else "Keyboard"
            type_item = QTableWidgetItem(type_label)
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.kbd_table.setItem(row, 0, act_item)
            self.kbd_table.setItem(row, 1, type_item)
            self.kbd_table.setItem(row, 2, QTableWidgetItem(dev.name))
            self.kbd_table.setItem(row, 3, QTableWidgetItem(dev.path))
            self.kbd_table.setItem(row, 4, QTableWidgetItem(dev.by_id or "—"))

        kbd_count = sum(1 for d in devices if d.kind == "keyboard")
        pad_count = sum(1 for d in devices if d.kind == "gamepad")
        self._sync_monitor_paths()
        self._append_log(f"Detected {kbd_count} keyboard(s) and {pad_count} controller(s).")

    def _on_key_activity(self, path: str, key_label: str) -> None:
        row = self._row_by_path.get(path)
        if row is None:
            return
        self._last_hit[path] = time.monotonic()
        act_item = self.kbd_table.item(row, 0)
        if act_item is not None:
            act_item.setText(f"● {key_label}")
        self._paint_row(row, active=True)

    def _paint_row(self, row: int, active: bool) -> None:
        bg = QColor("#15803d") if active else QColor(0, 0, 0, 0)
        fg = QColor("#ecfdf5") if active else QColor()
        for col in range(self.kbd_table.columnCount()):
            item = self.kbd_table.item(row, col)
            if item is None:
                continue
            item.setBackground(bg)
            if active:
                item.setForeground(fg)
            else:
                item.setData(Qt.ItemDataRole.ForegroundRole, None)

    def _update_highlights(self) -> None:
        now = time.monotonic()
        expired: list[str] = []
        for path, ts in self._last_hit.items():
            if (now - ts) * 1000 >= HIGHLIGHT_MS:
                expired.append(path)
        for path in expired:
            self._last_hit.pop(path, None)
            row = self._row_by_path.get(path)
            if row is not None:
                act_item = self.kbd_table.item(row, 0)
                if act_item is not None:
                    act_item.setText("Idle")
                self._paint_row(row, active=False)

    def _add_selected_keyboard(self) -> None:
        row = self.kbd_table.currentRow()
        if row < 0 or row >= len(self._keyboards):
            QMessageBox.information(self, "No Device Selected", "Select a keyboard or controller from the list first.")
            return
        dev = self._keyboards[row]
        if any(p.kbd.path == dev.path for p in self._player_rows):
            self._append_log(f"Device {dev.path} is already added as a player.")
            return

        default_name = f"Virtual X360 P{self._next_player_num}"
        self._next_player_num += 1

        player = PlayerRowWidget(dev, default_name=default_name, default_profile="x360", parent=self)
        player.running_changed.connect(self._on_player_running_changed)
        player.remove_requested.connect(self._on_remove_player)
        player.log_message.connect(self._append_log)

        self._player_rows.append(player)
        self.empty_players_lbl.setVisible(False)
        self.players_list_layout.insertWidget(self.players_list_layout.count() - 1, player)
        self._append_log(f"Added {default_name} using {dev.name} ({dev.path}).")

    def _on_player_running_changed(self, path: str, is_running: bool) -> None:
        if is_running:
            self._running_paths.add(path)
        else:
            self._running_paths.discard(path)
        self._sync_monitor_paths()

    def _on_remove_player(self, player: PlayerRowWidget) -> None:
        if player in self._player_rows:
            self._player_rows.remove(player)
        self.players_list_layout.removeWidget(player)
        player.deleteLater()
        self._running_paths.discard(player.kbd.path)
        self._sync_monitor_paths()
        if not self._player_rows:
            self.empty_players_lbl.setVisible(True)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._fade_timer.stop()
        for player in list(self._player_rows):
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
