"""Cursor smoothing with EMA and velocity-aware damping."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class SmoothState:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0


class CursorSmoother:
    """
    Exponential moving average smoother with velocity-aware alpha.

    Architecture supports future Kalman / adaptive filters via subclassing.
    """

    def __init__(
        self,
        alpha: float = 0.35,
        alpha_fast: float = 0.55,
        alpha_slow: float = 0.18,
        velocity_damping: float = 0.85,
        history_size: int = 5,
    ) -> None:
        self.alpha = alpha
        self.alpha_fast = alpha_fast
        self.alpha_slow = alpha_slow
        self.velocity_damping = velocity_damping
        self._history: deque[tuple[float, float]] = deque(maxlen=history_size)
        self._state: SmoothState | None = None

    def reset(self) -> None:
        self._history.clear()
        self._state = None

    def set_alpha(self, alpha: float) -> None:
        self.alpha = max(0.05, min(0.95, alpha))

    def _dynamic_alpha(self, speed: float) -> float:
        """Faster movement -> higher alpha (more responsive)."""
        t = min(1.0, speed * 8.0)
        base = self.alpha_slow + t * (self.alpha_fast - self.alpha_slow)
        return self.alpha * base + (1.0 - self.alpha) * self.alpha

    def update(self, x: float, y: float) -> tuple[float, float]:
        if self._state is None:
            self._state = SmoothState(x=x, y=y)
            self._history.append((x, y))
            return x, y

        prev_x, prev_y = self._history[-1] if self._history else (x, y)
        vx = (x - prev_x) * self.velocity_damping
        vy = (y - prev_y) * self.velocity_damping
        speed = float(np.hypot(vx, vy))
        alpha = self._dynamic_alpha(speed)

        sx = alpha * x + (1.0 - alpha) * self._state.x
        sy = alpha * y + (1.0 - alpha) * self._state.y

        self._state = SmoothState(x=sx, y=sy, vx=vx, vy=vy)
        self._history.append((x, y))
        return sx, sy

    @property
    def velocity(self) -> tuple[float, float]:
        if self._state is None:
            return 0.0, 0.0
        return self._state.vx, self._state.vy

    @property
    def speed(self) -> float:
        vx, vy = self.velocity
        return float(np.hypot(vx, vy))

    def is_idle(self, threshold: float) -> bool:
        return self.speed < threshold
