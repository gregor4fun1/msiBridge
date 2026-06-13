def test_healthz_ok_when_sdk_initialised(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["sdk_initialized"] is True
    assert body["areas"] == 7  # fake rig has 7 areas (5 MB + 1 VGA + 1 DRAM)


def test_cors_preflight_allows_localhost(client):
    r = client.options(
        "/mystic-light/devices",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_preflight_rejects_arbitrary_host(client):
    r = client.options(
        "/mystic-light/devices",
        headers={
            "Origin": "http://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    # When origin isn't allowed, no ACAO header is added
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
