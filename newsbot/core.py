from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Event:
    event_id: str
    release_utc: datetime
    source_updated_utc: datetime
    currency: str
    impact: str
    actual: float
    forecast: float
    direction_good: str
    instrument: str
    sensitivity: int
    revised: bool


@dataclass(frozen=True)
class Signal:
    event_id: str
    instrument: str
    side: str
    release_utc: datetime


REQUIRED_COLUMNS = {
    "event_id", "release_utc", "source_updated_utc", "currency", "impact", "actual", "forecast",
    "direction_good", "instrument", "sensitivity", "revised", "mapping_verified",
}


def parse_utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("release_utc must be ISO-8601 with a UTC offset") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("release_utc must include a timezone offset")
    return parsed.astimezone(timezone.utc)


def _boolean(value: str, field: str) -> bool:
    lowered = value.strip().lower()
    if lowered not in {"true", "false"}:
        raise ValueError(f"{field} must be true or false")
    return lowered == "true"


def load_events(path: str | Path, *, now: datetime | None = None,
                max_age_seconds: int = 900, max_source_age_seconds: int = 300) -> list[Event]:
    """Load fresh, unique events. Reject the entire file on malformed/ambiguous rows."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None or max_age_seconds <= 0 or max_source_age_seconds <= 0:
        raise ValueError("now must be timezone-aware and max_age_seconds must be positive")
    now = now.astimezone(timezone.utc)
    events: list[Event] = []
    seen: set[tuple[str, str]] = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"missing required columns: {sorted(REQUIRED_COLUMNS - set(reader.fieldnames or []))}")
        for line, row in enumerate(reader, start=2):
            try:
                event_id = (row["event_id"] or "").strip()
                if not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", event_id):
                    raise ValueError("event_id contains unsupported characters or is empty")
                release = parse_utc(row["release_utc"] or "")
                source_updated = parse_utc(row["source_updated_utc"] or "")
                age = (now - release).total_seconds()
                if age < 0 or age > max_age_seconds:
                    raise ValueError("event is future-dated or stale")
                source_age = (now - source_updated).total_seconds()
                if source_age < 0 or source_age > max_source_age_seconds:
                    raise ValueError("source update timestamp is future-dated or stale")
                currency = (row["currency"] or "").strip().upper()
                impact = (row["impact"] or "").strip().lower()
                direction = (row["direction_good"] or "").strip().lower()
                instrument = (row["instrument"] or "").strip()
                dedup_key = (event_id, instrument)
                if not re.fullmatch(r"[A-Za-z0-9._#-]{1,40}", instrument) or dedup_key in seen:
                    raise ValueError("instrument is empty or event/instrument mapping is duplicated")
                sensitivity = int(row["sensitivity"] or "0")
                actual = float(row["actual"] or "nan")
                forecast = float(row["forecast"] or "nan")
                revised = _boolean(row["revised"] or "", "revised")
                verified = _boolean(row["mapping_verified"] or "", "mapping_verified")
                if not re.fullmatch(r"[A-Za-z]{3}", currency) or impact != "high" or not instrument:
                    raise ValueError("currency, high impact, and exact instrument mapping are required")
                if direction not in {"higher", "lower"} or sensitivity not in {-1, 1}:
                    raise ValueError("direction mapping must be higher/lower and sensitivity must be -1 or 1")
                if not math.isfinite(actual) or not math.isfinite(forecast) or not verified:
                    raise ValueError("actual/forecast must be finite and instrument mapping must be verified")
                events.append(Event(event_id, release, source_updated, currency, impact, actual, forecast,
                                    direction, instrument, sensitivity, revised))
                seen.add(dedup_key)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"line {line}: {exc}") from exc
    return events


def normalized_events_csv(events: list[Event]) -> str:
    """Serialize validated events with canonical UTC timestamps for the EA."""
    fields = ["event_id", "release_utc", "source_updated_utc", "currency", "impact", "actual", "forecast",
              "direction_good", "instrument", "sensitivity", "revised", "mapping_verified"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for event in events:
        writer.writerow({
            "event_id": event.event_id,
            "release_utc": event.release_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_updated_utc": event.source_updated_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "currency": event.currency,
            "impact": event.impact,
            "actual": format(event.actual, ".15g"),
            "forecast": format(event.forecast, ".15g"),
            "direction_good": event.direction_good,
            "instrument": event.instrument,
            "sensitivity": event.sensitivity,
            "revised": str(event.revised).lower(),
            "mapping_verified": "true",
        })
    return stream.getvalue()


def resolve_signal(event: Event, *, now: datetime, min_delay_seconds: int = 30,
                   max_age_seconds: int = 900) -> Signal | None:
    if now.tzinfo is None or now.utcoffset() is None or min_delay_seconds < 30 or max_age_seconds <= min_delay_seconds:
        raise ValueError("now must be timezone-aware, delay at least 30 seconds, and max age greater than delay")
    now = now.astimezone(timezone.utc)
    age = (now - event.release_utc).total_seconds()
    if age < min_delay_seconds or age > max_age_seconds or event.revised:
        return None
    delta = event.actual - event.forecast
    if event.direction_good == "lower":
        delta = -delta
    score = delta * event.sensitivity
    if score == 0:
        return None
    return Signal(event.event_id, event.instrument, "BUY" if score > 0 else "SELL", event.release_utc)


def calculate_volume(*, equity: float, risk_fraction: float, stop_distance: float,
                     tick_size: float, tick_value_loss: float, volume_min: float,
                     volume_max: float, volume_step: float,
                     estimated_round_trip_cost_per_lot: float = 0.0) -> float:
    """Size downward to broker step using loss-side tick value and estimated costs."""
    values = (equity, risk_fraction, stop_distance, tick_size, tick_value_loss,
              volume_min, volume_max, volume_step)
    if not all(math.isfinite(v) for v in values) or any(v <= 0 for v in values):
        raise ValueError("equity, risk, stop, tick data, and volume limits must be positive and finite")
    if not math.isfinite(estimated_round_trip_cost_per_lot) or estimated_round_trip_cost_per_lot < 0:
        raise ValueError("estimated round-trip cost must be finite and non-negative")
    if risk_fraction > 0.0025:
        raise ValueError("risk_fraction exceeds the 0.25% hard cap")
    if volume_min > volume_max:
        raise ValueError("volume minimum exceeds maximum")
    risk_cash = equity * risk_fraction
    per_lot_loss = (stop_distance / tick_size) * tick_value_loss + max(0.0, estimated_round_trip_cost_per_lot)
    raw = risk_cash / per_lot_loss
    volume_cap = math.floor((volume_max + 1e-12) / volume_step) * volume_step
    stepped = math.floor((raw + 1e-12) / volume_step) * volume_step
    if stepped + 1e-12 < volume_min:
        raise ValueError("risk-sized volume is below broker minimum; trade skipped")
    stepped = min(stepped, volume_cap)
    if stepped + 1e-12 < volume_min:
        raise ValueError("broker maximum does not permit a valid volume step")
    decimals = max(0, min(8, len(f"{volume_step:.8f}".rstrip("0").split(".")[-1])))
    return round(stepped, decimals)


def risk_halt(*, daily_loss_fraction: float, consecutive_losses: int,
              daily_limit: float = 0.01, loss_limit: int = 3) -> str | None:
    if daily_loss_fraction >= daily_limit:
        return "daily loss limit reached"
    if consecutive_losses >= loss_limit:
        return "consecutive loss limit reached"
    return None
