"""Calibrated gesture detection with multi-frame stabilization."""

from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto

from engine.gesture_profile import GestureCalibrationProfile
from engine.hand_metrics import (
    INDEX_PIP,
    INDEX_TIP,
    MIDDLE_PIP,
    MIDDLE_TIP,
    RING_PIP,
    RING_TIP,
    THUMB_TIP,
    finger_is_down,
    finger_is_up,
    pinch_ratio,
)

logger = logging.getLogger(__name__)


class GestureType(Enum):
    NONE = auto()
    MOVE = auto()
    LEFT_CLICK = auto()
    RIGHT_CLICK = auto()
    DOUBLE_CLICK = auto()
    DRAG_START = auto()
    DRAG_END = auto()
    SCROLL = auto()


@dataclass
class GestureResult:
    gesture: GestureType = GestureType.NONE
    label: str = ""
    scroll_delta: float = 0.0
    confidence: float = 0.0


@dataclass
class GestureState:
    pinch_active: bool = False
    drag_active: bool = False
    last_pinch_time: float = 0.0
    last_click_time: float = 0.0
    pinch_count: int = 0
    drag_start_time: float = 0.0
    last_scroll_time: float = 0.0
    prev_scroll_y: float | None = None
    was_index_pinch: bool = False
    was_middle_pinch: bool = False
    index_pinch_streak: int = 0
    middle_pinch_streak: int = 0
    move_streak: int = 0
    scroll_streak: int = 0


