"""Download and locate MediaPipe hand landmarker model assets."""

from __future__ import annotations

import logging
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_DIR = Path(__file__).resolve().parent.parent / "assets" / "models"
MODEL_PATH = MODEL_DIR / "hand_landmarker.task"


def ensure_hand_model() -> Path:
    """Return path to hand_landmarker.task, downloading if missing."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1000:
        return MODEL_PATH

    logger.info("Downloading hand_landmarker.task …")
    try:
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    except Exception as exc:
        if MODEL_PATH.exists():
            MODEL_PATH.unlink(missing_ok=True)
        raise RuntimeError(
            f"Failed to download hand landmarker model: {exc}"
        ) from exc
    logger.info("Model saved to %s", MODEL_PATH)
    return MODEL_PATH
