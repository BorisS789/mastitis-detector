import csv
import io

from fastapi.responses import Response
from app import store
from app.merge_files import merge_files
    
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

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

app = FastAPI(
    title="Mastitis Detector",
    version="0.1.0",
    docs_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def ranked(cows: list[CowData]) -> list[Prediction]:
    return sorted(predict(cows), key=lambda p: p.probability, reverse=True)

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
def analyze(
    accelerometer: UploadFile,
    rumination: UploadFile,
    temperature: UploadFile,
):
    df = merge_files(accelerometer, rumination, temperature)
    
    df = df.rename(columns={
        "activity_counts": "activity",
        "rumination_min": "rumination",
        "temperature_c": "temperature"
    })

    cows = [CowData(**row) for row in df.to_dict("records")]

    output = io.BytesIO()
    df.to_excel(output, index=False)

    sources = {
        "accelerometer": True,
        "rumination": True,
        "temperature": True,
    }

    predictions = ranked(cows)
    store.set_analysis(cows, output.getvalue())
    set_sources(sources)

    return AnalysisResult(
        sources=Sources(**sources),
        predictions=predictions,
    )

@app.get(
    "/merged.xlsx",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    }
                }
            }
        }
    },
)
def download_merged():
    analysis = store.last_analysis

    if analysis is None:
        raise HTTPException(
            status_code=404,
            detail="No merged file"
        )

    return Response(
        content=analysis[1],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=merged.xlsx"
        },
    )



@app.get("/cows/{cow_id}/history", response_model=list[Measurement])
def cow_history(cow_id: str, days: int = Query(7, ge=2, le=60)):
    analysis = store.last_analysis
    cows = TEST_COWS if analysis is None else analysis[0]

    cow = next((c for c in cows if c.cow_id == cow_id), None)

    if cow is None:
        raise HTTPException(status_code=404, detail="Unknown cow_id")

    return make_history(cow, last_sources, days)


@app.get("/docs", include_in_schema=False)
def custom_docs():
    html = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title="Mastitis Detector",
    )

    custom_css = """
    <style>
        .swagger-ui .info .title small,
        .swagger-ui .info .title span,
        .swagger-ui .info a {
            display: none !important;
        }
    </style>
    """

    content = html.body.decode("utf-8").replace(
        "</head>",
        custom_css + "</head>",
    )
    return HTMLResponse(content=content)
