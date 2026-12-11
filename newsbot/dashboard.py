from __future__ import annotations

import json
import os
import re
import secrets
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .core import load_events, normalized_events_csv


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("NEWSBOT_DATA_DIR", Path.home() / ".deriv-newsbot"))
COMMON_DIR_VALUE = os.environ.get("NEWSBOT_MT5_COMMON_FILES", "")
COMMON_DIR = Path(COMMON_DIR_VALUE).expanduser() if COMMON_DIR_VALUE else None
TOKEN = os.environ.get("NEWSBOT_TOKEN", "")
CONFIG_PATH = DATA_DIR / "config.json"
PAGE = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
AUDIT_PATH = DATA_DIR / "audit.jsonl"
MAX_CALENDAR_PATH_LENGTH = 512


def audit(action: str, outcome: str, detail: str = "") -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    record = {"utc": datetime.now(timezone.utc).isoformat(), "action": action,
              "outcome": outcome, "detail": detail[:300]}
    with AUDIT_PATH.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, separators=(",", ":")) + "\n")


def heartbeat_health(state: object, now: datetime | None = None) -> dict:
    if not isinstance(state, dict) or not isinstance(state.get("utc"), str):
        return {"state": "missing", "age_seconds": None}
    try:
        timestamp = datetime.fromisoformat(state["utc"].replace("Z", "+00:00"))
    except ValueError:
        return {"state": "invalid", "age_seconds": None}
    if timestamp.tzinfo is None:
        return {"state": "invalid", "age_seconds": None}
    age = ((now or datetime.now(timezone.utc)) - timestamp.astimezone(timezone.utc)).total_seconds()
    if age < -5:
        return {"state": "future", "age_seconds": round(age, 1)}
    if age > 30:
        return {"state": "stale", "age_seconds": round(age, 1)}
    return {"state": "fresh", "age_seconds": round(max(0, age), 1)}


def validate_config(config: object) -> dict:
    if not isinstance(config, dict):
        raise ValueError("configuration must be a JSON object")
    allowed = {"demo_only", "risk_pct", "daily_loss_pct", "max_consecutive_losses", "instruments"}
    if set(config) - allowed:
        raise ValueError("unknown configuration field")
    if config.get("demo_only") is not True:
        raise ValueError("demo_only must remain true")
    instruments = config.get("instruments")
    if not isinstance(instruments, list) or not 1 <= len(instruments) <= 5:
        raise ValueError("configure one to five instruments")
    symbols: set[str] = set()
    for item in instruments:
        if not isinstance(item, dict) or set(item) != {"symbol", "deviation_points", "max_spread_points"}:
            raise ValueError("each instrument needs symbol, deviation_points, max_spread_points")
        symbol = item["symbol"]
        if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9._#-]{1,40}", symbol) or symbol in symbols:
            raise ValueError("instrument symbols must be non-empty and unique")
        symbols.add(symbol)
        for key in ("deviation_points", "max_spread_points"):
            if isinstance(item[key], bool) or not isinstance(item[key], int) or item[key] <= 0:
                raise ValueError(f"{key} must be a positive integer")
    for key, low, high in (("risk_pct", 0.01, 0.25), ("daily_loss_pct", 0.1, 1.0)):
        value = config.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
    losses = config.get("max_consecutive_losses")
    if isinstance(losses, bool) or not isinstance(losses, int) or not 1 <= losses <= 3:
        raise ValueError("max_consecutive_losses must be 1 to 3")
    return config


def serialize_mt5_config(config: dict) -> str:
    config = validate_config(config)
    lines = ["kind,symbol,value1,value2,value3",
             f"global,ALL,{config['risk_pct']},{config['daily_loss_pct']},{config['max_consecutive_losses']}"]
    for item in config["instruments"]:
        lines.append(f"instrument,{item['symbol']},{item['deviation_points']},{item['max_spread_points']},0")
    return "\n".join(lines) + "\n"


