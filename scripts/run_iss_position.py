#!/usr/bin/env python3
"""Run the ISS Now Position Scraper Apify Actor and log position, distance and overhead alerts.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import pathlib
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~iss-now-position-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/iss-now-position-scraper"
DEFAULT_MAX_RESULTS = 1
DEFAULT_RADIUS_KM = 1000
DEFAULT_COOLDOWN_MINUTES = 30
DEFAULT_MAX_AGE_SECONDS = 900
EARTH_RADIUS_KM = 6371.0088
COMPASS_POINTS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def env_number(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def clean(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\u00a0", " ").split())


def to_number(value: object, label: str, low: float, high: float, fallback: float | None = None) -> float:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if fallback is not None:
            return fallback
        raise ValueError(f"{label} is required")
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number between {low} and {high}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number between {low} and {high}") from exc
    if not math.isfinite(number) or number < low or number > high:
        raise ValueError(f"{label} must be a number between {low} and {high}")
    return number


def build_input(*, max_results: object = DEFAULT_MAX_RESULTS) -> dict:
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if isinstance(max_results, float) and max_results != limit:
        raise ValueError("max_results must be an integer between 1 and 1000")
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {"maxResults": limit}


def build_settings(
    *,
    observer_latitude: object = None,
    observer_longitude: object = None,
    overhead_radius_km: object = DEFAULT_RADIUS_KM,
    alert_cooldown_minutes: object = DEFAULT_COOLDOWN_MINUTES,
    max_snapshot_age_seconds: object = DEFAULT_MAX_AGE_SECONDS,
) -> dict:
    return {
        "observer_latitude": to_number(observer_latitude, "observer_latitude", -90, 90),
        "observer_longitude": to_number(observer_longitude, "observer_longitude", -180, 180),
        "overhead_radius_km": to_number(overhead_radius_km, "overhead_radius_km", 1, 20000, DEFAULT_RADIUS_KM),
        "alert_cooldown_minutes": to_number(
            alert_cooldown_minutes, "alert_cooldown_minutes", 1, 1440, DEFAULT_COOLDOWN_MINUTES
        ),
        "max_snapshot_age_seconds": to_number(
            max_snapshot_age_seconds, "max_snapshot_age_seconds", 30, 86400, DEFAULT_MAX_AGE_SECONDS
        ),
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def compass_point(degrees: float) -> str:
    return COMPASS_POINTS[int((degrees + 22.5) // 45) % 8]


def parse_snapshot(response: object) -> tuple[dict | None, str]:
    """Return (normalized position, error message) from an Actor dataset response."""
    rows: object = response
    if isinstance(response, dict):
        if response.get("error"):
            error = response["error"]
            message = error.get("message") if isinstance(error, dict) else error
            return None, clean(message or "Actor error")[:180] or "Actor error"
        if isinstance(response.get("items"), list):
            rows = response["items"]
        elif isinstance(response.get("data"), list):
            rows = response["data"]
        elif response.get("status") == "no_results":
            return None, ""
        else:
            rows = [response]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return None, "unexpected Actor response"
    candidates = []
    for row in rows:
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        try:
            timestamp = int(float(row.get("timestamp")))
            latitude = float(row.get("latitude"))
            longitude = float(row.get("longitude"))
        except (TypeError, ValueError):
            continue
        if timestamp <= 0 or not (math.isfinite(latitude) and -90 <= latitude <= 90):
            continue
        if not (math.isfinite(longitude) and -180 <= longitude <= 180):
            continue
        candidates.append({
            "timestamp": timestamp,
            "observed_at": datetime.fromtimestamp(timestamp, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "latitude": latitude,
            "longitude": longitude,
            "message": clean(row.get("message")),
            "source": clean(row.get("source")) or "Open Notify ISS",
            "scraped_at": clean(row.get("scraped_at")),
        })
    if not candidates:
        return None, ""
    candidates.sort(key=lambda item: item["timestamp"], reverse=True)
    return candidates[0], ""


def evaluate_snapshot(
    snapshot: dict,
    settings: dict,
    state: object,
    *,
    now_ms: int,
) -> tuple[dict | None, dict]:
    """Enrich one snapshot with distance, bearing, speed and overhead alert state."""
    previous_state = state if isinstance(state, dict) else {}
    timestamp = int(snapshot["timestamp"])
    latitude = float(snapshot["latitude"])
    longitude = float(snapshot["longitude"])
    age_seconds = max(0, int(now_ms // 1000) - timestamp)
    if age_seconds > settings["max_snapshot_age_seconds"]:
        return None, previous_state
    if previous_state.get("last_timestamp") == timestamp:
        return None, previous_state

    previous = previous_state.get("last_position") if isinstance(previous_state.get("last_position"), dict) else None
    speed_kmh = None
    heading_deg = None
    if previous:
        try:
            prev_lat = float(previous["latitude"])
            prev_lon = float(previous["longitude"])
            prev_ts = int(previous["timestamp"])
        except (KeyError, TypeError, ValueError):
            prev_lat = prev_lon = prev_ts = None
        if prev_lat is not None and prev_ts is not None:
            dt = timestamp - prev_ts
            if 0 < dt <= 3600:
                speed_kmh = round(haversine_km(prev_lat, prev_lon, latitude, longitude) / (dt / 3600))
                heading_deg = round(bearing_deg(prev_lat, prev_lon, latitude, longitude), 1)

    distance_raw = haversine_km(settings["observer_latitude"], settings["observer_longitude"], latitude, longitude)
    bearing_raw = bearing_deg(settings["observer_latitude"], settings["observer_longitude"], latitude, longitude)
    overhead = distance_raw <= settings["overhead_radius_km"]
    was_overhead = bool(previous.get("overhead")) if previous else False
    if overhead:
        transition = "inside" if was_overhead else "entered"
    else:
        transition = "left" if was_overhead else "outside"
    last_alert_at = previous_state.get("last_alert_at") if isinstance(previous_state.get("last_alert_at"), int) else 0
    cooldown_passed = not last_alert_at or now_ms - last_alert_at >= settings["alert_cooldown_minutes"] * 60 * 1000
    alert_due = bool(overhead and cooldown_passed)
    if alert_due:
        last_alert_at = now_ms
    tracked_positions = int(previous_state.get("tracked_positions") or 0) + 1
    row = {
        **snapshot,
        "latitude": latitude,
        "longitude": longitude,
        "observer_latitude": settings["observer_latitude"],
        "observer_longitude": settings["observer_longitude"],
        "distance_km": round(distance_raw, 1),
        "bearing_deg": round(bearing_raw, 1),
        "bearing_compass": compass_point(bearing_raw),
        "overhead": overhead,
        "overhead_transition": transition,
        "alert_due": alert_due,
        "position_age_seconds": age_seconds,
        "speed_kmh": speed_kmh,
        "heading_deg": heading_deg,
        "tracked_positions": tracked_positions,
    }
    row["alert_message"] = (
        f"ISS overhead alert: {row['distance_km']} km away, bearing {row['bearing_deg']} deg "
        f"{row['bearing_compass']}. Position {row['latitude']}, {row['longitude']} at "
        f"{row['observed_at']} ({row['source']})."
        if alert_due
        else ""
    )
    next_state = {
        "last_timestamp": timestamp,
        "last_position": {
            "latitude": latitude,
            "longitude": longitude,
            "timestamp": timestamp,
            "overhead": overhead,
        },
        "last_alert_at": last_alert_at,
        "tracked_positions": tracked_positions,
    }
    return row, next_state


def format_digest(row: dict) -> str:
    status = row.get("overhead_transition") or "outside"
    lines = [
        f"ISS position {row['observed_at']}: {row['latitude']}, {row['longitude']}",
        f"Distance {row['distance_km']} km from observer at {row['observer_latitude']}, {row['observer_longitude']}; "
        f"bearing {row['bearing_deg']} deg {row['bearing_compass']} ({status})",
    ]
    if row.get("speed_kmh") is not None:
        lines.append(f"Speed since previous snapshot: {row['speed_kmh']} km/h, heading {row['heading_deg']} deg")
    if row.get("alert_due"):
        lines.append(f"ALERT: {row['alert_message']}")
    lines.append(f"Tracked positions: {row['tracked_positions']} | Source: {row['source']}")
    lines.append(f"Powered by {ACTOR_URL}")
    return "\n".join(lines)


def request_snapshot(
    endpoint: str,
    payload: dict,
    token: str,
    *,
    probe: bool = False,
    timeout: int = 120,
) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "iss-now-position-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            error_payload = json.loads(detail)
        except json.JSONDecodeError:
            error_payload = {}
        error = error_payload.get("error") if isinstance(error_payload, dict) else None
        if exc.code == 400 and isinstance(error, dict) and error.get("type") == "run-failed":
            print(
                "ISS snapshot run returned no rows: ",
                clean(error.get("message"))[:200],
                file=sys.stderr,
            )
            return []
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def post_slack(webhook_url: str, text: str, *, probe: bool = False, timeout: int = 15) -> bool:
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "iss-now-position-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Slack webhook failed with HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Slack webhook failed: {exc.reason}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<ISS_POSITION_EOF\n{value}\nISS_POSITION_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def load_state(path: str) -> dict:
    if not path:
        return {}
    state_path = pathlib.Path(path)
    if not state_path.is_file():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"state file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"state file {path} must contain a JSON object")
    return data


def write_csv(path: str, rows: list[dict]) -> None:
    columns = [
        "timestamp", "observed_at", "latitude", "longitude", "observer_latitude",
        "observer_longitude", "distance_km", "bearing_deg", "bearing_compass",
        "overhead", "overhead_transition", "alert_due", "position_age_seconds",
        "speed_kmh", "heading_deg", "tracked_positions", "message", "source",
        "scraped_at",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in columns})
    output_path = pathlib.Path(path)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(buffer.getvalue(), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the ISS Now Position Scraper Actor and log position changes.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("ISS_APIFY_TOKEN"))
    parser.add_argument("--max-results", type=int, default=int(env_number("ISS_MAX_RESULTS", DEFAULT_MAX_RESULTS)))
    parser.add_argument("--observer-latitude", default=os.environ.get("ISS_OBSERVER_LATITUDE", "51.5074"))
    parser.add_argument("--observer-longitude", default=os.environ.get("ISS_OBSERVER_LONGITUDE", "-0.1278"))
    parser.add_argument("--overhead-radius-km", type=float, default=env_number("ISS_OVERHEAD_RADIUS_KM", DEFAULT_RADIUS_KM))
    parser.add_argument("--alert-cooldown-minutes", type=float, default=env_number("ISS_ALERT_COOLDOWN_MINUTES", DEFAULT_COOLDOWN_MINUTES))
    parser.add_argument("--max-snapshot-age-seconds", type=float, default=env_number("ISS_MAX_SNAPSHOT_AGE_SECONDS", DEFAULT_MAX_AGE_SECONDS))
    parser.add_argument("--state-file", default=os.environ.get("ISS_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("ISS_OUTPUT_PATH", "iss-position.json"))
    parser.add_argument("--csv-output", default=os.environ.get("ISS_CSV_PATH", ""))
    parser.add_argument("--digest-output", default=os.environ.get("ISS_DIGEST_PATH", ""))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--slack-webhook-url", default=os.environ.get("ISS_SLACK_WEBHOOK_URL", ""))
    parser.add_argument("--endpoint", default=os.environ.get("ISS_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and settings and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(max_results=args.max_results)
        settings = build_settings(
            observer_latitude=args.observer_latitude,
            observer_longitude=args.observer_longitude,
            overhead_radius_km=args.overhead_radius_km,
            alert_cooldown_minutes=args.alert_cooldown_minutes,
            max_snapshot_age_seconds=args.max_snapshot_age_seconds,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps({"endpoint": args.endpoint, "input": payload, "settings": settings}, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_snapshot(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    snapshot, error = parse_snapshot(response)
    if error:
        print(f"Apify response error: {error}", file=sys.stderr)
        return 1
    rows: list[dict] = []
    digest = "ISS position watch: no new snapshot"
    state = load_state(args.state_file)
    if snapshot is None:
        print("ISS snapshot run returned no valid position snapshot", file=sys.stderr)
    else:
        row, next_state = evaluate_snapshot(
            snapshot,
            settings,
            state,
            now_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
        )
        if row is None:
            print("ISS snapshot skipped: stale reading or duplicate timestamp", file=sys.stderr)
        else:
            rows.append(row)
            digest = format_digest(row)
            state = next_state

    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.csv_output:
        write_csv(args.csv_output, rows)
    if args.digest_output:
        digest_path = pathlib.Path(args.digest_output)
        if digest_path.parent and not digest_path.parent.exists():
            digest_path.parent.mkdir(parents=True, exist_ok=True)
        digest_path.write_text(digest + "\n", encoding="utf-8")
    if args.state_file and rows:
        state_path = pathlib.Path(args.state_file)
        if state_path.parent and not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(rows)} ISS position snapshot(s) to {output_path}")
    if rows and rows[0].get("alert_due") and args.slack_webhook_url:
        try:
            post_slack(args.slack_webhook_url, rows[0]["alert_message"], probe=args.probe)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Slack alert sent")
    if args.github_output:
        alert_due = bool(rows and rows[0].get("alert_due"))
        write_github_output(
            args.github_output,
            {
                "count": str(len(rows)),
                "alert_due": "true" if alert_due else "false",
                "overhead": "true" if rows and rows[0].get("overhead") else "false",
                "distance_km": str(rows[0]["distance_km"]) if rows else "",
                "digest": digest,
                "output_path": str(output_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
