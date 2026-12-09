"""Time-aware experiment: predict mastitis during the next 24 hours.

Run from the backend directory:
    python -m app.ml.run_dataset

For every cow, records are sorted by date/hour. Features use only the previous
24 hours; the target is mastitis in the following 24 hours. The last 30% of
each cow's timeline is held out, with a 24-hour gap between train and test.
"""

from __future__ import annotations

import csv
import time
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path


DATASET_PATH = Path(__file__).with_name("dataset.csv")
SENSOR_COLUMNS = ("IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL")
REQUIRED_COLUMNS = {"cow", "date", "hour", *SENSOR_COLUMNS, "mastitis"}
PROGRESS_EVERY_ROWS = 10_000
HISTORY_HOURS = 24
BASELINE_HOURS = 7 * 24
FORECAST_HOURS = 24
SAMPLE_EVERY_HOURS = 6

FEATURE_NAMES = (
    *(f"recent24h_mean_{name}" for name in SENSOR_COLUMNS),
    *(f"previous6d_mean_{name}" for name in SENSOR_COLUMNS),
    *(f"recent_minus_baseline_{name}" for name in SENSOR_COLUMNS),
    "activity_level_change_24h",
)


def load_timelines() -> dict[str, list[tuple[datetime, list[float], int]]]:
    """Stream needed CSV columns into chronologically ordered cow timelines."""
    print(f"[1/5] Читаю датасет: {DATASET_PATH}", flush=True)
    print(f"      Размер файла: {DATASET_PATH.stat().st_size / (1024 * 1024):.1f} МБ", flush=True)
    timelines: dict[str, list[tuple[datetime, list[float], int]]] = {}

    with DATASET_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"В датасете нет колонок: {', '.join(sorted(missing))}")
        print("      Заголовки проверены, читаю строки...", flush=True)

        for line_number, row in enumerate(reader, start=2):
            try:
                timestamp = datetime.strptime(
                    f"{row['date']} {int(row['hour']):02d}", "%Y-%m-%d %H"
                )
                values = [float(row[name]) for name in SENSOR_COLUMNS]
                label = int(row["mastitis"])
                if label not in (0, 1):
                    raise ValueError("mastitis должен быть 0 или 1")
                timelines.setdefault(row["cow"], []).append((timestamp, values, label))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Некорректные данные в строке {line_number}: {exc}") from exc

            if (line_number - 1) % PROGRESS_EVERY_ROWS == 0:
                print(f"      Прочитано строк: {line_number - 1:,}", flush=True)

    for records in timelines.values():
        records.sort(key=lambda item: item[0])
    print(
        f"[2/5] Прочитано {sum(map(len, timelines.values())):,} часов "
        f"для {len(timelines)} коров.",
        flush=True,
    )
    return timelines


def make_temporal_samples(
    timelines: dict[str, list[tuple[datetime, list[float], int]]],
) -> tuple[list[list[float]], list[int], list[list[float]], list[int], list[str]]:
    """Compare the last day with the cow's preceding six-day baseline."""
    X_train: list[list[float]] = []
    y_train: list[int] = []
    X_test: list[list[float]] = []
    y_test: list[int] = []
    test_cows: list[str] = []
    skipped_short = 0

    for cow, records in timelines.items():
        if len(records) <= BASELINE_HOURS + FORECAST_HOURS:
            skipped_short += 1
            continue

        timestamps = [record[0] for record in records]
        first_time, last_time = timestamps[0], timestamps[-1]
        split_at = first_time + (last_time - first_time) * 0.70

        # Anchor predictions to 6-hour boundaries. Use timestamps rather than
        # row counts because some cows have missing hourly sensor records.
        for t, timestamp in enumerate(timestamps):
            if timestamp.hour % SAMPLE_EVERY_HOURS != 0:
                continue
            baseline_start = timestamp - timedelta(hours=BASELINE_HOURS)
            recent_start = timestamp - timedelta(hours=HISTORY_HOURS)
            forecast_end = timestamp + timedelta(hours=FORECAST_HOURS)
            baseline_start_idx = bisect_left(timestamps, baseline_start)
            recent_start_idx = bisect_left(timestamps, recent_start)
            forecast_end_idx = bisect_left(timestamps, forecast_end)
            baseline = records[baseline_start_idx:recent_start_idx]
            recent = records[recent_start_idx:t]
            future = records[t:forecast_end_idx]
            # Accommodate a few sensor gaps while requiring usable time windows.
            if len(baseline) < 108 or len(recent) < 18 or len(future) < 18:
                continue
            if baseline[0][0] > baseline_start + timedelta(hours=12):
                continue
            if recent[0][0] > recent_start + timedelta(hours=3):
                continue
            if future[-1][0] < forecast_end - timedelta(hours=3):
                continue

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
            features = recent_means + baseline_means + changes + [activity_change]
            label = int(any(sample[2] == 1 for sample in future))

            # The gap ensures no training target extends into the held-out period.
            if forecast_end <= split_at:
                X_train.append(features)
                y_train.append(label)
            elif timestamp >= split_at:
                X_test.append(features)
                y_test.append(label)
                test_cows.append(cow)

    print(
        f"      В выборку не вошло коротких временных рядов: {skipped_short}.", flush=True
    )
    if not X_train or not X_test:
        raise ValueError("Недостаточно данных после временного разбиения")
    if set(y_train) != {0, 1}:
        raise ValueError("В обучающей части по времени должны быть оба класса")
    if set(y_test) != {0, 1}:
        raise ValueError(
            "В последних 30% временных рядов нет обоих классов для проверки. "
            "Нужна другая дата разбиения или больше эпизодов мастита."
        )

    print(
        f"[3/5] Временное разбиение: train={len(X_train):,} "
        f"(мастит={sum(y_train):,}), test={len(X_test):,} "
        f"(мастит={sum(y_test):,}); проверка охватывает {len(set(test_cows))} коров.",
        flush=True,
    )
    return X_train, y_train, X_test, y_test, test_cows


