import csv
import io

from fastapi.responses import StreamingResponse
from app.merge_files import merge_files
    
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.ml.model import predict
from app.schemas import CowData, Prediction, PredictRequest

app = FastAPI(
    title="Mastitis Detector",
    version="0.1.0",
    docs_url=None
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
    

@app.post("/merge")
def merge_endpoint(
    activity: UploadFile,
    rumination: UploadFile,
    temperature: UploadFile,
):
    df = merge_files(activity, rumination, temperature)

    output = io.BytesIO()
    df.to_excel(output, index=False)
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=merged.xlsx"
        },
    )


@app.post("/predict/files", response_model=list[Prediction])
def predict_files(
    activity: UploadFile,
    rumination: UploadFile,
    temperature: UploadFile,
):
    df = merge_files(activity, rumination, temperature)
    cows = [CowData(**row) for row in df.to_dict("records")]
    return ranked(cows)

@app.get("/docs", include_in_schema=False)
def custom_docs():
    html = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title
    )
    css = """
    <style>
        .swagger-ui .info .title span,
        .swagger-ui .info .link {
            display: none !important;
        }
    </style>
    """
    return HTMLResponse(
        html.body.decode().replace("</head>", css + "</head>")
    )
    