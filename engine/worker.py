"""Vision and cursor control worker running on a QThread."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import pyautogui
from PyQt6.QtCore import QMutex, QMutexLocker, QThread, pyqtSignal

from engine.calibration import CalibrationManager
from engine.gestures import GestureEngine, GestureType
from engine.smoothing import CursorSmoother
from engine.tracker import HandTracker, TrackingFrame
from engine.utils import (
    ScreenBounds,
    clamp_screen_position,
    edge_interpolate,
    get_screen_bounds,
    is_failsafe_corner,
    normalize_point,
)

if TYPE_CHECKING:
    from config.settings import Settings

logger = logging.getLogger(__name__)

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0


class VisionWorker(QThread):
    """Processes webcam frames and controls the OS cursor globally."""

    frame_ready = pyqtSignal(object)
    status_changed = pyqtSignal(str)
    calibration_phase = pyqtSignal(str)
    gesture_detected = pyqtSignal(str)
    fps_updated = pyqtSignal(float)
    error_occurred = pyqtSignal(str)
    tracking_stopped = pyqtSignal()
    click_indicator = pyqtSignal(str)

    def __init__(self, settings: "Settings") -> None:
        super().__init__()
        self.settings = settings
        self._mutex = QMutex()
        self._running = False
        self._paused = False
        self._emergency = False
        self._tracker: HandTracker | None = None
        self._gestures = GestureEngine()
        self._smoother = CursorSmoother()
        self._calibration = CalibrationManager()
        self._screen: ScreenBounds = get_screen_bounds()
        self._hand_lost_since: float | None = None
        self._last_hand_time = time.monotonic()
        self._dragging = False
        self._cpu_saver = False
        self._frame_counter = 0
        self._apply_settings()

    def _apply_settings(self) -> None:
        d = self.settings.data
        self._gestures = GestureEngine(
            profile=self._calibration.gesture_profile,
            click_threshold=float(d["click_threshold"]),
            pinch_cooldown_ms=float(d["pinch_cooldown_ms"]),
            double_click_window_ms=float(d["double_click_window_ms"]),
            drag_hold_ms=float(d["drag_hold_ms"]),
            scroll_cooldown_ms=float(d["scroll_cooldown_ms"]),
            gesture_confidence=float(d["gesture_confidence"]),
            motion_click_block_speed=float(d["motion_click_block_speed"]),
            stabilization_frames=int(d.get("gesture_stabilization_frames", 3)),
        )
        self._smoother = CursorSmoother(
            alpha=float(d["smoothing"]),
            alpha_fast=float(d["ema_alpha_fast"]),
            alpha_slow=float(d["ema_alpha_slow"]),
            velocity_damping=float(d["velocity_damping"]),
        )
        self._cpu_saver = bool(d.get("cpu_saver_mode", False))
        region = self.settings.active_region_tuple()
        if self._tracker:
            self._tracker.set_active_region(region)
            res = d["resolution"]
            self._tracker.frame_skip = int(d["frame_skip"]) if not self._cpu_saver else int(d["frame_skip"]) + 1

    def refresh_settings(self) -> None:
        with QMutexLocker(self._mutex):
            self._apply_settings()
            self._screen = get_screen_bounds()

    def start_tracking(self) -> None:
        with QMutexLocker(self._mutex):
            self._emergency = False
            self._paused = False
            self._running = True

    def stop_tracking(self) -> None:
        with QMutexLocker(self._mutex):
            self._running = False
            self._release_drag()

    def pause_tracking(self, paused: bool) -> None:
        with QMutexLocker(self._mutex):
            self._paused = paused

    def start_gesture_calibration(self) -> None:
        with QMutexLocker(self._mutex):
            self._calibration.start_gesture_calibration()
        label = self._calibration.phase_label
        self.calibration_phase.emit(label)
        logger.info("Gesture calibration requested")

    def advance_gesture_calibration(self) -> str:
        with QMutexLocker(self._mutex):
            label = self._calibration.advance_gesture_phase()
            self._gestures.set_profile(self._calibration.gesture_profile)
        self.calibration_phase.emit(label)
        return label

    def emergency_stop(self) -> None:
        with QMutexLocker(self._mutex):
            self._emergency = True
            self._running = False
            self._paused = True
            self._release_drag()
        logger.warning("Emergency stop activated")

    @property
    def is_tracking(self) -> bool:
        with QMutexLocker(self._mutex):
            return self._running and not self._paused and not self._emergency

    def _release_drag(self) -> None:
        if self._dragging:
            try:
                pyautogui.mouseUp()
            except pyautogui.FailSafeException:
                pass
            self._dragging = False

    def _edge_margin_px(self) -> int:
        return max(int(self.settings.get("failsafe_corner_size", 8)), 12)

    def _norm_to_screen(self, nx: float, ny: float) -> tuple[int, int]:
        margin = float(self.settings.get("deadzone_margin", 0.12))
        nx = edge_interpolate(nx, margin)
        ny = edge_interpolate(ny, margin)
        sx = int(self._screen.left + nx * self._screen.width)
        sy = int(self._screen.top + ny * self._screen.height)
        return clamp_screen_position(sx, sy, self._screen, self._edge_margin_px())

    def _safe_move_to(self, x: int, y: int) -> bool:
        """Move cursor; return False if failsafe corner blocked the move."""
        margin = self._edge_margin_px()
        x, y = clamp_screen_position(x, y, self._screen, margin)
        if is_failsafe_corner(x, y):
            logger.warning("Blocked move to failsafe corner (%s, %s)", x, y)
            self.emergency_stop()
            self.error_occurred.emit(
                "Failsafe: cursor near top-left corner — tracking stopped"
            )
            return False
        try:
            pyautogui.moveTo(x, y, _pause=False)
            return True
        except pyautogui.FailSafeException:
            logger.warning("PyAutoGUI failsafe during moveTo")
            self.emergency_stop()
            self.error_occurred.emit(
                "PyAutoGUI failsafe — move mouse away from screen corner, then Start"
            )
            return False

    def _handle_gesture(self, gesture: GestureType, scroll_delta: float = 0.0) -> None:
        try:
            if gesture == GestureType.LEFT_CLICK:
                pyautogui.click()
                self.click_indicator.emit("left")
            elif gesture == GestureType.RIGHT_CLICK:
                pyautogui.rightClick()
                self.click_indicator.emit("right")
            elif gesture == GestureType.DOUBLE_CLICK:
                pyautogui.doubleClick()
                self.click_indicator.emit("double")
            elif gesture == GestureType.DRAG_START:
                pyautogui.mouseDown()
                self._dragging = True
            elif gesture == GestureType.DRAG_END:
                self._release_drag()
            elif gesture == GestureType.SCROLL and scroll_delta != 0:
                speed = float(self.settings.get("scroll_speed", 3.0))
                pyautogui.scroll(int(scroll_delta * speed / 3.0))
        except pyautogui.FailSafeException:
            self.emergency_stop()
            self.error_occurred.emit("PyAutoGUI failsafe triggered")

    def run(self) -> None:
        d = self.settings.data
        res = d["resolution"]
        self._tracker = HandTracker(
            camera_index=int(d["camera_index"]),
            width=int(res["width"]),
            height=int(res["height"]),
            frame_skip=int(d["frame_skip"]),
        )
        self._tracker.set_active_region(self.settings.active_region_tuple())

        if not self._tracker.initialize():
            self.error_occurred.emit("Failed to open webcam or MediaPipe")
            self.tracking_stopped.emit()
            return

        self.status_changed.emit("Tracking")
        fps_limit = float(d["fps_limit"])
        min_frame_time = 1.0 / max(fps_limit, 1.0)
        hand_lost_timeout = float(d["hand_lost_timeout_s"])
        min_confidence = float(d["gesture_confidence"]) * 0.85
        idle_enabled = bool(d.get("idle_pause_enabled", True))
        idle_threshold = float(d.get("idle_threshold", 0.008))
        sensitivity = float(d["sensitivity"])

        while True:
            loop_start = time.perf_counter()
            try:
                with QMutexLocker(self._mutex):
                    if not self._running:
                        break
                    paused = self._paused
                    emergency = self._emergency

                if emergency:
                    break

                if paused:
                    time.sleep(0.05)
                    continue

                assert self._tracker is not None
                skip_mp = self._cpu_saver and (self._frame_counter % 3 == 0)
                frame = self._tracker.read_frame(run_mediapipe=not skip_mp)
                self._frame_counter += 1

                if frame.error:
                    self.error_occurred.emit(frame.error)
                    time.sleep(0.1)
                    continue

                self.frame_ready.emit(frame)
                self.fps_updated.emit(frame.fps)

                if frame.hand_detected and frame.confidence >= min_confidence:
                    self._last_hand_time = time.monotonic()
                    self._hand_lost_since = None
                else:
                    if self._hand_lost_since is None:
                        self._hand_lost_since = time.monotonic()
                    elif time.monotonic() - self._hand_lost_since > hand_lost_timeout:
                        self.status_changed.emit("Hand lost — auto paused")
                        with QMutexLocker(self._mutex):
                            self._paused = True
                        self._release_drag()
                        self._hand_lost_since = None

                if frame.landmarks:
                    if self._calibration.is_calibrating:
                        self._calibration.add_landmark_sample(
                            frame.landmarks, frame.cursor_norm
                        )

                if frame.landmarks and frame.cursor_norm:
                    region = self.settings.active_region_tuple()
                    nx, ny = normalize_point(
                        frame.cursor_norm[0], frame.cursor_norm[1], region
                    )
                    nx, ny = self._calibration.apply(nx, ny, sensitivity)
                    sx, sy = self._smoother.update(nx, ny)
                    self._gestures.set_cursor_speed(self._smoother.speed)

                    gesture_result = self._gestures.process(
                        frame.landmarks, frame.handedness
                    )
                    move_cursor = not (
                        idle_enabled
                        and self._smoother.is_idle(idle_threshold)
                        and gesture_result.gesture
                        in (GestureType.NONE, GestureType.MOVE)
                    )
                    if move_cursor:
                        screen_x, screen_y = self._norm_to_screen(sx, sy)
                        if not self._safe_move_to(screen_x, screen_y):
                            continue

                    if gesture_result.label:
                        frame.gesture_label = gesture_result.label
                        self.gesture_detected.emit(gesture_result.label)

                    conf = float(self.settings.get("gesture_confidence", 0.65))
                    if gesture_result.confidence >= conf:
                        if gesture_result.gesture not in (
                            GestureType.NONE,
                            GestureType.MOVE,
                            GestureType.SCROLL,
                        ):
                            self._handle_gesture(
                                gesture_result.gesture, gesture_result.scroll_delta
                            )
                        elif gesture_result.gesture == GestureType.SCROLL:
                            self._handle_gesture(
                                gesture_result.gesture, gesture_result.scroll_delta
                            )
                else:
                    self._gestures.reset()

            except pyautogui.FailSafeException:
                self.emergency_stop()
                self.error_occurred.emit(
                    "PyAutoGUI failsafe — move mouse away from corner, then Start"
                )
            except Exception as exc:
                logger.exception("Vision loop error: %s", exc)
                self.error_occurred.emit(f"Tracking error: {exc}")
                time.sleep(0.2)

            elapsed = time.perf_counter() - loop_start
            sleep_time = min_frame_time - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        if self._tracker:
            self._tracker.release()
        self._release_drag()
        self.tracking_stopped.emit()
        self.status_changed.emit("Stopped")
        logger.info("Vision worker thread exited")
