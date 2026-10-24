"""Domain logic for the Cornell Safecast Aggregator API: load, check and shape the bundled export files.

PROPOSAL / prototype, not part of the ratified Safecast system.

No web framework is imported here (posit-dlc layout rule: the logic that matters is testable on its own
and readable without the routing). app.py is the thin layer on top.

The data is a folder of JSON files written by aggregator/export_summary_json.py and copied in by
sync_data.py:  latest.json  plus the chart files it names in each device's "chart_file".
Nothing here reaches the network, a database or a bucket, and no credential is needed.

Rules this module keeps:
  * Every value is served inside a block that carries its unit and its time window.
  * Devices are never compared with each other: every view is about one device, or a plain list of
    independent devices; nothing here ranks, totals or averages across devices.
  * Place names must say "approx." (they are readings of coordinates, not Safecast data).
  * If the files are missing or break these rules, the API says so (503) instead of serving them.

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

__version__ = "0.1.0"
SCHEMA_VERSION = 1
STATIC_NOTE = ("Version 1 serves a saved snapshot bundled with the API. It is not a live feed: "
               "data_generated_at says when the snapshot was made.")


class DataError(Exception):
    """The bundled data is missing or breaks a rule. The message is plain English and safe to show."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise DataError(message)


def _strict_json(path: Path):
    """Read JSON, refusing NaN and Infinity (they are not valid JSON and would reach the browser)."""
    def refuse(token):
        raise ValueError(f"the number {token} is not valid JSON")
    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse)
    except FileNotFoundError:
        raise DataError(f"{path.name} was not found in the data folder")
    except (OSError, ValueError) as exc:
        raise DataError(f"{path.name} could not be read as JSON: {exc}")


def _inside(root: Path, rel) -> Path:
    """A path named by the data, which must stay inside the data folder."""
    _need(isinstance(rel, str) and rel != "", "a device has no chart_file")
    rel_path = Path(rel)
    _need(not rel_path.is_absolute() and ".." not in rel_path.parts,
          f"chart_file {rel!r} must be a relative path inside the data folder")
    resolved = (root / rel_path).resolve()
    _need(resolved.is_relative_to(root.resolve()), f"chart_file {rel!r} points outside the data folder")
    return resolved


def _check_block(block, kind: str, device_id: int) -> None:
    _need(isinstance(block, dict), f"device {device_id}: the {kind} block is missing")
    for key in ("unit", "window_start", "window_end", "min_readings", "points"):
        _need(key in block, f"device {device_id}: the {kind} block has no {key}")
    _need(isinstance(block["points"], list) and block["points"], f"device {device_id}: the {kind} block has no points")


def load_bundle(data_dir: Path) -> "Bundle":
    """Read latest.json and every chart file it names, and check the rules. Raises DataError."""
    data_dir = Path(data_dir)
    latest = _strict_json(data_dir / "latest.json")
    _need(isinstance(latest, dict), "latest.json is not an object")
    _need(latest.get("schema_version") == SCHEMA_VERSION, f"latest.json has schema_version {latest.get('schema_version')!r}, expected {SCHEMA_VERSION}")
    for key in ("generated_at", "credit", "note", "devices", "sites"):
        _need(key in latest, f"latest.json has no {key}")
    _need("Safecast" in latest["credit"], "latest.json has no Safecast credit")
    _need(isinstance(latest["devices"], list) and latest["devices"], "latest.json lists no devices")

    charts, seen = {}, set()
    for card in latest["devices"]:
        device_id = card.get("device_id")
        _need(isinstance(device_id, int), "a device has no integer device_id")
        _need(device_id not in seen, f"device {device_id} is listed twice")
        seen.add(device_id)
        _need(isinstance(card.get("unit"), str) and card["unit"], f"device {device_id} has no unit")
        _need(isinstance(card.get("latest"), dict) and "captured_at" in card["latest"] and "value" in card["latest"],
              f"device {device_id} has no latest reading")
        _need(isinstance(card.get("own_history"), list) and card["own_history"], f"device {device_id} has no own_history")
        for h in card["own_history"]:
            _need("window_start" in h and "window_end" in h and "window_label" in h, f"device {device_id}: an own_history entry has no time window")
        _need("approx" in str(card.get("site_name", "")).lower(),
              f"device {device_id}: the place name {card.get('site_name')!r} does not say approx.")
        doc = _strict_json(_inside(data_dir, card.get("chart_file")))
        _need(doc.get("device_id") == device_id, f"the chart file for device {device_id} belongs to device {doc.get('device_id')}")
        _check_block(doc.get("hourly"), "hourly", device_id)
        _check_block(doc.get("daily"), "daily", device_id)
        _need(doc["hourly"]["unit"] == card["unit"] == doc["daily"]["unit"], f"device {device_id}: the units do not agree")
        charts[device_id] = doc
    return Bundle(latest, charts)


