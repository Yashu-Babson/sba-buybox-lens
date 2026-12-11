"""Download the official SBA 7(a) FOIA file (FY2020-present) and its data dictionary.

Source: https://data.sba.gov/dataset/7a-504-foia
Run with: uv run python db/download_data.py
"""

import datetime
from pathlib import Path

import requests

DATA_DIR = Path(__file__).parent / "data"

# Source page: https://data.sba.gov/dataset/7a-504-foia
FILES = {
    "FOIA_7a_FY2020_Present.csv": "https://data.sba.gov/sites/default/files/uploaded_resources/FOIA_7a_FY2020_Present_asof_260930.csv",
    "7a_504_foia_data_dictionary.xlsx": "https://data.sba.gov/sites/default/files/uploaded_resources/7a_504_foia_data_dictionary.xlsx",
}


def download(url: str, destination: Path) -> None:
    response = requests.get(url, stream=True)
    response.raise_for_status()
    with open(destination, "wb") as f:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            f.write(chunk)
    print(f"Saved {destination.name} ({destination.stat().st_size:,} bytes)")


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    snapshot_lines = [f"Downloaded on {datetime.date.today().isoformat()}"]
    for filename, url in FILES.items():
        destination = DATA_DIR / filename
        download(url, destination)
        snapshot_lines.append(f"{filename} <- {url}")
    (DATA_DIR / "SNAPSHOT.txt").write_text("\n".join(snapshot_lines) + "\n")


if __name__ == "__main__":
    main()
