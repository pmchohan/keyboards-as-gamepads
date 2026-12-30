"""Per-controller dialog to detect and block faulty/drifting buttons, triggers, or stick axes."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .backends import get_backend

_BACKEND = get_backend()


class _SingleDeviceListener(QThread):
    input_detected = Signal(str)

    def __init__(self, dev_path: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._monitor = _BACKEND.DeviceMonitor()
        self._monitor.set_paths([dev_path])

    def stop(self) -> None:
        self._monitor.stop()

    def run(self) -> None:
        self._monitor.run(lambda _path, label: self.input_detected.emit(label))


class BlockInputsDialog(QDialog):
    """Lets the user detect (automatically if drifting) and block controller inputs."""

    def __init__(
        self,
        player_name: str,
        dev_path: str,
        blocked_inputs: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Block Faulty Inputs — {player_name}")
        self.resize(520, 420)
        self.setModal(True)

        self._blocked = sorted(set(blocked_inputs))
        self._detected: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        title = QLabel(f"Block Faulty Buttons / Axes — {player_name}")
        title.setObjectName("DialogTitle")
        sub = QLabel(
            "Press a button, pull a trigger, or move a stick (or let a drifting axis trigger automatically). "
            "Confirm below to block it."
        )
        sub.setObjectName("DialogSub")
        sub.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(sub)

        # Live detection card
        detect_card = QFrame()
        detect_card.setObjectName("Card")
        detect_layout = QHBoxLayout(detect_card)
        detect_layout.setContentsMargins(14, 12, 14, 12)
        detect_layout.setSpacing(10)

        self.detected_lbl = QLabel("Listening for input...")
        self.detected_lbl.setObjectName("DetectedLabel")
        detect_layout.addWidget(self.detected_lbl, stretch=1)

        self.block_btn = QPushButton("Block This")
        self.block_btn.setObjectName("PrimaryBtn")
        self.block_btn.setFixedHeight(32)
        self.block_btn.setEnabled(False)
        self.block_btn.clicked.connect(self._block_detected)
        detect_layout.addWidget(self.block_btn)
        root.addWidget(detect_card)

        # Blocked list card
        list_card = QFrame()
        list_card.setObjectName("Card")
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(14, 10, 14, 10)
        list_layout.setSpacing(8)

        list_header = QHBoxLayout()
        list_title = QLabel("Blocked Inputs")
        list_title.setObjectName("SectionTitle")
        unblock_btn = QPushButton("Unblock Selected")
        unblock_btn.setObjectName("SecondaryBtn")
        unblock_btn.setFixedHeight(28)
        unblock_btn.clicked.connect(self._unblock_selected)
        clear_btn = QPushButton("Clear All")
        clear_btn.setObjectName("SecondaryBtn")
        clear_btn.setFixedHeight(28)
        clear_btn.clicked.connect(self._clear_all)
        list_header.addWidget(list_title)
        list_header.addStretch(1)
        list_header.addWidget(unblock_btn)
        list_header.addWidget(clear_btn)
        list_layout.addLayout(list_header)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("BlockedList")
        list_layout.addWidget(self.list_widget)
        root.addWidget(list_card, stretch=1)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.setFixedHeight(34)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.setFixedHeight(34)
        save_btn.clicked.connect(self.accept)
        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        root.addLayout(footer)

        self.setStyleSheet(
            """
            QDialog { background-color: #0b1220; color: #e2e8f0; }
            QLabel { background: transparent; border: none; }
            #DialogTitle { font-size: 16px; font-weight: 700; color: #f8fafc; }
            #DialogSub { font-size: 12px; color: #94a3b8; }
            #SectionTitle { font-size: 13px; font-weight: 700; color: #f1f5f9; }
            #DetectedLabel { font-size: 13px; font-weight: 600; color: #38bdf8; }
            #Card { background-color: #111b2e; border: 1px solid #223047; border-radius: 10px; }
            #BlockedList {
                background-color: #090e1a;
                color: #e2e8f0;
                border: 1px solid #1e293b;
                border-radius: 6px;
                padding: 4px;
            }
            #PrimaryBtn {
                background-color: #16a34a; color: #ffffff;
                border: 1px solid #22c55e; border-radius: 6px;
                padding: 0 14px; font-size: 12px; font-weight: 600;
            }
            #PrimaryBtn:disabled { background-color: #132a1d; color: #64748b; border-color: #1e3a2a; }
            #SecondaryBtn {
                background-color: #1e293b; color: #e2e8f0;
                border: 1px solid #334155; border-radius: 6px;
                padding: 0 12px; font-size: 12px;
            }
            """
        )

        self._refresh_list()
        self._listener = _SingleDeviceListener(dev_path, self)
        self._listener.input_detected.connect(self._on_input_detected)
        self._listener.start()

    def result_blocked(self) -> list[str]:
        return list(self._blocked)

    def _refresh_list(self) -> None:
        self.list_widget.clear()
        for item in self._blocked:
            self.list_widget.addItem(item)

    def _on_input_detected(self, label: str) -> None:
        self._detected = label
        if label in self._blocked:
            self.detected_lbl.setText(f"Detected: {label} (already blocked)")
            self.block_btn.setEnabled(False)
        else:
            self.detected_lbl.setText(f"Detected: {label}")
            self.block_btn.setEnabled(True)

    def _block_detected(self) -> None:
        if self._detected and self._detected not in self._blocked:
            self._blocked.append(self._detected)
            self._blocked.sort()
            self._refresh_list()
            self.detected_lbl.setText(f"Blocked: {self._detected}")
            self.block_btn.setEnabled(False)

    def _unblock_selected(self) -> None:
        for item in self.list_widget.selectedItems():
            if item.text() in self._blocked:
                self._blocked.remove(item.text())
        self._refresh_list()

    def _clear_all(self) -> None:
        self._blocked.clear()
        self._refresh_list()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._listener.stop()
        self._listener.wait(1500)
        super().closeEvent(event)

    def accept(self) -> None:
        self._listener.stop()
        self._listener.wait(1500)
        super().accept()

    def reject(self) -> None:
        self._listener.stop()
        self._listener.wait(1500)
        super().reject()
