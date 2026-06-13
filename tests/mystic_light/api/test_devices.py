from tests.mystic_light.api.conftest import wait_for


def test_devices_returns_seven_live_areas(client):
    r = client.get("/mystic-light/devices")
    assert r.status_code == 200
    body = r.json()
    assert body["initialized"] is True
    assert len(body["areas"]) == 7
    a0 = body["areas"][0]
    assert a0["type"] == "MSI_MB" and a0["index"] == 0
    assert a0["display_name"] == "PCH"
    assert a0["supported_modes"][7] == "Static"
    assert a0["color"] is not None
    types = {a["type"] for a in body["areas"]}
    assert {"MSI_VGA", "MSI_DRAM"} <= types


def test_devices_reflects_a_prior_write_after_pacer(client):
    client.post("/mystic-light/color", json={"type": "MSI_MB", "index": 0,
                                    "r": 9, "g": 8, "b": 7})

    def pch_color():
        body = client.get("/mystic-light/devices").json()
        pch = next(a for a in body["areas"]
                   if a["type"] == "MSI_MB" and a["index"] == 0)
        return pch["color"] == {"r": 9, "g": 8, "b": 7}

    assert wait_for(pch_color) is True
