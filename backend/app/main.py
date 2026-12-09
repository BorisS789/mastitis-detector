import csv
import io

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.history_stub import make_history
from app.ml.model import predict
from app.schemas import (
    AnalysisResult,
    CowData,
    Measurement,
    Prediction,
    PredictRequest,
    Sources,
)
from app.store import last_sources, set_sources
from app.test_data import TEST_COWS

app = FastAPI(title="Mastitis Detector")

origins = [
    "http://localhost:5173",  # из README сайт открывается на 5173
    "http://localhost:5174",  # на случай, если порт занят и Vite взял следующий
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def ranked(cows: list[CowData]) -> list[Prediction]:
    return sorted(predict(cows), key=lambda p: p.probability, reverse=True)


async def is_uploaded(f: UploadFile | None) -> bool:
    return f is not None and len(await f.read()) > 0


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/predict", response_model=list[Prediction])
def predict_endpoint(req: PredictRequest):
    return ranked(req.cows)


@app.post("/predict/csv", response_model=list[Prediction])
async def predict_csv(file: UploadFile):
    text = (await file.read()).decode("utf-8-sig")
    try:
        cows = [CowData(**row) for row in csv.DictReader(io.StringIO(text))]
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Bad CSV: {e}")
    return ranked(cows)


@app.post("/analyze", response_model=AnalysisResult)
async def analyze(
    accelerometer: UploadFile | None = None,
    rumination: UploadFile | None = None,
    temperature: UploadFile | None = None,
):
    """STUB: ignores file contents, only records which sensor files came."""
    sources = {
        "accelerometer": await is_uploaded(accelerometer),
        "rumination": await is_uploaded(rumination),
        "temperature": await is_uploaded(temperature),
    }
    if not any(sources.values()):
        raise HTTPException(status_code=422, detail="Upload at least one sensor file")
    set_sources(sources)
    return AnalysisResult(sources=Sources(**sources), predictions=ranked(TEST_COWS))


@app.get("/cows/{cow_id}/history", response_model=list[Measurement])
def cow_history(cow_id: str, days: int = Query(7, ge=2, le=60)):
    cow = next((c for c in TEST_COWS if c.cow_id == cow_id), None)
    if cow is None:
        raise HTTPException(status_code=404, detail="Unknown cow_id")
    return make_history(cow, last_sources, days)