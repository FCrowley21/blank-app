import os
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo

from supabase import create_client
from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)

SEASON_START = date(2026, 11, 23)
SYNC_WINDOW = 7


def records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        return data.get("data") or []

    return []


def assign(row, field, value):
    if value is not None:
        row[field] = value


def sync_health():
    print("Starting Garmin health synchronisation.")

    db = create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"],
    )

    end = (
        datetime.now(ZoneInfo("Europe/Dublin")).date()
        - timedelta(days=1)
    )

    existing = (
        db.table("garmin_health_daily")
        .select("calendar_date")
        .limit(1)
        .execute()
    )

    start = (
        max(SEASON_START, end - timedelta(days=6))
        if existing.data
        else SEASON_START
    )

    if start > end:
        print("No completed days to import.")
        return

    print(f"Import window: {start} to {end}")

    rows = {}
    failures = []

    def get_row(day):
        if not day:
            return None

        day = date.fromisoformat(str(day)[:10])

        if not start <= day <= end:
            return None

        key = day.isoformat()

        if key not in rows:
            rows[key] = {"calendar_date": key}

        return rows[key]

    def fetch(name, request):
        try:
            result = request()
            print(f"{name}: retrieved")
            return result
        except Exception as error:
            print(f"{name}: failed ({type(error).__name__})")
            failures.append(name)
            return None

    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(
            os.environ["GARMIN_API_KEY"]
        )

    with GarminPersonalApiClient(
        token.access_token
    ) as client:

        summaries = fetch(
            "Daily summaries",
            lambda: client.get_daily_summaries(start, end)
        )

        for item in records(summaries):
            row = get_row(item.get("calendarDate"))

            if row is None:
                continue

            hr = item.get("heartRate") or {}
            battery = item.get("bodyBattery") or {}
            stress = item.get("stress") or {}
            calories = item.get("calories") or {}
            respiration = item.get("respiration") or {}

            mapping = {
                "resting_hr": hr.get("restingValue"),
                "min_hr": hr.get("minValue"),
                "max_hr": hr.get("maxValue"),
                "body_battery_min": battery.get("minValue"),
                "body_battery_max": battery.get("maxValue"),
                "body_battery_latest": battery.get("latestValue"),
                "body_battery_charged": battery.get("chargedValue"),
                "body_battery_drained": battery.get("drainedValue"),
                "average_stress": stress.get("avgLevel"),
                "max_stress": stress.get("maxLevel"),
                "calories_total": calories.get("burnedTotal"),
                "calories_active": calories.get("burnedActive"),
                "respiration_rate": respiration.get("avgValue"),
            }

            for field, value in mapping.items():
                assign(row, field, value)

        sleep = fetch(
            "Sleep summaries",
            lambda: client.get_daily_sleep_summaries(start, end)
        )

        for item in records(sleep):
            need = item.get("sleepNeed") or {}

            row = get_row(
                item.get("calendarDate")
                or need.get("calendarDate")
            )

            if row is None:
                continue

            mapping = {
                "sleep_seconds": item.get("sleepTimeSeconds"),
                "deep_sleep_seconds": item.get("deepSleepSeconds"),
                "light_sleep_seconds": item.get("lightSleepSeconds"),
                "rem_sleep_seconds": item.get("remSleepSeconds"),
                "awake_seconds": item.get("awakeSleepSeconds"),
                "sleep_need_minutes": need.get("actual"),
            }

            for field, value in mapping.items():
                assign(row, field, value)

        steps = fetch(
            "Daily steps",
            lambda: client.get_daily_steps(start, end)
        )

        for item in records(steps):
            row = get_row(item.get("calendarDate"))

            if row is not None:
                assign(row, "steps", item.get("totalSteps"))

        hrv = fetch(
            "HRV summaries",
            lambda: client.get_daily_hrv_summaries(start, end)
        )

        hrv_items = (
            hrv.get("hrvSummaries") or records(hrv)
            if isinstance(hrv, dict)
            else records(hrv)
        )

        for item in hrv_items:
            row = get_row(item.get("calendarDate"))

            if row is not None:
                assign(row, "hrv_ms", item.get("lastNightAvg"))

        fitness = fetch(
            "Fitness age",
            lambda: client.get_fitness_age(end)
        )

        if isinstance(fitness, dict):
            row = get_row(end.isoformat())

            if row is not None:
                assign(row, "fitness_age", fitness.get("fitnessAge"))

    count = 0

    for row in rows.values():
        if len(row) <= 1:
            continue

        row["imported_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        db.table("garmin_health_daily").upsert(
            row,
            on_conflict="calendar_date",
            default_to_null=False,
        ).execute()

        count += 1

    print(
        f"Health synchronisation complete. "
        f"{count} daily records processed."
    )

    if failures:
        raise RuntimeError(
            "Some endpoints failed: " + ", ".join(failures)
        )


if __name__ == "__main__":
    sync_health()
