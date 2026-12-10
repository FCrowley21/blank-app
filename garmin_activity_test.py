import os
import io
import zipfile

from collections import Counter, defaultdict
from fitparse import FitFile
from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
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
        limit=20
    )

    running_types = {
        "running",
        "treadmill_running",
        "trail_running",
        "track_running",
        "indoor_running",
        "virtual_running",
    }

    runs = [
        activity for activity in activities
        if activity.get("activityType", {}).get("typeKey")
        in running_types
    ]

    if not runs:
        raise RuntimeError("No running activities found.")

    selected = {}

    for activity in runs:
        activity_type = activity["activityType"]["typeKey"]

        if activity_type not in selected:
            selected[activity_type] = activity

    for activity_type, activity in selected.items():

        print("\n" + "=" * 60)
        print("ACTIVITY TYPE:", activity_type)
        print("=" * 60)

        raw = client.download_activity(
            activity["activityId"]
        )

        if zipfile.is_zipfile(io.BytesIO(raw)):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                fit_names = [
                    name for name in archive.namelist()
                    if name.lower().endswith(".fit")
                ]

                if not fit_names:
                    print("No FIT file found.")
                    continue

                fit_data = archive.read(fit_names[0])
        else:
            fit_data = raw

        fit = FitFile(io.BytesIO(fit_data))

        message_counts = Counter()
        field_counts = defaultdict(Counter)
        field_units = defaultdict(dict)
        timestamps = []

        for message in fit.get_messages():

            name = message.name
            message_counts[name] += 1

            for field in message:

                if field.value is None:
                    continue

                field_counts[name][field.name] += 1
                field_units[name][field.name] = field.units

                if name == "record" and field.name == "timestamp":
                    timestamps.append(field.value)

        print("\nMESSAGE COUNTS")

        for name, count in sorted(message_counts.items()):
            print(f"{name}: {count}")

        important_messages = [
            "record",
            "lap",
            "session",
            "event",
            "workout_step",
        ]

        for name in important_messages:

            print(f"\n=== {name.upper()} FIELDS ===")

            total = message_counts[name]

            if not total:
                print("No messages found.")
                continue

            for field, count in sorted(
                field_counts[name].items()
            ):
                units = field_units[name].get(field) or "-"
                coverage = 100 * count / total

                print(
                    f"{field} | "
                    f"Units: {units} | "
                    f"Coverage: {coverage:.1f}%"
                )

        print("\n=== RECORDING FREQUENCY ===")

        if len(timestamps) > 1:

            intervals = [
                (b - a).total_seconds()
                for a, b in zip(
                    timestamps[:-1],
                    timestamps[1:]
                )
                if b > a
            ]

            if intervals:
                print(
                    "Average recording interval:",
                    round(sum(intervals) / len(intervals), 2),
                    "seconds"
                )

                print(
                    "Most common recording intervals:",
                    Counter(intervals).most_common(5)
                )

        print("FIT inspection complete.")

print("\nAll diagnostics complete.")

