def test_devices_returns_inventory(client):
    r = client.get("/devices")
    assert r.status_code == 200
    body = r.json()
    assert body["initialized"] is True
    assert body["init_error"] is None
    assert len(body["areas"]) == 2
    a0 = body["areas"][0]
    assert a0["type"] == "MSI_MB"
    assert a0["index"] == 0
    assert a0["display_name"] == "JRGB1"
    assert a0["static_style"] == "No animation"
    assert a0["per_led_style"] == "Direct All Sync"
    assert a0["led_names"] == ["JRGB1", "JRAINBOW1_1", "JRAINBOW1_2"]
    assert a0["max_bright"] == 10 and a0["max_speed"] == 5


def test_devices_call_does_not_invoke_sdk_after_init(client, fake_dll):
    fake_dll.calls.clear()
    client.get("/devices")
    # Inventory is cached — no SDK calls
    assert fake_dll.calls == []
