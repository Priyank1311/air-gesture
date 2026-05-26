"""Calibrated per-user gesture thresholds derived from hand samples."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GestureCalibrationProfile:
    """Personal pinch and finger-extension thresholds (hand-size normalized)."""

    palm_width: float = 0.18
    index_open_ratio: float = 0.72
    index_pinch_ratio: float = 0.32
    middle_open_ratio: float = 0.72
    middle_pinch_ratio: float = 0.32
    extend_ratio_index: float = 1.12
    extend_ratio_middle: float = 1.12
    extend_ratio_ring: float = 1.08
    calibrated: bool = False

    def to_dict(self) -> dict:
        return {
            "palm_width": self.palm_width,
            "index_open_ratio": self.index_open_ratio,
            "index_pinch_ratio": self.index_pinch_ratio,
            "middle_open_ratio": self.middle_open_ratio,
            "middle_pinch_ratio": self.middle_pinch_ratio,
            "extend_ratio_index": self.extend_ratio_index,
            "extend_ratio_middle": self.extend_ratio_middle,
            "extend_ratio_ring": self.extend_ratio_ring,
            "calibrated": self.calibrated,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GestureCalibrationProfile":
        return cls(
            palm_width=float(data.get("palm_width", 0.18)),
            index_open_ratio=float(data.get("index_open_ratio", 0.72)),
            index_pinch_ratio=float(data.get("index_pinch_ratio", 0.32)),
            middle_open_ratio=float(data.get("middle_open_ratio", 0.72)),
            middle_pinch_ratio=float(data.get("middle_pinch_ratio", 0.32)),
            extend_ratio_index=float(data.get("extend_ratio_index", 1.12)),
            extend_ratio_middle=float(data.get("extend_ratio_middle", 1.12)),
            extend_ratio_ring=float(data.get("extend_ratio_ring", 1.08)),
            calibrated=bool(data.get("calibrated", False)),
        )

    def index_pinch_on(self) -> float:
        """Distance ratio below this = pinched (thumb–index)."""
        gap = self.index_open_ratio - self.index_pinch_ratio
        return self.index_pinch_ratio + gap * 0.28

    def index_pinch_off(self) -> float:
        gap = self.index_open_ratio - self.index_pinch_ratio
        return self.index_pinch_ratio + gap * 0.62

    def middle_pinch_on(self) -> float:
        gap = self.middle_open_ratio - self.middle_pinch_ratio
        return self.middle_pinch_ratio + gap * 0.28

    def middle_pinch_off(self) -> float:
        gap = self.middle_open_ratio - self.middle_pinch_ratio
        return self.middle_pinch_ratio + gap * 0.62


@dataclass
class CalibrationPhaseSamples:
    """Raw ratio samples collected during a calibration step."""

    index_pinch: list[float] = field(default_factory=list)
    middle_pinch: list[float] = field(default_factory=list)
    palm_widths: list[float] = field(default_factory=list)
    index_extend: list[float] = field(default_factory=list)
    middle_extend: list[float] = field(default_factory=list)
