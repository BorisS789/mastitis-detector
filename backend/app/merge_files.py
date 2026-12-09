import math
from pathlib import Path

import pandas as pd
from fastapi import HTTPException, UploadFile


def read_table(file: UploadFile, column: str) -> pd.DataFrame:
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

        df = df[["cow_id", column]].copy()
        df["cow_id"] = df["cow_id"].str.strip()

        if df.empty or df["cow_id"].eq("").any():
            raise ValueError("Empty table or cow_id")

        if df["cow_id"].duplicated().any():
            raise ValueError("Duplicate cow_id")

        df[column] = pd.to_numeric(df[column], errors="raise")

        if not df[column].map(math.isfinite).all():
            raise ValueError("Invalid measurement")

        return df

    except Exception as e:
        raise HTTPException(
            status_code=422, detail=f"{column}: {e}"
        ) from e


def merge_files(
    activity: UploadFile,
    rumination: UploadFile,
    temperature: UploadFile,
) -> pd.DataFrame:
    a = read_table(activity, "activity")
    r = read_table(rumination, "rumination")
    t = read_table(temperature, "temperature")

    if (
        set(a["cow_id"]) != set(r["cow_id"])
        or set(a["cow_id"]) != set(t["cow_id"])
    ):
        raise HTTPException(
            status_code=422,
            detail="Files contain different cow_id sets",
        )

    return a.merge(r, on="cow_id").merge(t, on="cow_id")
