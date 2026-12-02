"""TEMPORARY in-memory storage: which sensor files were uploaded last time.
The backend developer replaces this with PostgreSQL."""

last_sources = {"accelerometer": False, "rumination": False, "temperature": False}


def set_sources(sources: dict) -> None:
    last_sources.update(sources)