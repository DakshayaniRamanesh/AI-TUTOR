import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api import v1
from backend.domain.reasoning.math_parser import parse_math
from backend.domain.reasoning.math_validator import validate_transition
from shared.contracts.reasoning import ValidationResult, ValidationVerdict


PATH = "/api/v1/reasoning/validate"


@pytest.fixture
def client():
    with TestClient(v1.create_app(), base_url="http://127.0.0.1") as http:
        yield http


def test_health_and_capabilities(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    caps = client.get("/api/v1/capabilities")
    assert caps.status_code == 200
    assert caps.json() == {
        "api_version": "v1",
        "reasoning_validation": "available_locally",
        "tutor": "not_exposed", "ocr": "not_exposed", "graph": "not_exposed",
        "media": "not_exposed",
        "provider_configuration": "not_inspected", "provider_availability": "not_checked",
    }


@pytest.mark.parametrize(("previous", "current", "verdict"), [
    ("2x=4", "x=2", "VALID"),
    ("2x=4", "x=3", "INVALID"),
    ("2x==4", "x=2", "UNKNOWN"),
    ("x+y=2", "x=2-y", "UNKNOWN"),
    ("x^2=4", "x=2", "INVALID"),
    ("", "x=2", "UNKNOWN"),
])
def test_http_matches_canonical_domain(client, previous, current, verdict):
    payload = {"previous_text": previous, "current_text": current, "step_id": "test-step-42"}
    direct = validate_transition(parse_math(previous), parse_math(current), payload["step_id"])
    response = client.post(PATH, json=payload)
    assert response.status_code == 200
    assert response.json() == direct.model_dump(mode="json")
    assert response.json()["verdict"] == verdict
    assert response.json()["step_id"] == "test-step-42"


def test_default_step_id_matches_domain(client):
    response = client.post(PATH, json={"previous_text": "2x=4", "current_text": "x=2"})
    direct = validate_transition(parse_math("2x=4"), parse_math("x=2"))
    assert response.status_code == 200
    assert response.json() == direct.model_dump(mode="json")
    assert response.json()["step_id"] == "dummy_id"


@pytest.mark.parametrize("bad", [
    {"previous_text": "x=1"},
    {"previous_text": [], "current_text": "x=1"},
    {"previous_text": "x=1", "current_text": 1},
    {"previous_text": "x=1", "current_text": "x=1", "step_id": None},
    {"previous_text": "x=1", "current_text": "x=1", "step_id": "  "},
    {"previous_text": "x=1", "current_text": "x=1", "step_id": 7},
    {"previous_text": "x=1", "current_text": "x=1", "extra": "not returned"},
    ["x=1", "x=1"],
])
def test_malformed_payload_is_not_math_unknown(client, bad):
    response = client.post(PATH, json=bad)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request payload."}


def test_malformed_json_is_not_echoed(client):
    response = client.post(PATH, content='{"fixture"', headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request payload."}


@pytest.mark.parametrize("headers, code", [
    ({"content-type": "text/plain"}, 415),
    ({"origin": "http://other.invalid", "content-type": "application/json"}, 403),
    ({"host": "other.invalid", "content-type": "application/json"}, 400),
])
def test_browser_boundary_rejects_non_local_requests(client, monkeypatch, headers, code):
    def must_not_parse(*args):
        pytest.fail("Rejected request reached the parser")

    monkeypatch.setattr(v1, "parse_math", must_not_parse)
    response = client.post(PATH, content='{"previous_text":"x=1","current_text":"x=1"}', headers=headers)
    assert response.status_code == code


@pytest.mark.parametrize("wrapped", [False, True])
def test_operational_failure_is_redacted(client, monkeypatch, wrapped):
    def fail(*args):
        if wrapped:
            return ValidationResult(
                step_id="dummy_id", verdict=ValidationVerdict.UNKNOWN,
                explanation="Validation failed: synthetic internal diagnostic",
            )
        raise RuntimeError("synthetic internal diagnostic")

    monkeypatch.setattr(v1, "validate_transition", fail)
    response = client.post(PATH, json={"previous_text": "x=1", "current_text": "x=1"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Validation could not be completed."}


def test_fresh_process_starts_and_validates_without_services(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = """
import asyncio
import importlib.abc
import os
import socket
import sys

sys.path.insert(0, sys.argv[1])
os.environ["KESTREL_DATA_ROOT"] = os.getcwd()

class BlockHeavyImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        blocked = (
            "app", "PyQt6", "sqlalchemy", "dotenv", "manim", "matplotlib",
            "backend.local_server", "backend.application", "backend.infrastructure",
            "google", "openai", "langchain", "qdrant_client",
        )
        if any(fullname == name or fullname.startswith(name + ".") for name in blocked):
            raise AssertionError(f"Unexpected service import: {fullname}")

sys.meta_path.insert(0, BlockHeavyImports())

def no_connect(*args, **kwargs):
    raise AssertionError("API made a network connection")

# Create the event loop's internal wake-up pipe before guarding connections.
loop = asyncio.new_event_loop()
try:
    socket.socket.connect = no_connect
    socket.socket.connect_ex = no_connect
    socket.create_connection = no_connect
    import httpx
    from backend.api.v1 import create_app

    async def check():
        app = create_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
            ) as client:
                assert (await client.get("/api/v1/health")).json() == {"status": "ok"}
                assert (await client.get("/api/v1/capabilities")).status_code == 200
                response = await client.post("/api/v1/reasoning/validate", json={
                    "previous_text": "2x=4", "current_text": "x=2",
                })
                assert response.status_code == 200, response.text
                assert response.json()["verdict"] == "VALID"

    loop.run_until_complete(check())
finally:
    loop.close()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(root)],
        cwd=tmp_path, capture_output=True, text=True, timeout=40,
        env={key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP") if key in os.environ},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not list(tmp_path.iterdir())
