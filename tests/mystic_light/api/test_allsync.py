def test_get_allsync_initial_empty(client):
    r = client.get("/mystic-light/allsync")
    assert r.status_code == 200
    assert r.json() == {"devices": [], "mode": None, "params": None}


def test_post_allsync_sets_state(client):
    # set_allsync runs directly (not via the pacer), so the state is visible
    # immediately after the 202.
    r = client.post("/mystic-light/allsync", json={
        "devices": ["MSI_MB", "MSI_DRAM"], "mode": "Breath",
        "params": {"color": [255, 0, 255]}})
    assert r.status_code == 202
    state = client.get("/mystic-light/allsync").json()
    assert state["mode"] == "Breath"
    assert set(state["devices"]) == {"MSI_MB", "MSI_DRAM"}


def test_post_allsync_unknown_mode_422(client):
    r = client.post("/mystic-light/allsync", json={
        "devices": ["MSI_MB"], "mode": "Nope", "params": {}})
    assert r.status_code == 422


def test_delete_allsync(client):
    client.post("/mystic-light/allsync", json={"devices": ["MSI_MB"], "mode": "Steady",
                                      "params": {"color": [1, 2, 3]}})
    r = client.delete("/mystic-light/allsync")
    assert r.status_code == 202
