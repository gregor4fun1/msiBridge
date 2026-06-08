def test_main_launches_app_object_with_log_config_none(monkeypatch, tmp_path):
    import uvicorn

    import msi_bridge.config as config

    # main() reads the module-level settings singleton via
    # `from msi_bridge.config import settings`, which is instantiated at import
    # time and picks up the project's local .env (MSI_BRIDGE_HOST=0.0.0.0).
    # chdir to a temp dir so a fresh Settings() resolves the source defaults,
    # then patch the singleton main() consumes. See tests/unit/test_config.py
    # for the same .env-isolation convention.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "settings", config.Settings())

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
