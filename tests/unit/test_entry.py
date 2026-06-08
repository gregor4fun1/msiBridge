def test_main_launches_app_object_with_log_config_none(monkeypatch):
    import uvicorn
    captured = {}

    def fake_run(app, **kw):
        captured["app"] = app
        captured["kw"] = kw

    monkeypatch.setattr(uvicorn, "run", fake_run)
    from msi_bridge import __main__ as entry
    from msi_bridge.main import app as real_app

    entry.main()
    assert captured["app"] is real_app
    assert captured["kw"]["log_config"] is None
    assert captured["kw"]["host"] == "127.0.0.1"
    assert captured["kw"]["port"] == 8765
