def test_apply_multi_area_atomic_204(client, fake_backend):
    fake_backend.calls.clear()
    r = client.post("/led/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "mode": "Static", "r": 1, "g": 2, "b": 3},
        {"type": "MSI_VGA", "index": 0, "r": 4, "g": 5, "b": 6},
    ]})
    assert r.status_code == 204
    bulk = [c for c in fake_backend.calls if c[0] == "apply_bulk"]
    assert len(bulk) == 1                      # single transaction
    assert bulk[0][1] == (("MSI_MB", 0), ("MSI_VGA", 0))


def test_apply_rejects_all_if_one_invalid_and_writes_nothing(client, fake_backend):
    fake_backend.calls.clear()
    r = client.post("/led/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "r": 1, "g": 2, "b": 3},
        {"type": "MSI_FAN", "index": 0, "r": 4, "g": 5, "b": 6},   # bad area
    ]})
    assert r.status_code == 422
    body = r.json()
    assert any(f["code"] == "AREA_NOT_FOUND" for f in body["failures"])
    assert [c for c in fake_backend.calls if c[0] == "apply_bulk"] == []


def test_apply_bad_mode_returns_422(client):
    r = client.post("/led/apply", json={"areas": [
        {"type": "MSI_MB", "index": 0, "mode": "NopeStyle"},
    ]})
    assert r.status_code == 422
    assert r.json()["failures"][0]["code"] == "MODE_NOT_SUPPORTED"


def test_apply_empty_areas_422_from_schema(client):
    r = client.post("/led/apply", json={"areas": []})
    assert r.status_code == 422
