"""Temperature and battery inspection services via /sys, lm-sensors, and psutil."""

from __future__ import annotations

import glob
import os
import time
from pathlib import Path

import psutil

from app.hardware.capabilities import read_text_safe
from app.parsers.sensor_parser import classify_temp, parse_sensors_json
from app.schemas.hardware import BatteryInfo, InspectionMetadata, TemperatureInfo, ThermalSensor
from app.security.executor import SafeCommandExecutor


def inspect_temperatures(executor: SafeCommandExecutor | None = None) -> TemperatureInfo:
    """Inspect thermal sensors from psutil, /sys/class/thermal, and lm-sensors."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked: list[str] = []
    warnings: list[str] = []
    sensors: list[ThermalSensor] = []
    primary_source: str | None = None

    # 1. psutil.sensors_temperatures (Linux native sysfs/hwmon)
    if hasattr(psutil, "sensors_temperatures"):
        sources_checked.append("psutil.sensors_temperatures")
        try:
            temps = psutil.sensors_temperatures()
            for chip, entries in (temps or {}).items():
                for entry in entries:
                    if entry.current is None or entry.current <= -40 or entry.current > 150:
                        continue
                    cur = round(float(entry.current), 1)
                    high = round(float(entry.high), 1) if entry.high else None
                    crit = round(float(entry.critical), 1) if entry.critical else None
                    label = f"{entry.label or 'sensor'} ({chip})"
                    sensors.append(
                        ThermalSensor(
                            label=label,
                            source="hwmon/psutil",
                            current_c=cur,
                            high_c=high,
                            critical_c=crit,
                            status=classify_temp(cur, high, crit),
                        )
                    )
            if sensors:
                primary_source = "hwmon/psutil"
        except Exception as exc:
            warnings.append(f"psutil thermal probe error: {exc}")

    # 2. /sys/class/thermal/thermal_zone* fallback
    if not sensors and os.name == "posix":
        sources_checked.append("/sys/class/thermal")
        for tz_dir in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
            temp_raw = read_text_safe(Path(tz_dir) / "temp")
            tz_type = read_text_safe(Path(tz_dir) / "type") or Path(tz_dir).name
            if temp_raw and temp_raw.lstrip("-").isdigit():
                cur = round(int(temp_raw) / 1000.0, 1)
                if -40 < cur < 150:
                    sensors.append(
                        ThermalSensor(
                            label=tz_type,
                            source="/sys/class/thermal",
                            current_c=cur,
                            status=classify_temp(cur),
                        )
                    )
        if sensors:
            primary_source = "/sys/class/thermal"

    # 3. Optional `sensors -j`
    if not sensors:
        res_s = runner.run("sensors_json")
        sources_checked.append("sensors -j")
        if res_s.status == "success":
            try:
                for s in parse_sensors_json(res_s.stdout):
                    sensors.append(ThermalSensor(**s))
                if sensors:
                    primary_source = "lm-sensors"
            except Exception as exc:
                warnings.append(f"Failed to parse sensors -j: {exc}")

    max_temp = max((s.current_c for s in sensors if s.current_c is not None), default=None)
    if max_temp is None:
        risk = "unknown"
    elif max_temp >= 85.0:
        risk = "high"
    elif max_temp >= 72.0:
        risk = "elevated"
    else:
        risk = "none"

    if not sensors:
        warnings.append(
            "No hardware thermal sensors exposed on this host (common in VMs or hosts without lm-sensors/hwmon drivers)."
        )

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return TemperatureInfo(
        sensors=sensors,
        max_temp_c=max_temp,
        overheating_risk=risk,
        metadata=InspectionMetadata(
            source=primary_source,
            sources_checked=sources_checked,
            confidence="verified" if sensors else "unavailable",
            status="verified" if sensors else "unavailable",
            duration_ms=elapsed,
            warnings=warnings,
            unavailable_reason="No readable thermal sensors detected." if not sensors else None,
        ),
    )


def inspect_battery() -> BatteryInfo:
    """Inspect laptop battery status and health from /sys/class/power_supply/BAT* and psutil."""
    start = time.perf_counter()
    sources_checked: list[str] = []
    warnings: list[str] = []

    name = None
    manufacturer = None
    model_name = None
    status_str = None
    charge_pct = None
    plugged = None
    design_wh = None
    full_wh = None
    health_pct = None
    cycle_count = None
    time_rem = None
    primary_source = None

    if os.name == "posix":
        sources_checked.append("/sys/class/power_supply")
        bat_dirs = sorted(glob.glob("/sys/class/power_supply/BAT*"))
        if bat_dirs:
            bdir = Path(bat_dirs[0])
            primary_source = "/sys/class/power_supply"
            name = bdir.name
            manufacturer = read_text_safe(bdir / "manufacturer")
            model_name = read_text_safe(bdir / "model_name")
            status_str = read_text_safe(bdir / "status")
            cap = read_text_safe(bdir / "capacity")
            if cap and cap.isdigit():
                charge_pct = float(cap)
            cyc = read_text_safe(bdir / "cycle_count")
            if cyc and cyc.isdigit():
                cycle_count = int(cyc)

            # Energy in uWh or Charge in uAh + voltage_now in uV
            e_design = read_text_safe(bdir / "energy_full_design")
            e_full = read_text_safe(bdir / "energy_full")
            if e_design and e_full and e_design.isdigit() and e_full.isdigit() and int(e_design) > 0:
                design_wh = round(int(e_design) / 1_000_000.0, 2)
                full_wh = round(int(e_full) / 1_000_000.0, 2)
                health_pct = round((full_wh / design_wh) * 100.0, 1)
            else:
                c_design = read_text_safe(bdir / "charge_full_design")
                c_full = read_text_safe(bdir / "charge_full")
                v_design = read_text_safe(bdir / "voltage_min_design") or read_text_safe(bdir / "voltage_now")
                if c_design and c_full and c_design.isdigit() and c_full.isdigit() and int(c_design) > 0:
                    health_pct = round((int(c_full) / int(c_design)) * 100.0, 1)
                    if v_design and v_design.isdigit():
                        v_volts = int(v_design) / 1_000_000.0
                        design_wh = round((int(c_design) / 1_000_000.0) * v_volts, 2)
                        full_wh = round((int(c_full) / 1_000_000.0) * v_volts, 2)

    sources_checked.append("psutil.sensors_battery")
    bat = None
    try:
        bat = psutil.sensors_battery()
    except Exception:
        bat = None

    if bat is not None:
        primary_source = primary_source or "psutil"
        if charge_pct is None and bat.percent is not None:
            charge_pct = round(float(bat.percent), 1)
        plugged = bool(bat.power_plugged) if bat.power_plugged is not None else plugged
        if not status_str and plugged is not None:
            status_str = "Charging/AC" if plugged else "Discharging"
        if bat.secsleft not in (None, psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) and bat.secsleft >= 0:
            time_rem = int(bat.secsleft // 60)

    present = (bat is not None) or (primary_source == "/sys/class/power_supply")
    if not present:
        warnings.append("No system battery detected (desktop, VM, or power_supply interface absent).")

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return BatteryInfo(
        present=present,
        name=name,
        manufacturer=manufacturer,
        model_name=model_name,
        status=status_str,
        charge_percent=charge_pct,
        plugged_in=plugged,
        design_capacity_wh=design_wh,
        full_charge_capacity_wh=full_wh,
        health_percent=health_pct,
        cycle_count=cycle_count,
        time_remaining_minutes=time_rem,
        metadata=InspectionMetadata(
            source=primary_source,
            sources_checked=sources_checked,
            confidence="verified" if present else "unavailable",
            status="verified" if present else "unavailable",
            duration_ms=elapsed,
            warnings=warnings,
            unavailable_reason="No battery hardware detected." if not present else None,
        ),
    )
