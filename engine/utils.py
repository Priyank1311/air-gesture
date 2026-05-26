"""Shared utilities for the AirCursor Pro engine."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
from screeninfo import get_monitors

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOGS_DIR / "app.log"


def setup_logging() -> None:
    """Configure application-wide logging."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    root.addHandler(stream_handler)


@dataclass(frozen=True)
class ScreenBounds:
    """Virtual desktop bounds spanning all monitors."""

    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


def get_screen_bounds() -> ScreenBounds:
    """Detect full virtual desktop spanning all monitors."""
    monitors = get_monitors()
    if not monitors:
        logger.warning("No monitors detected; using fallback 1920x1080")
        return ScreenBounds(0, 0, 1920, 1080)

    left = min(m.x for m in monitors)
    top = min(m.y for m in monitors)
    right = max(m.x + m.width for m in monitors)
    bottom = max(m.y + m.height for m in monitors)
    return ScreenBounds(left, top, right - left, bottom - top)


def normalize_point(
    x: float,
    y: float,
    region: tuple[float, float, float, float],
) -> tuple[float, float]:
    """Map normalized hand position inside active region to [0, 1]."""
    left, top, right, bottom = region
    width = max(right - left, 1e-6)
    height = max(bottom - top, 1e-6)
    nx = (x - left) / width
    ny = (y - top) / height
    return clamp01(nx), clamp01(ny)


def clamp01(value: float) -> float:
    return float(max(0.0, min(1.0, value)))


def clamp_screen_position(
    x: int,
    y: int,
    bounds: ScreenBounds,
    margin: int = 12,
) -> tuple[int, int]:
    """Keep cursor away from screen edges so PyAutoGUI failsafe (0,0) is not hit."""
    safe = max(margin, 5)
    min_x = bounds.left + safe
    min_y = bounds.top + safe
    max_x = bounds.left + bounds.width - safe - 1
    max_y = bounds.top + bounds.height - safe - 1
    if max_x < min_x:
        max_x = min_x
    if max_y < min_y:
        max_y = min_y
    return (
        int(max(min_x, min(max_x, x))),
        int(max(min_y, min(max_y, y))),
    )


def is_failsafe_corner(x: int, y: int) -> bool:
    """True if position is in PyAutoGUI's upper-left failsafe zone (near 0,0)."""
    return x <= 2 and y <= 2


def edge_interpolate(value: float, margin: float) -> float:
    """Soft edge mapping near active region boundaries."""
    if value < margin:
        return 0.5 * (value / margin) ** 2
    if value > 1.0 - margin:
        t = (1.0 - value) / margin
        return 1.0 - 0.5 * t ** 2
    return value


def landmark_distance(
    a: Sequence[float],
    b: Sequence[float],
) -> float:
    return float(np.linalg.norm(np.array(a[:2]) - np.array(b[:2])))


def finger_extended(
    landmarks: list[tuple[float, float, float]],
    tip_idx: int,
    pip_idx: int,
) -> bool:
    """Heuristic: finger extended if tip is farther from wrist than pip."""
    wrist = landmarks[0]
    tip = landmarks[tip_idx]
    pip = landmarks[pip_idx]
    tip_dist = landmark_distance(tip, wrist)
    pip_dist = landmark_distance(pip, wrist)
    return tip_dist > pip_dist * 1.05


def list_cameras(max_index: int = 5) -> list[int]:
    """Probe available camera indices."""
    import cv2

    available: list[int] = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            available.append(idx)
            cap.release()
    return available
