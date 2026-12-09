from app.schemas import CowData

last_sources = {
    "accelerometer": False,
    "rumination": False,
    "temperature": False,
}

last_analysis: tuple[list[CowData], bytes] | None = None


def set_sources(sources: dict) -> None:
    last_sources.update(sources)


def set_analysis(cows: list[CowData], excel: bytes) -> None:
    global last_analysis
    last_analysis = (cows, excel)
