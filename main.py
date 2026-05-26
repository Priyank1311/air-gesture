#!/usr/bin/env python3
"""AirCursor Pro — global hand-gesture mouse control."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from config.settings import Settings
from engine.utils import setup_logging
from ui.dashboard import Dashboard

logger = None


def _install_hotkey(dashboard: Dashboard) -> None:
    """Register global Ctrl+Shift+X emergency stop."""
    try:
        from pynput import keyboard

        def on_activate() -> None:
            dashboard._on_emergency(silent=True)

        hotkey = keyboard.HotKey(
            keyboard.HotKey.parse("<ctrl>+<shift>+x"),
            on_activate,
        )

        def for_canonical(f):
            return lambda k: f(listener.canonical(k))

        listener = keyboard.Listener(
            on_press=for_canonical(hotkey.press),
            on_release=for_canonical(hotkey.release),
        )
        listener.daemon = True
        listener.start()
        logger.info("Global hotkey Ctrl+Shift+X registered")
    except Exception as exc:
        logger.warning("Could not register global hotkey: %s", exc)


def main() -> int:
    global logger
    setup_logging()
    import logging

    logger = logging.getLogger(__name__)
    logger.info("AirCursor Pro starting")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("AirCursor Pro")
    app.setOrganizationName("AirCursor")

    settings = Settings()
    dashboard = Dashboard(settings)
    _install_hotkey(dashboard)
    dashboard.show()

    exit_code = app.exec()
    logger.info("AirCursor Pro exited with code %s", exit_code)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
