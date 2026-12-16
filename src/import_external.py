"""Normalize public PETG records from Zenodo 22892999, CC BY 4.0. No document macros."""

import csv
import hashlib
import io
import sys
import urllib.request
from pathlib import Path
import openpyxl

URL = "https://zenodo.org/records/22892999/files/Raw-Data-Set.xlsx?download=1"
EXPECTED = "88733576a9bcdc7bb1255d0e4fe6c47bf8deed7c3aa133d479cb132fa40ff4a4"
if __name__ == "__main__":
    raw = (
        Path(sys.argv[1]).read_bytes()
        if len(sys.argv) > 1
        else urllib.request.urlopen(URL, timeout=60).read()
    )
    assert hashlib.sha256(raw).hexdigest() == EXPECTED
    sheet = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True).active
    rows = list(sheet.values)
    assert len(rows) == 334 and len(rows[0]) == 15
    out = Path(__file__).resolve().parents[1] / "data/external/uts.csv"
    with out.open("w", encoding="utf8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
