"""Shared helpers: paths, time, atomic JSON writes, refresh log."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[1]
BA_TZ = ZoneInfo("America/Argentina/Buenos_Aires")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_ba(dt: datetime) -> str:
    return dt.astimezone(BA_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config" / "series.yaml"
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def write_json_atomic(path: Path, obj) -> None:
    """Write JSON via a temp file + rename so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def log_refresh(logfile: Path, when: datetime, series: str, rows: int | None,
                latest: str | None, status: str, message: str = "") -> str:
    """One line per series per run: UTC time | series | rows | latest obs | status | message."""
    line = (f"{iso_utc(when)} | {series} | rows={rows if rows is not None else '-'} | "
            f"latest={latest or '-'} | {status}" + (f" | {message}" if message else ""))
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with open(logfile, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return line
