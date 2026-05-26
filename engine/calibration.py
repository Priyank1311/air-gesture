"""Hand movement and gesture calibration with persisted personal thresholds."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

import numpy as np

from engine.gesture_profile import CalibrationPhaseSamples, GestureCalibrationProfile
from engine.hand_metrics import collect_frame_metrics
from engine.utils import clamp01

logger = logging.getLogger(__name__)

CALIBRATION_PATH = Path(__file__).resolve().parent.parent / "config" / "calibration.json"


class CalibrationPhase(Enum):
    IDLE = auto()
    CURSOR = auto()
    OPEN_HAND = auto()
    INDEX_POINT = auto()
    INDEX_PINCH = auto()
    MIDDLE_PINCH = auto()
    SCROLL_POSE = auto()


PHASE_LABELS = {
    CalibrationPhase.OPEN_HAND: "Hold hand OPEN (all fingers spread)",
    CalibrationPhase.INDEX_POINT: "Point with INDEX only (others curled)",
    CalibrationPhase.INDEX_PINCH: "PINCH thumb + index, then release",
    CalibrationPhase.MIDDLE_PINCH: "PINCH thumb + middle, then release",
    CalibrationPhase.SCROLL_POSE: "Raise INDEX + MIDDLE (scroll pose)",
}


@dataclass
class CalibrationData:
    """Stored cursor mapping calibration."""

    center_x: float = 0.5
    center_y: float = 0.5
    scale_x: float = 1.0
    scale_y: float = 1.0
    samples: list[tuple[float, float]] = field(default_factory=list)
    gesture: GestureCalibrationProfile = field(default_factory=GestureCalibrationProfile)

    def to_dict(self) -> dict:
        return {
            "center_x": self.center_x,
            "center_y": self.center_y,
            "scale_x": self.scale_x,
            "scale_y": self.scale_y,
            "gesture": self.gesture.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CalibrationData":
        gesture_raw = data.get("gesture", {})
        return cls(
            center_x=float(data.get("center_x", 0.5)),
            center_y=float(data.get("center_y", 0.5)),
            scale_x=float(data.get("scale_x", 1.0)),
            scale_y=float(data.get("scale_y", 1.0)),
            gesture=GestureCalibrationProfile.from_dict(gesture_raw),
        )


class CalibrationManager:
    """Collects hand samples for cursor mapping and gesture thresholds."""

    def __init__(self) -> None:
        self.data = CalibrationData()
        self._calibrating = False
        self._gesture_phase = CalibrationPhase.IDLE
        self._phase_samples = CalibrationPhaseSamples()
        self._all_phase_samples: dict[str, CalibrationPhaseSamples] = {}
        self.load()

    @property
    def gesture_profile(self) -> GestureCalibrationProfile:
        return self.data.gesture

    @property
    def is_calibrating(self) -> bool:
        return self._calibrating

    @property
    def gesture_phase(self) -> CalibrationPhase:
        return self._gesture_phase

    @property
    def phase_label(self) -> str:
        return PHASE_LABELS.get(self._gesture_phase, "")

    def start_cursor_calibration(self) -> None:
        self._calibrating = True
        self._gesture_phase = CalibrationPhase.CURSOR
        self.data.samples.clear()
        logger.info("Cursor calibration started")

    def start_gesture_calibration(self) -> None:
        self._calibrating = True
        self._gesture_phase = CalibrationPhase.OPEN_HAND
        self._phase_samples = CalibrationPhaseSamples()
        self._all_phase_samples = {}
        logger.info("Gesture calibration started — phase: OPEN_HAND")

    def advance_gesture_phase(self) -> str:
        order = [
            CalibrationPhase.OPEN_HAND,
            CalibrationPhase.INDEX_POINT,
            CalibrationPhase.INDEX_PINCH,
            CalibrationPhase.MIDDLE_PINCH,
            CalibrationPhase.SCROLL_POSE,
        ]
        if self._gesture_phase == CalibrationPhase.IDLE:
            self.start_gesture_calibration()
            return self.phase_label

        self._all_phase_samples[self._gesture_phase.name] = CalibrationPhaseSamples(
            index_pinch=list(self._phase_samples.index_pinch),
            middle_pinch=list(self._phase_samples.middle_pinch),
            palm_widths=list(self._phase_samples.palm_widths),
            index_extend=list(self._phase_samples.index_extend),
            middle_extend=list(self._phase_samples.middle_extend),
        )
        self._phase_samples = CalibrationPhaseSamples()

        try:
            idx = order.index(self._gesture_phase)
            if idx + 1 < len(order):
                self._gesture_phase = order[idx + 1]
                logger.info("Calibration phase: %s", self._gesture_phase.name)
                return self.phase_label
        except ValueError:
            pass

        self._finalize_gesture_calibration()
        self._gesture_phase = CalibrationPhase.IDLE
        self._calibrating = False
        return "Calibration complete"

    def stop_calibration(self) -> None:
        if self._gesture_phase not in (
            CalibrationPhase.IDLE,
            CalibrationPhase.CURSOR,
        ):
            self._finalize_gesture_calibration()
        elif len(self.data.samples) >= 10:
            self._compute_cursor_from_samples()
        self._calibrating = False
        self._gesture_phase = CalibrationPhase.IDLE
        self.save()
        logger.info("Calibration completed")

    def add_landmark_sample(
        self,
        landmarks: list[tuple[float, float, float]],
        index_norm: tuple[float, float] | None = None,
    ) -> None:
        if not self._calibrating or len(landmarks) < 21:
            return

        metrics = collect_frame_metrics(landmarks)

        if self._gesture_phase == CalibrationPhase.CURSOR and index_norm:
            self.data.samples.append((clamp01(index_norm[0]), clamp01(index_norm[1])))
            return

        if self._gesture_phase in PHASE_LABELS:
            self._phase_samples.palm_widths.append(metrics["palm"])
            self._phase_samples.index_pinch.append(metrics["index_pinch"])
            self._phase_samples.middle_pinch.append(metrics["middle_pinch"])
            self._phase_samples.index_extend.append(metrics["index_extend"])
            self._phase_samples.middle_extend.append(metrics["middle_extend"])

    def _compute_cursor_from_samples(self) -> None:
        arr = np.array(self.data.samples)
        self.data.center_x = float(np.mean(arr[:, 0]))
        self.data.center_y = float(np.mean(arr[:, 1]))
        span_x = float(np.ptp(arr[:, 0]))
        span_y = float(np.ptp(arr[:, 1]))
        self.data.scale_x = max(0.5, min(2.5, 1.0 / max(span_x, 0.15)))
        self.data.scale_y = max(0.5, min(2.5, 1.0 / max(span_y, 0.15)))

    def _finalize_gesture_calibration(self) -> None:
        self._all_phase_samples[self._gesture_phase.name] = CalibrationPhaseSamples(
            index_pinch=list(self._phase_samples.index_pinch),
            middle_pinch=list(self._phase_samples.middle_pinch),
            palm_widths=list(self._phase_samples.palm_widths),
            index_extend=list(self._phase_samples.index_extend),
            middle_extend=list(self._phase_samples.middle_extend),
        )

        open_s = self._all_phase_samples.get("OPEN_HAND")
        idx_s = self._all_phase_samples.get("INDEX_PINCH")
        mid_s = self._all_phase_samples.get("MIDDLE_PINCH")
        point_s = self._all_phase_samples.get("INDEX_POINT")
        scroll_s = self._all_phase_samples.get("SCROLL_POSE")

        if not open_s or len(open_s.index_pinch) < 5:
            logger.warning("Insufficient open-hand samples; keeping defaults")
            return

        profile = self.data.gesture
        profile.palm_width = float(np.median(open_s.palm_widths))
        profile.index_open_ratio = float(np.median(open_s.index_pinch))
        profile.middle_open_ratio = float(np.median(open_s.middle_pinch))

        if idx_s and len(idx_s.index_pinch) >= 3:
            profile.index_pinch_ratio = float(np.percentile(idx_s.index_pinch, 20))
        else:
            profile.index_pinch_ratio = profile.index_open_ratio * 0.42

        if mid_s and len(mid_s.middle_pinch) >= 3:
            profile.middle_pinch_ratio = float(np.percentile(mid_s.middle_pinch, 20))
        else:
            profile.middle_pinch_ratio = profile.middle_open_ratio * 0.42

        if point_s and len(point_s.index_extend) >= 3:
            profile.extend_ratio_index = float(
                np.percentile(point_s.index_extend, 25) * 0.95
            )
        if scroll_s and len(scroll_s.middle_extend) >= 3:
            profile.extend_ratio_middle = float(
                np.percentile(scroll_s.middle_extend, 25) * 0.95
            )

        profile.index_pinch_ratio = min(
            profile.index_pinch_ratio,
            profile.index_open_ratio * 0.75,
        )
        profile.middle_pinch_ratio = min(
            profile.middle_pinch_ratio,
            profile.middle_open_ratio * 0.75,
        )
        profile.calibrated = True

        logger.info(
            "Gesture calibrated: index open=%.2f pinch=%.2f | middle open=%.2f pinch=%.2f",
            profile.index_open_ratio,
            profile.index_pinch_ratio,
            profile.middle_open_ratio,
            profile.middle_pinch_ratio,
        )
        self.save()

    def apply(self, x: float, y: float, sensitivity: float = 1.0) -> tuple[float, float]:
        dx = (x - self.data.center_x) * self.data.scale_x * sensitivity
        dy = (y - self.data.center_y) * self.data.scale_y * sensitivity
        return clamp01(0.5 + dx), clamp01(0.5 + dy)

    def save(self) -> None:
        CALIBRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
        with CALIBRATION_PATH.open("w", encoding="utf-8") as fh:
            json.dump(self.data.to_dict(), fh, indent=2)

    def load(self) -> None:
        if not CALIBRATION_PATH.exists():
            return
        try:
            with CALIBRATION_PATH.open(encoding="utf-8") as fh:
                self.data = CalibrationData.from_dict(json.load(fh))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Calibration load failed: %s", exc)
