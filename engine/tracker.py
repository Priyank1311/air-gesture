"""Webcam capture and MediaPipe hand tracking (Tasks API)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from engine.model_assets import ensure_hand_model

logger = logging.getLogger(__name__)

# MediaPipe hand skeleton connections
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (0, 9), (9, 10), (10, 11), (11, 12),
    (0, 13), (13, 14), (14, 15), (15, 16),
    (0, 17), (17, 18), (18, 19), (19, 20),
    (5, 9), (9, 13), (13, 17),
]


@dataclass
class TrackingFrame:
    """Single processed frame output for UI and control threads."""

    frame_bgr: np.ndarray | None = None
    landmarks: list[tuple[float, float, float]] | None = None
    handedness: str = "Unknown"
    confidence: float = 0.0
    fps: float = 0.0
    hand_detected: bool = False
    frame_index: int = 0
    mediapipe_ran: bool = False
    gesture_label: str = ""
    active_region: tuple[float, float, float, float] = (0.12, 0.12, 0.88, 0.88)
    cursor_norm: tuple[float, float] | None = None
    error: str | None = None


class HandTracker:
    """Captures webcam feed and detects hand landmarks via MediaPipe Tasks."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        max_hands: int = 1,
        frame_skip: int = 2,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.max_hands = max_hands
        self.frame_skip = max(1, frame_skip)
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence

        self._cap: cv2.VideoCapture | None = None
        self._landmarker: Any = None
        self._frame_count = 0
        self._timestamp_ms = 0
        self._last_landmarks: list[tuple[float, float, float]] | None = None
        self._last_handedness = "Unknown"
        self._last_confidence = 0.0
        self._fps_times: list[float] = []
        self._active_region = (0.12, 0.12, 0.88, 0.88)
        self._running = False

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def set_active_region(self, region: tuple[float, float, float, float]) -> None:
        self._active_region = region

    def set_resolution(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        if self._cap and self._cap.isOpened():
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def set_camera(self, index: int) -> bool:
        if self._running:
            return False
        self.camera_index = index
        return True

    def initialize(self) -> bool:
        try:
            model_path = str(ensure_hand_model())
            options = vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=self.max_hands,
                min_hand_detection_confidence=self.min_detection_confidence,
                min_hand_presence_confidence=self.min_detection_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
            )
            self._landmarker = vision.HandLandmarker.create_from_options(options)
        except Exception as exc:
            logger.error("MediaPipe init failed: %s", exc)
            return False

        self._cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not self._cap.isOpened():
            self._cap = cv2.VideoCapture(self.camera_index)
        if not self._cap.isOpened():
            logger.error("Webcam unavailable at index %s", self.camera_index)
            return False

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._running = True
        self._timestamp_ms = 0
        logger.info("Hand tracker initialized (camera %s)", self.camera_index)
        return True

    def release(self) -> None:
        self._running = False
        if self._cap:
            self._cap.release()
            self._cap = None
        if self._landmarker:
            self._landmarker.close()
            self._landmarker = None
        logger.info("Hand tracker released")

    def _update_fps(self) -> float:
        now = time.perf_counter()
        self._fps_times.append(now)
        if len(self._fps_times) > 30:
            self._fps_times.pop(0)
        if len(self._fps_times) < 2:
            return 0.0
        elapsed = self._fps_times[-1] - self._fps_times[0]
        if elapsed <= 0:
            return 0.0
        return (len(self._fps_times) - 1) / elapsed

    def _parse_landmarks(self, hand_lms: Any) -> list[tuple[float, float, float]]:
        result: list[tuple[float, float, float]] = []
        for lm in hand_lms:
            result.append((lm.x, lm.y, lm.z))
        return result

    def _draw_landmarks(
        self,
        frame: np.ndarray,
        landmarks: list[tuple[float, float, float]],
        label: str,
    ) -> np.ndarray:
        h, w = frame.shape[:2]
        points: list[tuple[int, int]] = []
        for x, y, _z in landmarks:
            px, py = int(x * w), int(y * h)
            points.append((px, py))
            cv2.circle(frame, (px, py), 3, (0, 200, 255), -1, cv2.LINE_AA)
        for i, j in HAND_CONNECTIONS:
            if i < len(points) and j < len(points):
                cv2.line(frame, points[i], points[j], (0, 255, 180), 2, cv2.LINE_AA)

        left, top, right, bottom = self._active_region
        x1, y1 = int(left * w), int(top * h)
        x2, y2 = int(right * w), int(bottom * h)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 180), 2)
        cv2.putText(
            frame,
            label,
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 180),
            2,
            cv2.LINE_AA,
        )
        return frame

    def _draw_active_region_only(self, frame: np.ndarray) -> None:
        h, w = frame.shape[:2]
        left, top, right, bottom = self._active_region
        cv2.rectangle(
            frame,
            (int(left * w), int(top * h)),
            (int(right * w), int(bottom * h)),
            (80, 80, 80),
            1,
        )

    def read_frame(self, run_mediapipe: bool = True) -> TrackingFrame:
        self._frame_count += 1
        out = TrackingFrame(
            frame_index=self._frame_count,
            active_region=self._active_region,
        )

        if not self.is_open or not self._landmarker:
            out.error = "Camera not initialized"
            return out

        ok, frame = self._cap.read()
        if not ok or frame is None:
            out.error = "Failed to read webcam frame"
            logger.warning(out.error)
            return out

        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mediapipe_ran = run_mediapipe and (
            self._frame_count % self.frame_skip == 0
        )

        landmarks = self._last_landmarks
        handedness = self._last_handedness
        confidence = self._last_confidence
        hand_detected = landmarks is not None

        if mediapipe_ran:
            self._timestamp_ms += 33
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            results = self._landmarker.detect_for_video(mp_image, self._timestamp_ms)
            landmarks = None
            handedness = "Unknown"
            confidence = 0.0

            if results.hand_landmarks:
                hand_lms = results.hand_landmarks[0]
                landmarks = self._parse_landmarks(hand_lms)
                self._last_landmarks = landmarks
                if results.handedness:
                    cats = results.handedness[0]
                    if cats:
                        handedness = cats[0].category_name
                        confidence = cats[0].score
                self._last_handedness = handedness
                self._last_confidence = confidence
                frame = self._draw_landmarks(frame, landmarks, handedness)
                hand_detected = True
            else:
                self._last_landmarks = None
                self._last_confidence = 0.0
                self._draw_active_region_only(frame)

        elif self._last_landmarks is not None:
            hand_detected = True
            landmarks = self._last_landmarks
            handedness = self._last_handedness
            confidence = self._last_confidence

        if landmarks:
            index = landmarks[8]
            out.cursor_norm = (index[0], index[1])

        fps = self._update_fps()
        cv2.putText(
            frame,
            f"FPS: {fps:.1f}",
            (10, frame.shape[0] - 12),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (200, 200, 200),
            1,
            cv2.LINE_AA,
        )

        out.frame_bgr = frame
        out.landmarks = landmarks
        out.handedness = handedness
        out.confidence = confidence
        out.fps = fps
        out.hand_detected = hand_detected
        out.mediapipe_ran = mediapipe_ran
        return out
