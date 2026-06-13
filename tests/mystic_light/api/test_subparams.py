from tests.mystic_light.api.conftest import wait_for


def test_apply_with_params_202_and_applied(client, fake_backend):
    r = client.post("/mystic-light/apply", json={"areas": [
        {"type": "MSI_VGA", "index": 0, "mode": "Wave", "params": {"direction": 1}}]})
    assert r.status_code == 202

    def applied():
        c = [x for x in fake_backend.calls if x[0] == "apply_bulk"]
        return c and c[-1][2].get("VGA DIRECTION") == "1"
    assert wait_for(applied)


def test_style_with_params_202(client, fake_backend):
    r = client.post("/mystic-light/style", json={
        "type": "MSI_VGA", "index": 0, "style": "Wave", "params": {"direction": 0}})
    assert r.status_code == 202

    def applied():
        c = [x for x in fake_backend.calls if x[0] == "apply_bulk"]
        return c and c[-1][2].get("VGA DIRECTION") == "0"
    assert wait_for(applied)


def test_style_bad_param_422(client):
    r = client.post("/mystic-light/style", json={
        "type": "MSI_VGA", "index": 0, "style": "Wave", "params": {"direction": 9}})
    assert r.status_code == 422


def test_apply_bad_param_422(client):
    r = client.post("/mystic-light/apply", json={"areas": [
        {"type": "MSI_VGA", "index": 0, "mode": "Wave", "params": {"direction": 9}}]})
    assert r.status_code == 422
    assert r.json()["failures"][0]["code"] == "PARAM_INVALID"


def test_devices_exposes_param_discovery(client):
    body = client.get("/mystic-light/devices").json()
    gpu = next(a for a in body["areas"] if a["type"] == "MSI_VGA")
    assert "Wave" in gpu["params_by_mode"]
    assert "current_params" in gpu