class Bundle:
    """The checked data, ready to serve. Read-only."""

    def __init__(self, latest: dict, charts: dict[int, dict]):
        self.latest = latest
        self.charts = charts
        self.devices = {d["device_id"]: d for d in latest["devices"]}

    @property
    def device_ids(self) -> list[int]:
        return sorted(self.devices)

    # ---- views: each returns plain dicts shaped for the response models ----

    def health(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        parse = lambda text: datetime.fromisoformat(text.replace("Z", "+00:00"))
        generated = parse(self.latest["generated_at"])
        newest = max(d["latest"]["captured_at"] for d in self.devices.values())   # freshness only, not a value
        hours = lambda since: round((now - since).total_seconds() / 3600, 1)
        # Two different ages, on purpose: the snapshot file can be new while the readings in it are old.
        return {"status": "ok", "version": __version__, "data_generated_at": self.latest["generated_at"],
                "newest_reading_at": newest, "snapshot_age_hours": hours(generated),
                "newest_reading_age_hours": hours(parse(newest)),
                "device_count": len(self.devices), "note": STATIC_NOTE}

    def _device_row(self, d: dict) -> dict:
        return {"device_id": d["device_id"], "latitude": d.get("latitude"), "longitude": d.get("longitude"),
                "position_fixed": bool(d.get("position_fixed")), "unit": d["unit"]}

    def sites(self) -> dict:
        out = []
        for s in self.latest["sites"]:
            members = [self._device_row(self.devices[i]) for i in sorted(s["device_ids"]) if i in self.devices]
            out.append({"site_id": s["site_id"], "name": s["name"], "name_is_approximate": True, "devices": members})
        unnamed = [self._device_row(self.devices[i]) for i in self.device_ids if self.devices[i].get("site_id") is None]
        return {"generated_at": self.latest["generated_at"], "credit": self.latest["credit"], "note": self.latest["note"],
                "sites": out, "unnamed_devices": unnamed}

    def latest_view(self) -> dict:
        devices = []
        for device_id in self.device_ids:
            d = self.devices[device_id]
            card = {k: v for k, v in d.items() if k != "chart_file"}                       # internal file name stays internal
            card["latest"] = {**d["latest"], "unit": d["unit"]}                              # the value carries its unit
            card["own_history"] = [{**h, "unit": d["unit"]} for h in d["own_history"]]     # and each window carries it too
            devices.append(card)
        doc = {k: self.latest[k] for k in ("schema_version", "generated_at", "credit", "note", "region", "settings") if k in self.latest}
        doc["devices"] = devices
        return doc

    def series(self, device_id: int, kind: str) -> dict | None:
        if device_id not in self.devices:
            return None
        d, doc, block = self.devices[device_id], self.charts[device_id], self.charts[device_id][kind]
        return {"schema_version": doc.get("schema_version", SCHEMA_VERSION), "generated_at": doc["generated_at"],
                "credit": doc["credit"], "note": doc["note"], "device_id": device_id, "site_id": d.get("site_id"),
                "site_name": d["site_name"], "name_is_approximate": True, "unit": block["unit"],
                "window_start": block["window_start"], "window_end": block["window_end"],
                "min_readings": block["min_readings"], "points": block["points"]}


class Store:
    """Holds the bundle, or the reason there isn't one."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.bundle: Bundle | None = None
        self.error: str | None = None
        try:
            self.bundle = load_bundle(self.data_dir)
        except DataError as exc:
            self.error = str(exc)
