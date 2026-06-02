from pathlib import Path

from msi_bridge.config import Settings


def test_defaults_resolve_dll_path_to_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.host == "127.0.0.1"
    assert s.port == 8765
    assert s.log_level == "INFO"
    assert s.cors_origins is None
    assert s.dll_path == (tmp_path / "sdk" / "MysticLight_SDK_x64.dll").resolve()


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MSI_BRIDGE_HOST", "0.0.0.0")
    monkeypatch.setenv("MSI_BRIDGE_PORT", "9000")
    monkeypatch.setenv("MSI_BRIDGE_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("MSI_BRIDGE_CORS_ORIGINS", "http://a,http://b")
    s = Settings()
    assert s.host == "0.0.0.0"
    assert s.port == 9000
    assert s.log_level == "DEBUG"
    assert s.cors_origins == ["http://a", "http://b"]
