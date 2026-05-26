"""Settings persistence for AirCursor Pro."""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULTS_PATH = CONFIG_DIR / "defaults.json"
USER_SETTINGS_PATH = CONFIG_DIR / "user_settings.json"
LOGS_DIR = PROJECT_ROOT / "logs"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class Settings:
    """Load, merge, and persist application settings."""

    def __init__(self) -> None:
        self._defaults = self._load_json(DEFAULTS_PATH)
        self._data: dict[str, Any] = deepcopy(self._defaults)
        self.reload()

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any]:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)

    def reload(self) -> None:
        self._data = deepcopy(self._defaults)
        if USER_SETTINGS_PATH.exists():
            try:
                user = self._load_json(USER_SETTINGS_PATH)
                self._data = _deep_merge(self._data, user)
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("Failed to load user settings: %s", exc)

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with USER_SETTINGS_PATH.open("w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2)
        logger.info("Settings saved to %s", USER_SETTINGS_PATH)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def update(self, updates: dict[str, Any]) -> None:
        self._data = _deep_merge(self._data, updates)

    @property
    def data(self) -> dict[str, Any]:
        return deepcopy(self._data)

    def active_region_tuple(self) -> tuple[float, float, float, float]:
        region = self._data["active_region"]
        return (
            float(region["left"]),
            float(region["top"]),
            float(region["right"]),
            float(region["bottom"]),
        )
