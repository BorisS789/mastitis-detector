"""Fixed test data returned by the stub backend (same as sample_data/test.csv)."""
from app.schemas import CowData

TEST_COWS = [
    CowData(cow_id="12", activity=45, rumination=380, temperature=39.8),
    CowData(cow_id="13", activity=80, rumination=480, temperature=38.5),
    CowData(cow_id="14", activity=60, rumination=390, temperature=39.2),
]