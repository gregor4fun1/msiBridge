def test_devices_returns_inventory(client):
    r = client.get("/devices")
    assert r.status_code == 200
    body = r.json()
    assert body["initialized"] is True
    assert body["init_error"] is None
    # MS-7D93 has 5 UI areas
    assert len(body["areas"]) == 5
    a0 = body["areas"][0]
    assert a0["type"] == "MSI_MB"
    assert a0["index"] == 0
    assert a0["display_name"] == "PCH"
    assert a0["device_name"] == "MSI MS-7D93"
    assert a0["static_style"] == "NoAnimation"
    assert a0["per_led_style"] is None
    assert a0["led_names"] == []
    assert a0["max_bright"] == 10
    assert a0["max_speed"] == 2


def test_devices_call_does_not_invoke_sdk_after_init(client, fake_backend):
    fake_backend.calls.clear()
    client.get("/devices")
    # Inventory is cached — no SDK calls
    assert fake_backend.calls == []
