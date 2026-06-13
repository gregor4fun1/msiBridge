def test_post_brightness_ok_202(client):
    r = client.post("/mystic-light/brightness", json={"type": "MSI_MB", "index": 0, "level": 5})
    assert r.status_code == 202


def test_post_brightness_above_max_returns_422(client):
    r = client.post("/mystic-light/brightness", json={"type": "MSI_MB", "index": 0, "level": 99})
    assert r.status_code == 422
    assert "max" in r.json()["detail"][0]["msg"].lower()


def test_post_brightness_unknown_area_404(client):
    r = client.post("/mystic-light/brightness", json={"type": "MSI_FAN", "index": 0, "level": 0})
    assert r.status_code == 404


def test_post_speed_ok_202(client):
    r = client.post("/mystic-light/speed", json={"type": "MSI_MB", "index": 0, "speed": 2})
    assert r.status_code == 202


def test_post_speed_above_max_returns_422(client):
    r = client.post("/mystic-light/speed", json={"type": "MSI_MB", "index": 0, "speed": 99})
    assert r.status_code == 422


def test_brightness_on_ram_409(client):
    # MSI_DRAM has max_bright == 0
    r = client.post("/mystic-light/brightness", json={"type": "MSI_DRAM", "index": 0, "level": 1})
    assert r.status_code == 409


def test_post_brightness_eventually_applied(client):
    from tests.mystic_light.api.conftest import wait_for
    client.post("/mystic-light/brightness", json={"type": "MSI_MB", "index": 0, "level": 4})

    def applied():
        a = next(x for x in client.get("/mystic-light/devices").json()["areas"]
                 if x["type"] == "MSI_MB" and x["index"] == 0)
        return a["brightness"] == 4

    assert wait_for(applied) is True


def test_post_speed_eventually_applied(client):
    from tests.mystic_light.api.conftest import wait_for
    client.post("/mystic-light/speed", json={"type": "MSI_MB", "index": 0, "speed": 1})

    def applied():
        a = next(x for x in client.get("/mystic-light/devices").json()["areas"]
                 if x["type"] == "MSI_MB" and x["index"] == 0)
        return a["speed"] == 1

    assert wait_for(applied) is True
