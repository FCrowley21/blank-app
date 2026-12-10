
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)

today = datetime.now(ZoneInfo("Europe/Dublin")).date()
start = today - timedelta(days=28)


def describe(data):
    if isinstance(data, dict):
        return {k: describe(v) for k, v in data.items()}
    if isinstance(data, list):
        return {
            "count": len(data),
            "example": describe(data[0]) if data else None,
        }
    return type(data).__name__


with PersonalApiAuthenticator() as auth:
    token = auth.obtain_token(os.environ["GARMIN_API_KEY"])

with GarminPersonalApiClient(token.access_token) as client:

    print("=== RACE PREDICTION METHODS ===")

    methods = [
        name for name in dir(client)
        if "predict" in name.lower()
        or "race" in name.lower()
    ]

    print(methods or "No dedicated methods found")

    endpoints = [
        (
            "Latest race predictions",
            "/metrics-service/metrics/racepredictions/latest",
            {},
        ),
        (
            "Historical race predictions",
            "/metrics-service/metrics/racepredictions",
            {
                "startDate": start.isoformat(),
                "endDate": today.isoformat(),
            },
        ),
    ]

    for name, path, params in endpoints:

        print("\n" + "=" * 50)
        print(name)
        print("=" * 50)

        try:
            result = client.get(path, params=params)

            print("SUCCESS")
            print(describe(result))

        except Exception as error:
            print("FAILED")
            print("Error type:", type(error).__name__)
            print("HTTP status:", getattr(
                error, "status_code", "Unavailable"
            ))

print("\nDiagnostic complete.")
