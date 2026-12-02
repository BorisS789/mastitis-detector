"""STUB: synthetic history built from the test measurement.
Metrics of sensors whose file was not uploaded are returned as null."""
import random
from datetime import date, timedelta

from app.schemas import CowData, Measurement

BASELINE = {"temperature": 38.5, "rumination": 480.0, "activity": 70.0}
NOISE = {"temperature": 0.1, "rumination": 10, "activity": 3}
SENSOR_OF = {
    "activity": "accelerometer",
    "rumination": "rumination",
    "temperature": "temperature",
}


def make_history(cow: CowData, sources: dict, days: int = 7) -> list[Measurement]:
    rng = random.Random(cow.cow_id)
    today = date.today()
    last_values = {
        "temperature": cow.temperature,
        "rumination": cow.rumination,
        "activity": cow.activity,
    }
    result = []
    for i in range(days):
        k = (i / (days - 1)) ** 2
        is_last = i == days - 1
        point = {}
        for metric, last in last_values.items():
            jitter = 0 if is_last else rng.uniform(-NOISE[metric], NOISE[metric])
            value = BASELINE[metric] + (last - BASELINE[metric]) * k + jitter
            value = round(value, 1 if metric == "temperature" else 0)
            point[metric] = value if sources.get(SENSOR_OF[metric]) else None
        result.append(
            Measurement(
                date=(today - timedelta(days=days - 1 - i)).isoformat(), **point
            )
        )
    return result