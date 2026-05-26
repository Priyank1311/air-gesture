"""Dark modern stylesheet for AirCursor Pro."""

from __future__ import annotations

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f1117;
    color: #e4e6eb;
    font-family: "Segoe UI", "SF Pro Display", sans-serif;
    font-size: 13px;
}

QGroupBox, .card {
    background-color: #161b26;
    border: 1px solid #252b3b;
    border-radius: 12px;
    margin-top: 12px;
    padding: 16px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: #8b9dc3;
}

QPushButton {
    background-color: #1e2638;
    border: 1px solid #2d3748;
    border-radius: 8px;
    padding: 10px 18px;
    color: #e4e6eb;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #2a3447;
    border-color: #3d4f6f;
}

QPushButton:pressed {
    background-color: #151a24;
}

QPushButton#primaryBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2563eb, stop:1 #3b82f6);
    border: none;
    color: white;
}

QPushButton#primaryBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1d4ed8, stop:1 #2563eb);
}

QPushButton#dangerBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #b91c1c, stop:1 #dc2626);
    border: none;
    color: white;
}

QPushButton#dangerBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #991b1b, stop:1 #b91c1c);
}

QPushButton#warningBtn {
    background-color: #78350f;
    border-color: #b45309;
    color: #fef3c7;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #252b3b;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    width: 16px;
    margin: -5px 0;
    background: #3b82f6;
    border-radius: 8px;
}

QComboBox, QSpinBox {
    background-color: #1a2030;
    border: 1px solid #2d3748;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 28px;
}

QComboBox:hover, QSpinBox:hover {
    border-color: #3b82f6;
}

QLabel#titleLabel {
    font-size: 22px;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#subtitleLabel {
    font-size: 12px;
    color: #64748b;
}

QLabel#statusOk {
    color: #22c55e;
    font-weight: 600;
}

QLabel#statusWarn {
    color: #f59e0b;
    font-weight: 600;
}

QLabel#statusErr {
    color: #ef4444;
    font-weight: 600;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1px solid #3d4f6f;
    background: #1a2030;
}

QCheckBox::indicator:checked {
    background: #3b82f6;
    border-color: #3b82f6;
}

QScrollArea {
    border: none;
    background: transparent;
}

QStatusBar {
    background: #0a0c10;
    color: #64748b;
}

QToolTip {
    background-color: #1e2638;
    color: #e4e6eb;
    border: 1px solid #3d4f6f;
    padding: 6px;
}
"""
