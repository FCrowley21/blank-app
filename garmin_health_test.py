
import inspect
from importlib.metadata import version

from garmin_personal_api import GarminPersonalApiClient

print("=" * 60)
print("GARMIN PERSONAL API - HEALTH DATA DIAGNOSTIC")
print("=" * 60)

print(
    "Package version:",
    version("garmin-connect-personal-api-python")
)

print("\nAvailable API methods:\n")

for name, method in inspect.getmembers(
    GarminPersonalApiClient,
    predicate=callable
):
    if name.startswith("_"):
        continue

    try:
        signature = inspect.signature(method)
    except (ValueError, TypeError):
        signature = "(signature unavailable)"

    print(f"{name}{signature}")

    documentation = inspect.getdoc(method)

    if documentation:
        print(documentation[:1000])

    print("-" * 60)

print("\nDiagnostic complete.")
