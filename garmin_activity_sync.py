import os
import io
import math
import zipfile

from collections import defaultdict
from statistics import mean, median
from datetime import date, datetime, timezone

from fitparse import FitFile
from supabase import create_client
from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)

SEASON_START = date(2026, 11, 23)
PARSER_VERSION = 1
MAX_IMPORTS = 20
SAMPLE_SECONDS = 5

RUN_TYPES = {
    "running",
    "treadmill_running",
    "trail_running",
    "track_running",
    "indoor_running",
    "virtual_running",
}


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def average(values):
    values = [v for v in values if v is not None]
    return round(mean(values), 3) if values else None


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, float):
        return round(value, 3) if math.isfinite(value) else None
    return value


def extract_fit(raw):
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = [
                n for n in archive.namelist()
                if n.lower().endswith(".fit")
            ]
            if not names:
                raise ValueError("No FIT file found")
            return archive.read(names[0])
    return raw


def parse_fit(raw):

    fit = FitFile(io.BytesIO(extract_fit(raw)))

    records = []
    laps = []
    events = []
    summary = {}
    origin = None

    for message in fit.get_messages("record"):
        d = message.get_values()
        timestamp = d.get("timestamp")

        if timestamp is None:
            continue

        if origin is None:
            origin = timestamp

        cadence = number(d.get("cadence"))
        fractional = number(d.get("fractional_cadence")) or 0

        speed = number(d.get("enhanced_speed"))
        if speed is None:
            speed = number(d.get("speed"))

        altitude = number(d.get("enhanced_altitude"))
        if altitude is None:
            altitude = number(d.get("altitude"))

        records.append({
            "seconds": (timestamp - origin).total_seconds(),
            "distance_m": number(d.get("distance")),
            "speed_mps": speed,
            "hr": number(d.get("heart_rate")),
            "cadence_spm": (
                2 * (cadence + fractional)
                if cadence is not None else None
            ),
            "power_w": number(d.get("power")),
            "gct_ms": number(d.get("stance_time")),
            "step_length_mm": number(d.get("step_length")),
            "vertical_oscillation_mm": number(
                d.get("vertical_oscillation")
            ),
            "vertical_ratio": number(d.get("vertical_ratio")),
            "altitude_m": altitude,
        })

    if not records:
        raise ValueError("No usable FIT records")

    records.sort(key=lambda r: r["seconds"])

    def elapsed(timestamp):
        if timestamp is None:
            return None
        return (timestamp - origin).total_seconds()

    for i, message in enumerate(fit.get_messages("lap"), 1):
        d = message.get_values()

        cadence = number(d.get("avg_running_cadence"))
        fractional = number(d.get("avg_fractional_cadence")) or 0

        laps.append({
            "lap": i,
            "start_seconds": elapsed(d.get("start_time")),
            "end_seconds": elapsed(d.get("timestamp")),
            "distance_m": number(d.get("total_distance")),
            "timer_seconds": number(d.get("total_timer_time")),
            "elapsed_seconds": number(d.get("total_elapsed_time")),
            "avg_hr": number(d.get("avg_heart_rate")),
            "max_hr": number(d.get("max_heart_rate")),
            "avg_power": number(d.get("avg_power")),
            "normalized_power": number(d.get("normalized_power")),
            "cadence_spm": (
                2 * (cadence + fractional)
                if cadence is not None else None
            ),
            "gct_ms": number(d.get("avg_stance_time")),
            "step_length_mm": number(d.get("avg_step_length")),
            "vertical_oscillation_mm": number(
                d.get("avg_vertical_oscillation")
            ),
            "vertical_ratio": number(d.get("avg_vertical_ratio")),
            "ascent_m": number(d.get("total_ascent")),
            "descent_m": number(d.get("total_descent")),
            "intensity": str(d.get("intensity") or "unknown"),
            "lap_trigger": str(d.get("lap_trigger") or "unknown"),
        })

    for message in fit.get_messages("session"):
        d = message.get_values()

        fields = [
            "total_distance",
            "total_timer_time",
            "total_elapsed_time",
            "avg_heart_rate",
            "max_heart_rate",
            "avg_power",
            "max_power",
            "normalized_power",
            "avg_running_cadence",
            "avg_fractional_cadence",
            "avg_stance_time",
            "avg_step_length",
            "avg_vertical_oscillation",
            "avg_vertical_ratio",
            "total_ascent",
            "total_descent",
            "total_training_effect",
            "total_anaerobic_training_effect",
        ]

        summary = {k: number(d.get(k)) for k in fields}
        break

    for message in fit.get_messages("event"):
        d = message.get_values()

        if str(d.get("event")) != "timer":
            continue

        events.append({
            "seconds": elapsed(d.get("timestamp")),
            "event": str(d.get("event")),
            "event_type": str(d.get("event_type")),
        })

    intervals = [
        b["seconds"] - a["seconds"]
        for a, b in zip(records[:-1], records[1:])
        if b["seconds"] > a["seconds"]
    ]

    recording_interval = median(intervals) if intervals else None

    return records, laps, summary, events, recording_interval


