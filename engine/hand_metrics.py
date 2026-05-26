"""Hand landmark metrics normalized by palm size."""

from __future__ import annotations

import numpy as np

# MediaPipe indices
WRIST = 0
THUMB_TIP = 4
INDEX_MCP = 5
INDEX_PIP = 6
INDEX_TIP = 8
MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_TIP = 12
RING_PIP = 14
RING_TIP = 16
PINKY_MCP = 17


def _dist(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return float(np.linalg.norm(np.array(a[:2]) - np.array(b[:2])))


def palm_width(landmarks: list[tuple[float, float, float]]) -> float:
    """Hand size reference: index MCP to pinky MCP."""
    return max(_dist(landmarks[INDEX_MCP], landmarks[PINKY_MCP]), 1e-5)


def pinch_ratio(
    landmarks: list[tuple[float, float, float]],
    tip_a: int,
    tip_b: int,
) -> float:
    """Thumb/finger tip distance divided by palm width."""
    return _dist(landmarks[tip_a], landmarks[tip_b]) / palm_width(landmarks)


def extension_ratio(
    landmarks: list[tuple[float, float, float]],
    tip_idx: int,
    pip_idx: int,
) -> float:
    """How extended a finger is: tip–wrist vs pip–wrist."""
    wrist = landmarks[WRIST]
    tip = landmarks[tip_idx]
    pip = landmarks[pip_idx]
    tip_d = _dist(tip, wrist)
    pip_d = max(_dist(pip, wrist), 1e-5)
    return tip_d / pip_d


def finger_is_up(
    landmarks: list[tuple[float, float, float]],
    tip_idx: int,
    pip_idx: int,
    threshold: float,
) -> bool:
    """
    Finger considered raised if:
    - tip is above pip (lower y in image space), and
    - extension ratio exceeds calibrated threshold.
    """
    tip_y = landmarks[tip_idx][1]
    pip_y = landmarks[pip_idx][1]
    ratio = extension_ratio(landmarks, tip_idx, pip_idx)
    return tip_y < pip_y - 0.01 and ratio >= threshold


def finger_is_down(
    landmarks: list[tuple[float, float, float]],
    tip_idx: int,
    pip_idx: int,
    threshold: float,
) -> bool:
    ratio = extension_ratio(landmarks, tip_idx, pip_idx)
    return ratio < threshold * 0.92


def collect_frame_metrics(
    landmarks: list[tuple[float, float, float]],
) -> dict[str, float]:
    """Snapshot of metrics used during calibration sampling."""
    return {
        "palm": palm_width(landmarks),
        "index_pinch": pinch_ratio(landmarks, THUMB_TIP, INDEX_TIP),
        "middle_pinch": pinch_ratio(landmarks, THUMB_TIP, MIDDLE_TIP),
        "index_extend": extension_ratio(landmarks, INDEX_TIP, INDEX_PIP),
        "middle_extend": extension_ratio(landmarks, MIDDLE_TIP, MIDDLE_PIP),
        "ring_extend": extension_ratio(landmarks, RING_TIP, RING_PIP),
    }
