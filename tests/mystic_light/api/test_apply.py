from tests.mystic_light.api.conftest import wait_for


def test_apply_multi_area_returns_202_and_applies_once(client, fake_backend):
    fake_backend.calls.clear()
    r = client.post("/mystic-light/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "mode": "Static", "r": 1, "g": 2, "b": 3},
        {"type": "MSI_VGA", "index": 0, "r": 4, "g": 5, "b": 6},
    ]})
    assert r.status_code == 202
    bulk = wait_for(lambda: [c for c in fake_backend.calls if c[0] == "apply_bulk"])
    assert len(bulk) == 1
    assert set(bulk[0][1]) == {("MSI_MB", 0), ("MSI_VGA", 0)}


def test_apply_rejects_all_if_one_invalid_and_enqueues_nothing(client, fake_backend):
    fake_backend.calls.clear()
    r = client.post("/mystic-light/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "r": 1, "g": 2, "b": 3},
        {"type": "MSI_FAN", "index": 0, "r": 4, "g": 5, "b": 6},
    ]})
    assert r.status_code == 422
    assert any(f["code"] == "AREA_NOT_FOUND" for f in r.json()["failures"])
    import time
    time.sleep(0.1)
    assert [c for c in fake_backend.calls if c[0] == "apply_bulk"] == []


def test_apply_bad_mode_returns_422(client):
    r = client.post("/mystic-light/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "mode": "NopeStyle"},
    ]})
    assert r.status_code == 422
    assert r.json()["failures"][0]["code"] == "MODE_NOT_SUPPORTED"


def test_apply_empty_areas_422_from_schema(client):
    r = client.post("/mystic-light/apply", json={"areas": []})
    assert r.status_code == 422
