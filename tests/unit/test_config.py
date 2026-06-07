
from msi_bridge.config import Settings


def test_defaults(tmp_path, monkeypatch):
    # chdir to a temp directory so pydantic-settings does not pick up the
    # project's .env file (which sets MSI_BRIDGE_HOST=0.0.0.0, etc.)
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.host == "127.0.0.1"
    assert s.port == 8765
    assert s.log_level == "DEBUG"
    assert s.cors_origins is None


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


def test_msi_settings_defaults(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.msi_wait_timeout_s == 120.0
    assert s.msi_dat_path is None


def test_msi_settings_env_override(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MSI_BRIDGE_MSI_WAIT_TIMEOUT_S", "5")
    monkeypatch.setenv("MSI_BRIDGE_MSI_DAT_PATH", r"C:\tmp\x.dat")
    s = Settings()
    assert s.msi_wait_timeout_s == 5.0
    assert s.msi_dat_path == r"C:\tmp\x.dat"


def test_pacing_settings_defaults(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.msi_sync_timeout_s == 4.0
    assert s.pacer_poll_interval_s == 0.05


def test_pacing_settings_env_override(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MSI_BRIDGE_MSI_SYNC_TIMEOUT_S", "3")
    monkeypatch.setenv("MSI_BRIDGE_PACER_POLL_INTERVAL_S", "0.1")
    s = Settings()
    assert s.msi_sync_timeout_s == 3.0
    assert s.pacer_poll_interval_s == 0.1
