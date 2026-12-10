"""Integration tests: auth, upload validation, ingestion -> Qdrant -> hybrid retrieval, per-user isolation."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag.retrieval import retrieve

REPORT = (
    "--- Page 1 ---\nACME CORP ANNUAL REPORT\nCONSOLIDATED STATEMENTS OF INCOME\nFiscal Year | Revenue | Net Income\nFY2024 | 11,409 | 1,197\nFY2025 | 12,778 | 1,886\n"
    "--- Page 2 ---\nMANAGEMENT'S DISCUSSION AND ANALYSIS\nRevenue increased in fiscal 2025 due to strong enterprise demand. Net income rose on lower input costs.\n"
).encode()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def auth(client, email, password="password123"):
    client.post("/api/auth/register", json={"email": email, "password": password})
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def upload(client, headers, name="acme.txt", data=REPORT, mime="text/plain"):
    return client.post("/api/documents/upload", headers=headers, files={"file": (name, data, mime)})


def test_registration_login_and_protection(client):
    assert client.post("/api/auth/register", json={"email": "a@x.com", "password": "password123"}).status_code == 201
    assert client.post("/api/auth/register", json={"email": "a@x.com", "password": "password123"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "a@x.com", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/documents").status_code == 401
    h = auth(client, "a@x.com")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == "a@x.com" and "password" not in str(me)


def test_upload_validation(client):
    h = auth(client, "v@x.com")
    assert upload(client, h, "evil.exe", b"MZ", "application/octet-stream").status_code == 415
    assert upload(client, h, "empty.txt", b"").status_code == 400
    assert upload(client, h, "fake.pdf", b"not a pdf at all", "application/pdf").status_code == 400
    assert upload(client, h, "doc.pdf", b"%PDF-1.4", "text/html").status_code == 415


def test_ingestion_pipeline_and_retrieval_with_isolation(client):
    alice, bob = auth(client, "alice@x.com"), auth(client, "bob@x.com")
    r = upload(client, alice)
    assert r.status_code == 202
    doc_id = r.json()["id"]

    doc = client.get(f"/api/documents/{doc_id}", headers=alice).json()  # background task already ran
    assert doc["processing_status"] == "Ready", doc
    assert doc["page_count"] == 2

    chunks = client.get(f"/api/documents/{doc_id}/chunks", headers=alice).json()
    assert {c["page_number"] for c in chunks} == {1, 2}

    uid = client.get("/api/auth/me", headers=alice).json()["id"]
    hits = asyncio.run(retrieve("FY2025 revenue net income", uid, top_n=3))
    assert hits and hits[0]["page"] == 1 and "12,778" in hits[0]["content"]
    assert all(h["document_id"] == doc_id for h in hits)

    bob_id = client.get("/api/auth/me", headers=bob).json()["id"]
    assert asyncio.run(retrieve("FY2025 revenue", bob_id)) == []  # data isolation
    assert client.get(f"/api/documents/{doc_id}", headers=bob).status_code == 404
    assert client.delete(f"/api/documents/{doc_id}", headers=bob).status_code == 404

    assert client.delete(f"/api/documents/{doc_id}", headers=alice).status_code == 204
    assert asyncio.run(retrieve("FY2025 revenue", uid)) == []


def test_conversations_crud_and_isolation(client):
    a, b = auth(client, "c1@x.com"), auth(client, "c2@x.com")
    conv = client.post("/api/conversations", headers=a, json={"title": "Q"}).json()
    assert client.get(f"/api/conversations/{conv['id']}", headers=a).json()["messages"] == []
    assert client.get(f"/api/conversations/{conv['id']}", headers=b).status_code == 404
    assert [c["id"] for c in client.get("/api/conversations", headers=a).json()] == [conv["id"]]
    assert client.delete(f"/api/conversations/{conv['id']}", headers=a).status_code == 204


def test_chat_stream_end_to_end_with_fake_llm(client, fake_llm):
    h = auth(client, "chat@x.com")
    upload(client, h)
    with client.stream("POST", "/api/chat/stream", headers=h, json={"query": "What was revenue in FY2025?"}) as r:
        body = "".join(r.iter_text())
    assert r.status_code == 200 and '"type": "conversation"' in body and '"type": "done"' in body and "[DONE]" in body
    convs = client.get("/api/conversations", headers=h).json()
    detail = client.get(f"/api/conversations/{convs[0]['id']}", headers=h).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    stats = client.get("/api/analytics", headers=h).json()
    assert stats["totals"]["queries"] == 1 and stats["agent_stats"]


def test_evaluation_summary_is_null_without_runs(client):
    h = auth(client, "ev@x.com")
    assert client.get("/api/evaluations/summary", headers=h).json() == {"runs": [], "latest": None}
    assert client.get("/api/health").json() == {"status": "ok"}