class GestureEngine:
    """Detects gestures using calibrated, palm-normalized thresholds."""

    def __init__(
        self,
        profile: GestureCalibrationProfile | None = None,
        click_threshold: float = 0.045,
        pinch_cooldown_ms: float = 350,
        double_click_window_ms: float = 450,
        drag_hold_ms: float = 400,
        scroll_cooldown_ms: float = 80,
        gesture_confidence: float = 0.65,
        motion_click_block_speed: float = 0.15,
        stabilization_frames: int = 3,
    ) -> None:
        self.profile = profile or GestureCalibrationProfile()
        self.click_threshold = click_threshold
        self.pinch_cooldown = pinch_cooldown_ms / 1000.0
        self.double_click_window = double_click_window_ms / 1000.0
        self.drag_hold = drag_hold_ms / 1000.0
        self.scroll_cooldown = scroll_cooldown_ms / 1000.0
        self.gesture_confidence = gesture_confidence
        self.motion_click_block_speed = motion_click_block_speed
        self.stabilization_frames = max(2, stabilization_frames)
        self._state = GestureState()
        self._cursor_speed = 0.0
        self._pinch_history: deque[bool] = deque(maxlen=5)

    def set_profile(self, profile: GestureCalibrationProfile) -> None:
        self.profile = profile

    def reset(self) -> None:
        if self._state.drag_active:
            logger.warning("Gesture reset during active drag")
        self._state = GestureState()
        self._pinch_history.clear()

    def set_cursor_speed(self, speed: float) -> None:
        self._cursor_speed = speed

    def _apply_click_slider(self, ratio_on: float) -> float:
        """Blend profile threshold with UI click-threshold slider."""
        if not self.profile.calibrated:
            scale = self.click_threshold / 0.045
            return ratio_on * scale
        return ratio_on

    def _index_pinch_raw(self, landmarks: list[tuple[float, float, float]]) -> bool:
        ratio = pinch_ratio(landmarks, THUMB_TIP, INDEX_TIP)
        return ratio <= self._apply_click_slider(self.profile.index_pinch_on())

    def _index_pinch_released(self, landmarks: list[tuple[float, float, float]]) -> bool:
        ratio = pinch_ratio(landmarks, THUMB_TIP, INDEX_TIP)
        return ratio >= self._apply_click_slider(self.profile.index_pinch_off())

    def _middle_pinch_raw(self, landmarks: list[tuple[float, float, float]]) -> bool:
        ratio = pinch_ratio(landmarks, THUMB_TIP, MIDDLE_TIP)
        return ratio <= self._apply_click_slider(self.profile.middle_pinch_on())

    def _middle_pinch_released(self, landmarks: list[tuple[float, float, float]]) -> bool:
        ratio = pinch_ratio(landmarks, THUMB_TIP, MIDDLE_TIP)
        return ratio >= self._apply_click_slider(self.profile.middle_pinch_off())

    def _stable_pinch(self, is_pinch: bool, streak_attr: str) -> bool:
        if is_pinch:
            setattr(self._state, streak_attr, getattr(self._state, streak_attr) + 1)
        else:
            setattr(self._state, streak_attr, 0)
        return getattr(self._state, streak_attr) >= self.stabilization_frames

    def _index_up(self, landmarks: list[tuple[float, float, float]]) -> bool:
        return finger_is_up(
            landmarks, INDEX_TIP, INDEX_PIP, self.profile.extend_ratio_index
        )

    def _middle_up(self, landmarks: list[tuple[float, float, float]]) -> bool:
        return finger_is_up(
            landmarks, MIDDLE_TIP, MIDDLE_PIP, self.profile.extend_ratio_middle
        )

    def _ring_down(self, landmarks: list[tuple[float, float, float]]) -> bool:
        return finger_is_down(
            landmarks, RING_TIP, RING_PIP, self.profile.extend_ratio_ring
        )

    def _scroll_mode(self, landmarks: list[tuple[float, float, float]]) -> bool:
        return self._index_up(landmarks) and self._middle_up(landmarks) and self._ring_down(
            landmarks
        )

    def _move_mode(self, landmarks: list[tuple[float, float, float]]) -> bool:
        return self._index_up(landmarks) and not self._middle_up(landmarks)

    def process(
        self,
        landmarks: list[tuple[float, float, float]] | None,
        handedness: str = "Unknown",
    ) -> GestureResult:
        if landmarks is None or len(landmarks) < 21:
            if self._state.drag_active:
                self._state.drag_active = False
                return GestureResult(
                    gesture=GestureType.DRAG_END,
                    label="Drag End (lost hand)",
                    confidence=1.0,
                )
            return GestureResult()

        now = time.monotonic()
        raw_index = self._index_pinch_raw(landmarks)
        raw_middle = self._middle_pinch_raw(landmarks)

        index_pinch = self._stable_pinch(raw_index, "index_pinch_streak")
        middle_pinch = self._stable_pinch(raw_middle, "middle_pinch_streak")

        scroll_mode = self._scroll_mode(landmarks)
        move_mode = self._move_mode(landmarks)

        if scroll_mode:
            self._state.scroll_streak += 1
        else:
            self._state.scroll_streak = 0

        if self._state.scroll_streak >= self.stabilization_frames:
            index_y = landmarks[INDEX_TIP][1]
            delta = 0.0
            if self._state.prev_scroll_y is not None:
                delta = (self._state.prev_scroll_y - index_y) * 1200
            self._state.prev_scroll_y = index_y
            if now - self._state.last_scroll_time >= self.scroll_cooldown:
                self._state.last_scroll_time = now
                if abs(delta) > 0.8:
                    return GestureResult(
                        gesture=GestureType.SCROLL,
                        label="Scroll",
                        scroll_delta=delta,
                        confidence=0.92,
                    )
            return GestureResult(gesture=GestureType.SCROLL, label="Scroll Mode", confidence=0.75)

        self._state.prev_scroll_y = None

        # Drag: stable pinch + index point, hold before drag
        if index_pinch and move_mode:
            if not self._state.pinch_active:
                self._state.pinch_active = True
                self._state.drag_start_time = now
            elif (
                not self._state.drag_active
                and now - self._state.drag_start_time >= self.drag_hold
            ):
                self._state.drag_active = True
                return GestureResult(
                    gesture=GestureType.DRAG_START,
                    label="Drag Start",
                    confidence=0.95,
                )
            if self._state.drag_active:
                return GestureResult(
                    gesture=GestureType.MOVE,
                    label="Dragging",
                    confidence=0.9,
                )
        else:
            if self._state.drag_active:
                self._state.drag_active = False
                self._state.pinch_active = False
                return GestureResult(
                    gesture=GestureType.DRAG_END,
                    label="Drag End",
                    confidence=0.95,
                )
            self._state.pinch_active = False

        if self._cursor_speed > self.motion_click_block_speed:
            if move_mode:
                return GestureResult(
                    gesture=GestureType.MOVE,
                    label=f"Move ({handedness})",
                    confidence=0.85,
                )
            return GestureResult()

        released_index = self._state.was_index_pinch and self._index_pinch_released(
            landmarks
        )
        released_middle = self._state.was_middle_pinch and self._middle_pinch_released(
            landmarks
        )

        if (
            released_middle
            and not raw_index
            and now - self._state.last_click_time >= self.pinch_cooldown
        ):
            self._state.last_click_time = now
            self._finalize_pinch_state(raw_index, raw_middle)
            return GestureResult(
                gesture=GestureType.RIGHT_CLICK,
                label="Right Click",
                confidence=0.92,
            )

        if released_index and not raw_middle:
            if now - self._state.last_pinch_time < self.double_click_window:
                self._state.pinch_count += 1
            else:
                self._state.pinch_count = 1
            self._state.last_pinch_time = now

            if (
                self._state.pinch_count >= 2
                and now - self._state.last_click_time >= self.pinch_cooldown
            ):
                self._state.last_click_time = now
                self._state.pinch_count = 0
                self._finalize_pinch_state(raw_index, raw_middle)
                return GestureResult(
                    gesture=GestureType.DOUBLE_CLICK,
                    label="Double Click",
                    confidence=0.94,
                )
            if now - self._state.last_click_time >= self.pinch_cooldown:
                self._state.last_click_time = now
                self._finalize_pinch_state(raw_index, raw_middle)
                return GestureResult(
                    gesture=GestureType.LEFT_CLICK,
                    label="Left Click",
                    confidence=0.9,
                )

        self._state.was_index_pinch = index_pinch
        self._state.was_middle_pinch = middle_pinch

        if move_mode:
            self._state.move_streak += 1
        else:
            self._state.move_streak = 0

        if self._state.move_streak >= max(1, self.stabilization_frames - 1):
            return GestureResult(
                gesture=GestureType.MOVE,
                label=f"Move ({handedness})",
                confidence=0.88,
            )

        return GestureResult(gesture=GestureType.NONE, label="Idle", confidence=0.5)

    def _finalize_pinch_state(self, index: bool, middle: bool) -> None:
        self._state.was_index_pinch = index
        self._state.was_middle_pinch = middle
        self._state.index_pinch_streak = 0
        self._state.middle_pinch_streak = 0
