"""Reusable UI widgets for AirCursor Pro."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class StatusIndicator(QFrame):
    """Colored status dot with label."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "card")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        self._dot = QLabel("●")
        self._dot.setFixedWidth(20)
        self._text = QLabel(label)
        layout.addWidget(self._dot)
        layout.addWidget(self._text)
        self.set_active(False)

    def set_active(self, active: bool, text: str | None = None) -> None:
        color = "#22c55e" if active else "#475569"
        self._dot.setStyleSheet(f"color: {color}; font-size: 14px;")
        if text:
            self._text.setText(text)


class LabeledSlider(QWidget):
    """Slider with name and live value label."""

    valueChanged = pyqtSignal(float)

    def __init__(
        self,
        label: str,
        minimum: float,
        maximum: float,
        value: float,
        decimals: int = 2,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._decimals = decimals
        self._scale = 10 ** decimals
        self._min = minimum
        self._max = maximum

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        self._name = QLabel(label)
        self._value_label = QLabel(self._format(value))
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        header.addWidget(self._name)
        header.addWidget(self._value_label)
        layout.addLayout(header)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setMinimum(int(minimum * self._scale))
        self._slider.setMaximum(int(maximum * self._scale))
        self._slider.setValue(int(value * self._scale))
        self._slider.valueChanged.connect(self._on_change)
        layout.addWidget(self._slider)

    def _format(self, val: float) -> str:
        return f"{val:.{self._decimals}f}"

    def _on_change(self, raw: int) -> None:
        val = raw / self._scale
        self._value_label.setText(self._format(val))
        self.valueChanged.emit(val)

    def value(self) -> float:
        return self._slider.value() / self._scale

    def setValue(self, val: float) -> None:
        self._slider.blockSignals(True)
        self._slider.setValue(int(val * self._scale))
        self._value_label.setText(self._format(val))
        self._slider.blockSignals(False)


class WebcamPreview(QLabel):
    """Displays OpenCV BGR frames as QPixmap."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(640, 360)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background-color: #0a0c10; border: 1px solid #252b3b; border-radius: 8px;"
        )
        self.setText("Camera preview will appear here")

    def update_frame(self, frame_bgr: np.ndarray | None) -> None:
        if frame_bgr is None:
            return
        h, w, ch = frame_bgr.shape
        bytes_per_line = ch * w
        rgb = frame_bgr[:, :, ::-1].copy()
        image = QImage(
            rgb.data,
            w,
            h,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )
        pixmap = QPixmap.fromImage(image)
        scaled = pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)
