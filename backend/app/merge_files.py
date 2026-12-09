import math
from pathlib import Path

import pandas as pd
from fastapi import HTTPException, UploadFile


def read_table(file: UploadFile, source_column: str, target_column: str) -> pd.DataFrame:
    try:
        ext = Path(file.filename or "").suffix.lower()

        if ext == ".xlsx":
            df = pd.read_excel(
                file.file, dtype={"cow_id": str}, keep_default_na=False
            )
        elif ext == ".csv":
            df = pd.read_csv(
                file.file, dtype={"cow_id": str}, keep_default_na=False
            )
        else:
            raise ValueError("Expected .xlsx or .csv")

        # Берем колонку из файла (source_column) и переименовываем в target_column
        df = df[["cow_id", source_column]].copy()
        df = df.rename(columns={source_column: target_column})
        
        df["cow_id"] = df["cow_id"].str.strip()

        if df.empty or df["cow_id"].eq("").any():
            raise ValueError("Empty table or cow_id")

                # Убираем проверку на дубликаты
        df[target_column] = pd.to_numeric(df[target_column], errors="raise")

        if not df[target_column].map(math.isfinite).all():
            raise ValueError("Invalid measurement")

        # Группируем по корове и берем среднее значение
        df = df.groupby("cow_id", as_index=False)[target_column].mean()

        return df

    except Exception as e:
        raise HTTPException(
            status_code=422, detail=f"{target_column}: {e}"
        ) from e


def merge_files(
    activity: UploadFile,
    rumination: UploadFile,
    temperature: UploadFile,
) -> pd.DataFrame:
    a = read_table(activity, "activity_counts", "activity")
    r = read_table(rumination, "rumination_min", "rumination")
    t = read_table(temperature, "temperature_c", "temperature")

    if (
        set(a["cow_id"]) != set(r["cow_id"])
        or set(a["cow_id"]) != set(t["cow_id"])
    ):
        raise HTTPException(
            status_code=422,
            detail="Files contain different cow_id sets",
        )

    return a.merge(r, on="cow_id").merge(t, on="cow_id")