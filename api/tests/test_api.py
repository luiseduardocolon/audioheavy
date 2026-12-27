from fastapi.testclient import TestClient

from app import mixcloud
from app.main import app

client = TestClient(app)


def test_health(sample_catalog):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "mixes": 2}


def test_mixes_local_normalizes(sample_catalog):
    body = client.get("/api/mixes").json()
    assert body["source"] == "local"
    assert body["count"] == 2
    alpha = body["mixes"][0]
    assert alpha["genres"] == ["tropical house", "afro house"]
    assert alpha["camelot_keys"] == ["8A", "9A"]


def test_filter_by_genre_and_key(sample_catalog):
    assert client.get("/api/mixes", params={"genre": "Afro House"}).json()["count"] == 1
    assert client.get("/api/mixes", params={"key": "9a"}).json()["count"] == 1
    assert client.get("/api/mixes", params={"key": "1B"}).json()["count"] == 0


def test_unknown_bpm_never_matches_bpm_filter(sample_catalog):
    body = client.get("/api/mixes", params={"bpm_min": 120, "bpm_max": 124}).json()
    assert [m["slug"] for m in body["mixes"]] == ["alpha"]


def test_bpm_out_of_range_rejected(sample_catalog):
    assert client.get("/api/mixes", params={"bpm_min": 20}).status_code == 422


def test_home_leads_to_docs():
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 307 and resp.headers["location"] == "/docs"


def test_other_sites_may_read_but_not_write(sample_catalog):
    headers = {"Origin": "https://audioheavy.com"}
    assert client.get("/api/health", headers=headers).headers["access-control-allow-origin"] == "*"
    preflight = {**headers, "Access-Control-Request-Method": "POST"}
    assert client.options("/api/mixes", headers=preflight).status_code == 400


def test_live_reads_mixcloud_once_per_window(sample_catalog, monkeypatch):
    calls = []
    monkeypatch.setattr(mixcloud, "_cache", {})
    monkeypatch.setattr(mixcloud, "fetch_mixes", lambda user: calls.append(user))
    for _ in range(3):
        client.get("/api/mixes", params={"live": True})
    assert len(calls) == 1


def test_live_falls_back_to_local(sample_catalog, monkeypatch):
    monkeypatch.setattr(mixcloud, "_cache", {})
    monkeypatch.setattr(mixcloud, "fetch_mixes", lambda user: None)
    body = client.get("/api/mixes", params={"live": True}).json()
    assert body["source"] == "local"
    assert body["count"] == 2
