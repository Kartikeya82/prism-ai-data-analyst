import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app, base_url="http://localhost")


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_cors_allows_dev_server(origin):
    response = client.options(
        "/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_other_origins():
    response = client.options(
        "/health",
        headers={"Origin": "http://example.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("origin", ["http://evil.example", "null"])
def test_other_origin_post_refused(origin):
    response = client.post(
        "/datasets/upload", files={"file": ("a.csv", b"a\n1\n")}, headers={"Origin": origin}
    )
    assert response.status_code == 403


@pytest.mark.parametrize("headers", [{"Origin": "http://localhost:5173"}, {}])
def test_own_pages_and_tools_may_post(headers):
    # 400 means the request reached the endpoint, which found no file.
    assert client.post("/datasets/upload", headers=headers).status_code == 400


def test_unknown_host_name_refused():
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400
