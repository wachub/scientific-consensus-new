"""Re-extract the narrow factual OD730 endpoint table from published workbooks.

No third-party spreadsheets are redistributed. The source commit and both
cryptographic checksums are pinned in a manifest. Network is opt-in.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
from fractions import Fraction

DATA = Path(__file__).resolve().parents[1] / "evaluation" / "empirical_data"
SAMPLES = ("EVC -", "EVC +", "J23100 -", "J23100 +", "prha -", "prha +", "petE -", "petE +")
FIELDS = ("workbook", "sheet_row", "location", "institution_block", "sample",
          "reported_bio_replicate", "od0", "od24")
def block(location):
    # Two Düsseldorf measurement settings are conservatively one block.
    return "Duesseldorf" if location in ("Duesseldorf_I", "Duesseldorf_II") else location


def manifest():
    return json.loads((DATA / "source_manifest.json").read_text())


def verify_workbook(blob, entry):
    if (len(blob) != entry["size"]
            or hashlib.sha256(blob).hexdigest() != entry["sha256"]
            or hashlib.sha1(b"blob " + str(len(blob)).encode() + b"\0" + blob).hexdigest()
            != entry["git_blob_sha1"]):
        raise ValueError("Source workbook checksum mismatch: " + entry["path"])


def extract(source, *, download=False):
    from openpyxl import load_workbook
    m = manifest()
    results = []
    for entry in m["files"]:
        path = source / entry["path"]
        if not path.exists() and download:
            url = f"https://raw.githubusercontent.com/{m['source_repository']}/{m['source_commit']}/{entry['path']}"
            with urlopen(url, timeout=60) as response:
                blob = response.read(entry["size"] + 1)
            verify_workbook(blob, entry)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
        verify_workbook(path.read_bytes(), entry)
        location = path.parent.name
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = workbook[m["sheet"]].iter_rows(max_col=10, values_only=True)
            header = next(rows)
            if tuple(header) != ("Sample", "Bio Replicate", "Location", "T0",
                                 "T120", "T240", "T300", "T360", "T420", "T24h"):
                raise ValueError(f"Unexpected sheet headers: {path}")
            seen = set()
            for row_no, row in enumerate(rows, 2):
                sample, bio, _, od0, *_, od24 = row
                if sample is None and all(x is None for x in row):
                    continue
                if sample not in SAMPLES or sample in seen:
                    raise ValueError(f"Unexpected or duplicated sample: {path}:{row_no}")
                if (type(od0) not in (int, float) or type(od24) not in (int, float)
                        or Fraction(str(od0)) <= 0 or Fraction(str(od24)) <= 0):
                    raise ValueError(f"Missing or nonpositive endpoints: {path}:{row_no}")
                seen.add(sample)
                results.append(dict(zip(FIELDS, (entry["path"], str(row_no), location,
                                    block(location), sample, str(bio), str(od0), str(od24)))))
            if seen != set(SAMPLES):
                raise ValueError(f"Incomplete workbook: {path}")
        finally:
            workbook.close()
    return results


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_data(path=DATA / "od_endpoints.csv"):
    # The bundled extract is checksum-protected and schema-checked.
    expected = (DATA / "od_endpoints.sha256").read_text().strip()
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Endpoint extract checksum mismatch")
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected endpoint extract schema")
        rows = list(reader)
    entries = {e["path"] for e in manifest()["files"]}
    pairs = {(r["workbook"], r["sample"]) for r in rows}
    if (len(rows) != len(pairs) or pairs != {(p, s) for p in entries for s in SAMPLES}
            or any(r["institution_block"] != block(r["location"])
                   or r["location"] != Path(r["workbook"]).parent.name
                   or len(r["sheet_row"]) == 0 or int(r["sheet_row"]) < 2
                   or min(Fraction(r["od0"]), Fraction(r["od24"])) <= 0 for r in rows)):
        raise ValueError("Incomplete or invalid endpoint extract")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Local source workbook root/cache")
    parser.add_argument("--download", action="store_true", help="Fetch missing pinned workbooks")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = extract(args.source, download=args.download)
    write_csv(args.out, rows)
    print(f"{len(rows)} extracted pairs; SHA-256 {hashlib.sha256(args.out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
