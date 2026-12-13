"""Parsers for lm-sensors JSON output and thermal status classification."""

from __future__ import annotations

import json
from typing import Any


def classify_temp(current_c: float | None, high_c: float | None = None, critical_c: float | None = None) -> str:
    if current_c is None:
        return "unavailable"
    if critical_c is not None and current_c >= critical_c:
        return "critical"
    if high_c is not None and current_c >= high_c:
        return "hot"
    if current_c >= 90.0:
        return "critical"
    if current_c >= 80.0:
        return "hot"
    if current_c >= 65.0:
        return "warm"
    return "normal"


def parse_sensors_json(stdout: str) -> list[dict[str, Any]]:
    """Parse `sensors -j` output into normalized thermal sensor entries."""
    if not stdout.strip():
        return []
    payload = json.loads(stdout)
    sensors: list[dict[str, Any]] = []
    for chip, chip_data in payload.items():
        if not isinstance(chip_data, dict):
            continue
        for feature, readings in chip_data.items():
            if not isinstance(readings, dict):
                continue
            cur = None
            high = None
            crit = None
            for k, v in readings.items():
                if not isinstance(v, (int, float)):
                    continue
                if k.endswith("_input") and "temp" in k:
                    cur = round(float(v), 1)
                elif k.endswith("_max") and "temp" in k:
                    high = round(float(v), 1)
                elif k.endswith("_crit") and "temp" in k:
                    crit = round(float(v), 1)
            if cur is not None:
                sensors.append(
                    {
                        "label": f"{feature} ({chip})",
                        "source": "lm-sensors",
                        "current_c": cur,
                        "high_c": high,
                        "critical_c": crit,
                        "status": classify_temp(cur, high, crit),
                    }
                )
    return sensors
