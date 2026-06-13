def test_post_color_returns_202(client):
    r = client.post("/mystic-light/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 10, "g": 20, "b": 30})
    assert r.status_code == 202


def test_post_color_validates_rgb_range(client):
    r = client.post("/mystic-light/color", json={"type": "MSI_MB", "index": 0,
                                         "r": 256, "g": 0, "b": 0})
    assert r.status_code == 422


def test_post_color_unknown_area_404(client):
    r = client.post("/mystic-light/color", json={"type": "MSI_FAN", "index": 0,
                                         "r": 0, "g": 0, "b": 0})
    assert r.status_code == 404
    assert r.json()["code"] == "MLAPI_DEVICE_NOT_FOUND"


def test_post_color_eventually_applied(client, fake_backend):
    from tests.mystic_light.api.conftest import wait_for
    client.post("/mystic-light/color", json={"type": "MSI_MB", "index": 0,
                                     "r": 7, "g": 8, "b": 9})
    applied = wait_for(lambda: [c for c in fake_backend.calls if c[0] == "apply_bulk"])
    assert applied and applied[-1][1] == (("MSI_MB", 0),)


def test_post_style_returns_202(client):
    r = client.post("/mystic-light/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "Breathing"})
    assert r.status_code == 202


def test_post_style_unsupported_returns_409(client):
    r = client.post("/mystic-light/style", json={"type": "MSI_MB", "index": 0,
                                         "style": "NotAReal Style"})
    assert r.status_code == 409
    assert r.json()["code"] == "MLAPI_NOT_SUPPORTED"


def test_post_style_eventually_applied(client):
    from tests.mystic_light.api.conftest import wait_for
    client.post("/mystic-light/style", json={"type": "MSI_MB", "index": 0, "style": "Breathing"})

    def applied():
        a = next(x for x in client.get("/mystic-light/devices").json()["areas"]
                 if x["type"] == "MSI_MB" and x["index"] == 0)
        return a["mode_index"] == 5            # Breathing is index 5 on the MB list

    assert wait_for(applied) is True
