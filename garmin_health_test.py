import os
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from garmin_personal_api import (
    GarminPersonalApiClient,
    PersonalApiAuthenticator,
)

day = (
    datetime.now(ZoneInfo("Europe/Dublin")).date()
    - timedelta(days=1)
).isoformat()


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

    tests = {
        "Daily summary":
            lambda: client.get_daily_summaries(day, day),

        "Heart rate":
            lambda: client.get_daily_heart_rate(day),

        "HRV":
            lambda: client.get_daily_hrv_summaries(day, day),

        "Sleep":
            lambda: client.get_daily_sleep_summaries(day, day),

        "Body Battery":
            lambda: client.get_daily_body_battery(day, day),

        "Stress":
            lambda: client.get_daily_stress(day, day),

        "VO2 Max":
            lambda: client.get_daily_vo2_max(day, day),

        "Weight":
            lambda: client.get_weight_measurements(day, day),

        "Fitness age":
            lambda: client.get_fitness_age(day),

        "Heart rate zones":
            lambda: client.get_heart_rate_zones(),

        "Steps":
            lambda: client.get_daily_steps(day, day),

        "SpO2":
            lambda: client.get_daily_spo2(day),
    }

    for name, request in tests.items():
        print("\n" + "=" * 60)
        print(name)
        print("=" * 60)

        try:
            data = request()

            print("SUCCESS")
            print(json.dumps(describe(data), indent=2))

        except Exception as error:
            print("FAILED:", type(error).__name__)

print("\nDiagnostic complete.")

