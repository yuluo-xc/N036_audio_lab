"""Contract tests for the public algorithm-platform adapter (/platform/*).

The platform page calls the endpoint cross-origin without cookies or keys and
then loads the returned artifact URLs, so these tests assert the exact
response shape, CORS headers, error envelope and the auth boundary.
"""
import json

from fastapi.testclient import TestClient

from audio_watermark.pipeline import synthetic
from audio_watermark.web import create_app

ORIGIN = "http://localhost:5173"
METHOD = "group_n036_audio_watermark"


def _client(tmp_path, **kwargs):
    return TestClient(create_app(tmp_path / "web"), **kwargs)


def _wav(tmp_path, seconds=1.6):
    path = tmp_path / "input.wav"
    synthetic(path, duration=seconds)
    return path.read_bytes()


def _post(client, wav, params, method=METHOD):
    return client.post(
        "/platform/process",
        files={"audio": ("input.wav", wav, "audio/wav")},
        data={"method_id": method, "parameters": json.dumps(params)},
        headers={"Origin": ORIGIN},
    )


def test_platform_process_contract(tmp_path):
    client = _client(tmp_path, raise_server_exceptions=False)
    wav = _wav(tmp_path)
    response = _post(client, wav, {"preset": "best_balanced", "tamper_type": "zero_range",
                                   "tamper_start": 0.3, "tamper_end": 0.6})
    assert response.status_code == 200, response.text
    assert response.headers.get("access-control-allow-origin") == "*"
    body = response.json()
    assert isinstance(body["message"], str) and body["message"]
    artifacts = body["artifacts"]
    assert 1 <= len(artifacts) <= 20
    assert [a["filename"] for a in artifacts] == [
        "watermarked.wav", "attacked.wav", "recovered.wav", "detection_recovery.png", "report.json"]
    for artifact in artifacts:
        assert artifact["kind"] in ("audio", "image", "json", "video", "text")
        assert artifact["label"]
        assert artifact["url"].startswith("files/")  # relative to the endpoint URL
        fetched = client.get("/platform/" + artifact["url"], headers={"Origin": ORIGIN})
        assert fetched.status_code == 200, (artifact["filename"], fetched.text)
        assert fetched.headers.get("access-control-allow-origin") == "*"
        if artifact["filename"].endswith(".wav"):
            assert fetched.content[:4] == b"RIFF"
    report = json.loads(client.get("/platform/" + artifacts[-1]["url"]).content)
    assert report["preset"]["name"] == "best_balanced"
    assert report["tamper"]["kind"] == "silence"
    assert report["detection"]["n_flagged_frames"] > 0
    intervals = report["detection"]["flagged_intervals_seconds"]
    assert intervals and sum(b - a for a, b in intervals) < 0.8, intervals  # only the damaged span
    assert report["recovery"]["status"] == "ok"
    assert report["metrics"]["recall"] is not None and report["metrics"]["recall"] >= 0.8
    assert "region_gain_db" in report["metrics"]


def test_platform_errors_auth_and_preflight(tmp_path, monkeypatch):
    monkeypatch.setenv("N036_PASSWORD", "test-only-password")
    client = _client(tmp_path)
    wav = _wav(tmp_path, seconds=0.8)

    # Preflight for the cross-origin POST (no auth required for /platform/*).
    preflight = client.options("/platform/process", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert preflight.status_code == 204
    assert preflight.headers.get("access-control-allow-origin") == "*"

    # The local UI keeps Basic auth; the platform adapter is public.
    assert client.get("/api/health").status_code == 401
    assert client.get("/platform/files/" + "0" * 32 + "/report.json").status_code == 404

    bad_cases = [
        {"preset": "nope"}, {"tamper_type": "mp3"}, {"tamper_ratio": 0.9},
        {"unknown_key": 1}, {"tamper_start": 0.9, "tamper_end": 0.3},
        {"tamper_end": 5.0},  # exceeds the 0.8 s demo clip -> friendly 400
        {"preset": "paper_faithful", "tamper_type": "zero_range", "tamper_start": 0.2, "tamper_end": 0.5,
         "bad": True},
    ]
    for params in bad_cases:
        response = _post(client, wav, params)
        assert response.status_code == 400, (params, response.text)
        assert "error" in response.json()
    wrong_method = _post(client, wav, {"preset": "paper_faithful"}, method="image_watermark")
    assert wrong_method.status_code == 400 and "error" in wrong_method.json()

    # Detection-only run (no tamper) returns the minimal artifact set.
    clean = _post(client, wav, {"preset": "paper_faithful", "tamper_type": "none"}, method="")
    assert clean.status_code == 200, clean.text
    assert [a["filename"] for a in clean.json()["artifacts"]] == ["watermarked.wav", "report.json"]
    token = clean.json()["artifacts"][0]["url"].split("/")[1]
    assert client.get(f"/platform/files/{token}/metadata.json").status_code == 404
    assert client.get(f"/platform/files/{token}/..%2Fmetadata.json").status_code == 404


def test_platform_tamper_ratio_argument(tmp_path):
    client = _client(tmp_path)
    wav = _wav(tmp_path)
    response = _post(client, wav, {"preset": "best_recovery", "tamper_type": "random_frames",
                                   "tamper_ratio": 0.2})
    assert response.status_code == 200, response.text
    report = json.loads(client.get("/platform/" + response.json()["artifacts"][-1]["url"]).content)
    assert report["tamper"]["kind"] == "random_frames"
    assert report["tamper"]["actual_modified_fraction"] > 0
    assert report["detection"]["n_flagged_frames"] > 0