def downsample(records):

    groups = defaultdict(list)

    for r in records:
        bucket = int(r["seconds"] // SAMPLE_SECONDS)
        groups[bucket].append(r)

    fields = [
        "speed_mps",
        "hr",
        "cadence_spm",
        "power_w",
        "gct_ms",
        "step_length_mm",
        "vertical_oscillation_mm",
        "vertical_ratio",
        "altitude_m",
    ]

    output = []

    for bucket, group in sorted(groups.items()):

        row = {
            "seconds": group[-1]["seconds"],
            "distance_m": group[-1]["distance_m"],
        }

        for field in fields:
            row[field] = average([r[field] for r in group])

        output.append(row)

    return output


def kilometre_splits(records):

    valid = [
        r for r in records
        if r["distance_m"] is not None
    ]

    if len(valid) < 2:
        return []

    if any(
        b["distance_m"] < a["distance_m"]
        for a, b in zip(valid[:-1], valid[1:])
    ):
        return []

    splits = []
    start_time = valid[0]["seconds"]
    start_distance = valid[0]["distance_m"]
    next_distance = start_distance + 1000
    segment = []

    for a, b in zip(valid[:-1], valid[1:]):

        segment.append(a)

        while (
            b["distance_m"] >= next_distance
            and b["distance_m"] > a["distance_m"]
        ):
            fraction = (
                (next_distance - a["distance_m"])
                / (b["distance_m"] - a["distance_m"])
            )

            end_time = (
                a["seconds"]
                + fraction * (b["seconds"] - a["seconds"])
            )

            duration = end_time - start_time

            splits.append({
                "split": len(splits) + 1,
                "distance_m": 1000,
                "elapsed_seconds": duration,
                "pace_seconds_per_km": duration,
                "avg_hr": average([r["hr"] for r in segment]),
                "avg_power": average([
                    r["power_w"] for r in segment
                ]),
                "cadence_spm": average([
                    r["cadence_spm"] for r in segment
                ]),
            })

            start_time = end_time
            start_distance = next_distance
            next_distance += 1000
            segment = []

    last = valid[-1]
    remaining = last["distance_m"] - start_distance
    duration = last["seconds"] - start_time

    if remaining >= 1 and duration > 0:
        segment.append(last)

        splits.append({
            "split": len(splits) + 1,
            "distance_m": remaining,
            "elapsed_seconds": duration,
            "pace_seconds_per_km": duration * 1000 / remaining,
            "avg_hr": average([r["hr"] for r in segment]),
            "avg_power": average([r["power_w"] for r in segment]),
            "cadence_spm": average([
                r["cadence_spm"] for r in segment
            ]),
        })

    return splits


def derived_metrics(records):

    fields = [
        "hr",
        "speed_mps",
        "cadence_spm",
        "power_w",
        "gct_ms",
        "step_length_mm",
        "vertical_oscillation_mm",
        "vertical_ratio",
    ]

    coverage = {
        field: 100 * sum(
            r[field] is not None for r in records
        ) / len(records)
        for field in fields
    }

    return {
        "data_coverage_percent": coverage,
        "recorded_duration_seconds": (
            records[-1]["seconds"] - records[0]["seconds"]
        ),
    }


def sync_details():

    print("Starting detailed Garmin synchronisation.")

    db = create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"],
    )

    activities = (
        db.table("garmin_activities")
        .select("activity_id,activity_date,activity_type")
        .gte("activity_date", SEASON_START.isoformat())
        .order("activity_id", desc=True)
        .limit(1000)
        .execute()
        .data or []
    )

    existing = (
        db.table("garmin_activity_details")
        .select("activity_id,parser_version")
        .limit(1000)
        .execute()
        .data or []
    )

    imported = {
        r["activity_id"]
        for r in existing
        if r["parser_version"] == PARSER_VERSION
    }

    pending = [
        r for r in activities
        if r["activity_type"] in RUN_TYPES
        and r["activity_id"] not in imported
    ]

    print("Activities awaiting import:", len(pending))

    if not pending:
        print("All activities are up to date.")
        return

    successful = 0
    failures = 0

    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(
            os.environ["GARMIN_API_KEY"]
        )

    with GarminPersonalApiClient(token.access_token) as client:

        for activity in pending[:MAX_IMPORTS]:

            try:
                raw = client.download_activity(
                    activity["activity_id"]
                )

                records, laps, summary, events, interval = (
                    parse_fit(raw)
                )

                row = {
                    "activity_id": activity["activity_id"],
                    "activity_date": activity["activity_date"],
                    "activity_type": activity["activity_type"],
                    "recording_count": len(records),
                    "recording_interval_seconds": interval,
                    "lap_count": len(laps),
                    "session_summary": summary,
                    "laps": laps,
                    "kilometre_splits": kilometre_splits(records),
                    "time_series": downsample(records),
                    "timer_events": events,
                    "derived_metrics": derived_metrics(records),
                    "parser_version": PARSER_VERSION,
                    "imported_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                }

                db.table("garmin_activity_details").upsert(
                    clean(row),
                    on_conflict="activity_id",
                ).execute()

                successful += 1

                print(
                    f"Imported activity {successful}: "
                    f"{len(records)} records, "
                    f"{len(laps)} laps."
                )

            except Exception as error:
                failures += 1
                print("Import failed:", type(error).__name__)

    print("Successfully imported:", successful)
    print("Failed imports:", failures)

    if failures:
        raise RuntimeError("Some detailed imports failed")


if __name__ == "__main__":
    sync_details()
