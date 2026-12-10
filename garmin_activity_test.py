
import os
import io
import json
import zipfile

from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)


def describe(data):
    if isinstance(data, dict):
        return {
            key: describe(value)
            for key, value in data.items()
        }

    if isinstance(data, list):
        return {
            "count": len(data),
            "example_structure": (
                describe(data[0]) if data else None
            ),
        }

    return type(data).__name__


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
        raise RuntimeError("No recent running activities found.")

    activity_id = runs[0]["activityId"]

    print("Recent running activity found.")

    print("\n=== ACTIVITY DETAILS ===")

    try:
        details = client.get_activity(activity_id)
        print(json.dumps(describe(details), indent=2))
    except Exception as error:
        print("FAILED:", type(error).__name__)

    print("\n=== WORKOUT DETAILS ===")

    try:
        workout = client.get_activity_workouts(activity_id)
        print(json.dumps(describe(workout), indent=2))
    except Exception as error:
        print("FAILED:", type(error).__name__)

    print("\n=== ORIGINAL ACTIVITY FILE ===")

    try:
        raw = client.download_activity(activity_id)

        print("Download successful.")
        print("Response type:", type(raw).__name__)

        if isinstance(raw, bytes):
            print("File size:", len(raw), "bytes")

            if zipfile.is_zipfile(io.BytesIO(raw)):
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    files = archive.infolist()

                    print("ZIP archive confirmed.")
                    print("Number of files:", len(files))

                    for file in files:
                        extension = os.path.splitext(
                            file.filename
                        )[1]

                        print(
                            "File type:", extension,
                            "| Size:", file.file_size,
                            "bytes"
                        )

            elif len(raw) >= 12 and raw[8:12] == b".FIT":
                print("Direct FIT file confirmed.")

            else:
                print("Unrecognised file format.")

    except Exception as error:
        print("FAILED:", type(error).__name__)

print("\nActivity diagnostic complete.")
