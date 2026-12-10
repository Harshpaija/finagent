"""Registers an evaluation user and uploads the synthetic fixtures through the REST API.

Usage: python evaluation/ingest_fixtures.py [--base-url http://localhost:8000] [--email eval@finagent.local] [--password ...]
Prints EVAL_USER_ID and EVAL_DOCUMENT_IDS to export before running `python -m evaluation.runner`.
"""
import argparse
import time
from pathlib import Path

import httpx

FIX = Path(__file__).parent / "datasets" / "fixtures"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--email", default="eval@finagent.local")
    ap.add_argument("--password", default="eval-password-123")
    a = ap.parse_args()
    api = a.base_url.rstrip("/") + "/api"
    with httpx.Client(timeout=60) as c:
        r = c.post(f"{api}/auth/register", json={"email": a.email, "password": a.password})
        if r.status_code not in (201, 409):
            r.raise_for_status()
        token = c.post(f"{api}/auth/login", json={"email": a.email, "password": a.password}).raise_for_status().json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        user_id = c.get(f"{api}/auth/me", headers=h).raise_for_status().json()["id"]
        existing = {d["filename"]: d for d in c.get(f"{api}/documents", headers=h).json()}
        ids = []
        for f in sorted(FIX.glob("*.txt")):
            if f.name in existing and existing[f.name]["processing_status"] == "Ready":
                ids.append(existing[f.name]["id"])
                continue
            with f.open("rb") as fh:
                doc = c.post(f"{api}/documents/upload", headers=h, files={"file": (f.name, fh, "text/plain")}).raise_for_status().json()
            ids.append(doc["id"])
        for doc_id in ids:
            for _ in range(180):
                d = c.get(f"{api}/documents/{doc_id}", headers=h).json()
                if d["processing_status"] in ("Ready", "Failed"):
                    print(f"{d['filename']}: {d['processing_status']} {d.get('error_message') or ''}")
                    break
                time.sleep(2)
    print(f"\nEVAL_USER_ID={user_id}\nEVAL_DOCUMENT_IDS={','.join(ids)}")


if __name__ == "__main__":
    main()
