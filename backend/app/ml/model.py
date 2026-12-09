"""Temporal mastitis model and the legacy single-row API adapter.

The temporal model uses the previous 24 hours compared with that cow's prior
six-day baseline to estimate mastitis in the next 24 hours. It needs timestamped
IN_ALLEYS, REST, EAT and ACTIVITY_LEVEL readings; a single CowData row does not
contain enough information to calculate those features.
"""

from __future__ import annotations

import csv
import logging
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path

from app.schemas import CowData, Prediction

logger = logging.getLogger(__name__)

DATASET_PATH = Path(__file__).with_name("dataset.csv")
SENSOR_COLUMNS = ("IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL")
REQUIRED_COLUMNS = {"cow", "date", "hour", *SENSOR_COLUMNS, "mastitis"}
HISTORY_HOURS = 24
BASELINE_HOURS = 7 * 24
FORECAST_HOURS = 24
TRAIN_SAMPLE_EVERY_HOURS = 6

_temporal_model = None


def risk_level(p: float) -> str:
    if p >= 0.7:
        return "high"
    if p >= 0.4:
        return "medium"
    return "low"


def _features_at(
    records: list[tuple[datetime, list[float], int]],
    timestamps: list[datetime],
    anchor: datetime,
) -> list[float] | None:
    """Build the same past-only features as run_dataset.py for one timestamp."""
    baseline_start = anchor - timedelta(hours=BASELINE_HOURS)
    recent_start = anchor - timedelta(hours=HISTORY_HOURS)
    baseline_start_idx = bisect_left(timestamps, baseline_start)
    recent_start_idx = bisect_left(timestamps, recent_start)
    baseline = records[baseline_start_idx:recent_start_idx]
    recent = records[recent_start_idx:bisect_left(timestamps, anchor)]

    if len(baseline) < 108 or len(recent) < 18:
        return None
    if baseline[0][0] > baseline_start + timedelta(hours=12):
        return None
    if recent[0][0] > recent_start + timedelta(hours=3):
        return None

    recent_means = [
        sum(sample[1][column] for sample in recent) / len(recent)
        for column in range(len(SENSOR_COLUMNS))
    ]
    baseline_means = [
        sum(sample[1][column] for sample in baseline) / len(baseline)
        for column in range(len(SENSOR_COLUMNS))
    ]
    changes = [recent_means[i] - baseline_means[i] for i in range(len(SENSOR_COLUMNS))]
    activity_change = recent[-1][1][3] - recent[0][1][3]
    return recent_means + baseline_means + changes + [activity_change]


def _load_training_samples() -> tuple[list[list[float]], list[int]]:
    """Read the local dataset and build timestamp-aware 24h forecast rows."""
    if not DATASET_PATH.is_file():
        raise FileNotFoundError(
            f"Training dataset not found: {DATASET_PATH}. "
            "Place dataset.csv next to model.py."
        )

    timelines: dict[str, list[tuple[datetime, list[float], int]]] = {}
    with DATASET_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Dataset is missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            timestamp = datetime.strptime(
                f"{row['date']} {int(row['hour']):02d}", "%Y-%m-%d %H"
            )
            values = [float(row[name]) for name in SENSOR_COLUMNS]
            label = int(row["mastitis"])
            if label not in (0, 1):
                raise ValueError("mastitis labels must be 0 or 1")
            timelines.setdefault(row["cow"], []).append((timestamp, values, label))

    X: list[list[float]] = []
    y: list[int] = []
    for records in timelines.values():
        records.sort(key=lambda item: item[0])
        timestamps = [record[0] for record in records]
        if len(records) <= BASELINE_HOURS + FORECAST_HOURS:
            continue

        first_time, last_time = timestamps[0], timestamps[-1]
        split_at = first_time + (last_time - first_time) * 0.70
        for index, anchor in enumerate(timestamps):
            if anchor.hour % TRAIN_SAMPLE_EVERY_HOURS != 0:
                continue
            forecast_end = anchor + timedelta(hours=FORECAST_HOURS)
            if forecast_end > split_at:
                continue
            features = _features_at(records, timestamps, anchor)
            if features is None:
                continue
            future_end_idx = bisect_left(timestamps, forecast_end)
            future = records[index:future_end_idx]
            if len(future) < 18 or future[-1][0] < forecast_end - timedelta(hours=3):
                continue
            X.append(features)
            y.append(int(any(sample[2] == 1 for sample in future)))

    if not X or set(y) != {0, 1}:
        raise ValueError("Training data must produce temporal examples for both mastitis classes")
    return X, y


def _get_temporal_model():
    global _temporal_model
    if _temporal_model is None:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        X, y = _load_training_samples()
        model = make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2_000)
        )
        model.fit(X, y)
        _temporal_model = model
        logger.info(
            "Temporal mastitis model trained on %s windows (%s positive)", len(y), sum(y)
        )
    return _temporal_model


def predict_from_history(
    histories: dict[str, list[tuple[datetime, dict[str, float]]]],
) -> list[Prediction]:
    """Predict using recent hourly data keyed by cow ID.

    Each reading must contain IN_ALLEYS, REST, EAT and ACTIVITY_LEVEL. At least
    seven days of hourly data are needed; the latest reading predicts the next
    24 hours. Probabilities are model scores, not calibrated veterinary risks.
    """
    if not histories:
        return []

    model = _get_temporal_model()
    predictions: list[Prediction] = []
    for cow_id, readings in histories.items():
        records = []
        for timestamp, values in readings:
            missing = set(SENSOR_COLUMNS) - set(values)
            if missing:
                raise ValueError(
                    f"Cow {cow_id}: missing temporal features {', '.join(sorted(missing))}"
                )
            records.append((timestamp, [float(values[name]) for name in SENSOR_COLUMNS], 0))
        records.sort(key=lambda item: item[0])
        if not records:
            continue
        timestamps = [record[0] for record in records]
        anchor = timestamps[-1] + timedelta(hours=1)
        features = _features_at(records, timestamps, anchor)
        if features is None:
            logger.warning("Cow %s has insufficient history; temporal prediction skipped", cow_id)
            continue

        probability = float(model.predict_proba([features])[0][1])
        result = Prediction(
            cow_id=cow_id,
            probability=round(probability, 3),
            risk_level=risk_level(probability),
        )
        predictions.append(result)
        logger.info(
            "Temporal prediction cow=%s score=%.3f risk=%s",
            cow_id,
            result.probability,
            result.risk_level,
        )
    return predictions


def predict(cows: list[CowData]) -> list[Prediction]:
    """Legacy single-row endpoint adapter; it cannot use temporal features."""
    results = []
    for cow in cows:
        # Keep the existing API working until its caller supplies hourly history.
        # These values are a demo heuristic and are not the temporal ML model.
        p = 0.05
        if cow.temperature > 39.5:
            p += 0.5
        if cow.rumination < 400:
            p += 0.3
        if cow.activity < 50:
            p += 0.1
        p = round(min(p, 1.0), 3)
        results.append(Prediction(cow_id=cow.cow_id, probability=p, risk_level=risk_level(p)))
    return results