def main() -> None:
    started_at = time.perf_counter()
    print("Запуск временного эксперимента ML: прогноз мастита на следующие 24 часа.", flush=True)

    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import (
            average_precision_score,
            classification_report,
            confusion_matrix,
            roc_auc_score,
        )
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError as exc:
        raise SystemExit("Установи зависимости: pip install -r requirements.txt") from exc

    if not DATASET_PATH.is_file():
        raise SystemExit(f"Не найден файл датасета: {DATASET_PATH}")

    timelines = load_timelines()
    X_train, y_train, X_test, y_test, test_cows = make_temporal_samples(timelines)

    positive_count = sum(y_train)
    negative_count = len(y_train) - positive_count
    print(
        f"      Использую все {len(X_train):,} обучающих примеров "
        f"(мастит={positive_count}, без мастита={negative_count}); "
        "дисбаланс классов учитывается параметром class_weight='balanced'.",
        flush=True,
    )

    model = make_pipeline(
        StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2_000)
    )
    print("[4/5] Обучаю логистическую регрессию...", flush=True)
    train_started_at = time.perf_counter()
    model.fit(X_train, y_train)
    print(f"      Обучение завершено за {time.perf_counter() - train_started_at:.1f} сек.", flush=True)

    print("[5/5] Предсказываю на отложенном будущем...", flush=True)
    probabilities: list[float] = []
    for start in range(0, len(X_test), 50_000):
        stop = min(start + 50_000, len(X_test))
        probabilities.extend(model.predict_proba(X_test[start:stop])[:, 1].tolist())
        print(f"      Предсказано: {stop:,}/{len(X_test):,}", flush=True)

    print("\n=== Будущие 30% временного ряда каждой коровы ===")
    print(f"История признаков: предыдущие {HISTORY_HOURS} часов")
    print(f"Личный фон коровы: предыдущие {BASELINE_HOURS - HISTORY_HOURS} часов до этой истории")
    print(f"Цель: мастит в следующие {FORECAST_HOURS} часов")
    print(f"Шаг между прогнозами: {SAMPLE_EVERY_HOURS} часов")
    predictions = [int(probability >= 0.5) for probability in probabilities]
    print("\n--- Логистическая регрессия ---")
    print(f"ROC-AUC: {roc_auc_score(y_test, probabilities):.3f}")
    print(f"Average precision: {average_precision_score(y_test, probabilities):.4f}")
    print("Матрица ошибок [ [TN, FP], [FN, TP] ] при пороге 0.5:")
    print(confusion_matrix(y_test, predictions, labels=[0, 1]))
    print("Отчёт по классам:")
    print(classification_report(y_test, predictions, labels=[0, 1], zero_division=0))

    print("Вероятности для всех положительных тестовых окон:")
    for i, probability in enumerate(probabilities):
        if y_test[i] == 1:
            print(f"  cow={test_cows[i]}, probability={probability:.3f}")

    print("Порог | найдено положительных | ложные тревоги")
    for threshold in (0.1, 0.2, 0.3, 0.5):
        threshold_predictions = [int(probability >= threshold) for probability in probabilities]
        matrix = confusion_matrix(y_test, threshold_predictions, labels=[0, 1])
        print(f"{threshold:.1f}   | {matrix[1, 1]:>3}/{matrix[1, 1] + matrix[1, 0]}                 | {matrix[0, 1]}")

    ranked_indices = sorted(range(len(probabilities)), key=probabilities.__getitem__, reverse=True)
    print("Если осматривать только коров из верхней части рейтинга:")
    for fraction in (0.01, 0.05, 0.10):
        limit = max(1, int(len(ranked_indices) * fraction))
        found = sum(y_test[i] for i in ranked_indices[:limit])
        precision = found / limit
        recall = found / sum(y_test)
        print(
            f"  верхние {fraction:.0%} ({limit} окон): найдено {found}/{sum(y_test)}, "
            f"precision={precision:.3f}, recall={recall:.3f}"
        )
    print(f"Готово за {time.perf_counter() - started_at:.1f} сек.", flush=True)


if __name__ == "__main__":
    main()