class Handler(BaseHTTPRequestHandler):
    server_version = "NewsBotMonitor/0.1"

    def _json(self, status: int, value: object) -> None:
        data = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        if not TOKEN:
            self._json(503, {"error": "NEWSBOT_TOKEN is not configured"})
            return False
        if not secrets.compare_digest(self.headers.get("X-NewsBot-Token", ""), TOKEN):
            self._json(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not self._authorized():
            return
        if path == "/api/status":
            if COMMON_DIR is None:
                self._json(503, {"error": "NEWSBOT_MT5_COMMON_FILES is not configured"})
                return
            pause = COMMON_DIR / "newsbot.pause"
            heartbeat = COMMON_DIR / "newsbot_heartbeat.json"
            try:
                state = json.loads(heartbeat.read_text(encoding="utf-8")) if heartbeat.exists() else None
            except (OSError, json.JSONDecodeError):
                state = None
            health = heartbeat_health(state)
            self._json(200, {"paused": pause.exists(), "heartbeat": state, "heartbeat_health": health,
                             "config": json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else None,
                             "events_file_present": (COMMON_DIR / "news_events.csv").exists()})
        elif path == "/api/config":
            self._json(200, json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._authorized():
            return
        path = urlparse(self.path).path
        if path in {"/api/pause", "/api/resume"}:
            if COMMON_DIR is None:
                self._json(503, {"error": "NEWSBOT_MT5_COMMON_FILES is not configured"})
                return
            COMMON_DIR.mkdir(parents=True, exist_ok=True)
            pause = COMMON_DIR / "newsbot.pause"
            if path.endswith("pause"):
                pause.write_text("Paused by authenticated monitor\n", encoding="utf-8")
                audit("pause", "ok")
            else:
                pause.unlink(missing_ok=True)
                audit("resume", "ok", "operator must independently review risk and positions")
            self._json(200, {"paused": pause.exists()})
        elif path == "/api/import-events":
            try:
                if COMMON_DIR is None:
                    raise ValueError("NEWSBOT_MT5_COMMON_FILES is not configured")
                raw_source = self.headers.get("X-Calendar-CSV", "")
                if not raw_source or len(raw_source) > MAX_CALENDAR_PATH_LENGTH:
                    raise ValueError("calendar path is missing or too long")
                source = Path(raw_source).expanduser().resolve(strict=True)
                if not source.is_file() or source.suffix.lower() != ".csv":
                    raise ValueError("calendar source must be an existing CSV file")
                events = load_events(source)
                target = COMMON_DIR / "news_events.csv"
                COMMON_DIR.mkdir(parents=True, exist_ok=True)
                temp = target.with_suffix(".csv.tmp")
                temp.write_text(normalized_events_csv(events), encoding="ascii", newline="")
                temp.replace(target)
                audit("import_events", "ok", f"count={len(events)} source={source.name}")
                self._json(200, {"imported": len(events), "destination": str(target)})
            except (OSError, ValueError) as exc:
                audit("import_events", "rejected", str(exc))
                self._json(400, {"error": str(exc)})
        else:
            self._json(404, {"error": "not found"})

    def do_PUT(self) -> None:
        if not self._authorized():
            return
        if urlparse(self.path).path != "/api/config":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 16_384:
                raise ValueError("request body size is invalid")
            config = validate_config(json.loads(self.rfile.read(length)))
            if COMMON_DIR is None:
                raise ValueError("NEWSBOT_MT5_COMMON_FILES is not configured")
            COMMON_DIR.mkdir(parents=True, exist_ok=True)
            temp = COMMON_DIR / "newsbot_config.csv.tmp"
            temp.write_text(serialize_mt5_config(config), encoding="ascii")
            temp.replace(COMMON_DIR / "newsbot_config.csv")
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            audit("publish_config", "ok", f"instruments={len(config['instruments'])}")
            self._json(200, {"saved": True, "note": "Demo configuration published; restart the EA to load it."})
        except (ValueError, json.JSONDecodeError) as exc:
            audit("publish_config", "rejected", str(exc))
            self._json(400, {"error": str(exc)})

    def log_message(self, fmt: str, *args: object) -> None:
        print("monitor", self.address_string(), fmt % args)


def main() -> None:
    host = os.environ.get("NEWSBOT_HOST", "127.0.0.1")
    port = int(os.environ.get("NEWSBOT_PORT", "8765"))
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise SystemExit("Refusing non-loopback bind. Put a TLS reverse proxy in front and follow SECURITY.md.")
    if not TOKEN or len(TOKEN) < 32:
        raise SystemExit("Set NEWSBOT_TOKEN to a random value with at least 32 characters.")
    if COMMON_DIR is None:
        raise SystemExit("Set NEWSBOT_MT5_COMMON_FILES to the MT5 Common/Files directory.")
    print(f"NewsBot monitor on http://{host}:{port}; data directory: {DATA_DIR}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
