
import os
from datetime import datetime, date, timezone

from supabase import create_client
from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)

SEASON_START = date(2026, 11, 23)
IMPORT_LIMIT = 50

MAPPING = {
    "distance_km": "distance",
    "duration_seconds": "duration",
    "average_hr": "averageHR",
    "max_hr": "maxHR",
    "average_cadence": "averageRunningCadenceInStepsPerMinute",
    "elevation_gain": "elevationGain",
    "calories": "calories",
    "vo2_max": "vO2MaxValue",
    "aerobic_effect": "aerobicTrainingEffect",
    "anaerobic_effect": "anaerobicTrainingEffect",
    "training_load": "activityTrainingLoad",
    "average_power": "avgPower",
}

EXTRAS = [
    "movingDuration",
    "elapsedDuration",
    "averageSpeed",
    "maxSpeed",
    "avgGradeAdjustedSpeed",
    "normPower",
    "maxPower",
    "avgVerticalOscillation",
    "avgGroundContactTime",
    "avgStrideLength",
    "avgVerticalRatio",
    "differenceBodyBattery",
    "trainingEffectLabel",
] + [
    f"hrTimeInZone_{i}" for i in range(1, 6)
] + [
    f"powerTimeInZone_{i}" for i in range(1, 6)
]


def sync_garmin():
    print("Starting daily Garmin synchronisation.")

    db = create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"],
    )

    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(
            os.environ["GARMIN_API_KEY"]
        )

    with GarminPersonalApiClient(
        token.access_token
    ) as client:
        activities = client.search_activities(
            start=0,
            limit=IMPORT_LIMIT,
        )

    if not isinstance(activities, list):
        raise ValueError("Unexpected Garmin response")

    rows = {}

    for activity in activities:
        activity_date = date.fromisoformat(
            activity["startTimeLocal"][:10]
        )

        if activity_date < SEASON_START:
            continue

        activity_id = int(activity["activityId"])

        row = {
            "activity_id": activity_id,
            "activity_name": activity.get("activityName"),
            "activity_type": activity.get(
                "activityType", {}
            ).get("typeKey"),
            "start_time": datetime.fromisoformat(
                activity["startTimeGMT"]
            ).replace(
                tzinfo=timezone.utc
            ).isoformat(),
            "activity_date": activity_date.isoformat(),
            "metrics": {
                key: activity[key]
                for key in EXTRAS
                if key in activity
            },
        }

        for destination, source in MAPPING.items():
            value = activity.get(source)

            row[destination] = (
                float(value) /
                (1000 if destination == "distance_km" else 1)
                if value is not None
                else None
            )

        rows[activity_id] = row

    if rows:
        db.table("garmin_activities").upsert(
            list(rows.values()),
            on_conflict="activity_id",
        ).execute()

    print(
        f"Synchronisation complete. "
        f"{len(rows)} activities processed."
    )


if __name__ == "__main__":
    sync_garmin()
