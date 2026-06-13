import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError
from tests.mystic_light.sdk.fake_registry import FakeRegistry
from tests.mystic_light.sdk.fake_ml3cfg import FakeMl3Cfg
from tests.mystic_light.sdk.test_registry_backend import BLOB, SUPPORT
from msi_bridge.mystic_light.sdk import support_db as db
from msi_bridge.mystic_light.sdk.registry_backend import RegistryBackend


def make_backend(reg, ml3, **kw):
    sdb = db.SupportDb.from_text(SUPPORT)
    return RegistryBackend(env=reg, support_db=sdb, ml3cfg=ml3,
                           sleep=lambda s: None, backoff=(0, 0, 0),
                           wait_timeout_s=0, **kw)


def _ready():
    reg = FakeRegistry(setting_data=BLOB)
    ml3 = FakeMl3Cfg()
    be = make_backend(reg, ml3)
    be.initialize()
    return reg, ml3, be


def test_set_allsync_writes_chan_syncmode_status_ml3_and_pokes():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB", "MSI_DRAM"], "Breath", {"color": [255, 0, 255]})
    chan = reg._values["AllSyncChan"]
    assert "Style_Button_MB|MS-7D93_1|0|2" in chan      # BLOB MB has 2 areas
    assert "Style_Button_DRAM|CORSAIR VENGEANCE RGB PRO|3|1" in chan
    assert "Style_Button_VGA" not in chan               # GPU not selected
    assert "ABLdevice" in chan
    assert reg._values["SyncMode"] == "1"
    assert "|" in reg._values["SyncStatus"]
    assert ml3.read("list_Breathing", "ListString") == "MS-7D93_1,CORSAIR VENGEANCE RGB PRO"
    assert ml3.read("list_Breathing", "ColorR") == "255"
    assert reg.count("set", "StartAllSync") == 1


def test_set_allsync_music_writes_companions():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB"], "Music", {"music": {
        "rainbow": False,
        "colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]],
        "toggles": [True, True, True, False]}})
    assert reg._values["Allsync_MusicRainbow"] == "False"
    assert reg._values["AllSync_MusicToggles"] == "True,True,True,False,"


def test_set_allsync_unknown_device_raises():
    reg, ml3, be = _ready()
    with pytest.raises(Exception):
        be.set_allsync(["MSI_NOPE"], "Steady", {"color": [1, 2, 3]})


def test_leave_allsync_drops_segment_and_strips_ml3():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB", "MSI_DRAM"], "Steady", {"color": [1, 2, 3]})
    be.leave_allsync("MSI_MB")
    chan = reg._values["AllSyncChan"]
    assert "MS-7D93_1" not in chan
    assert "CORSAIR VENGEANCE RGB PRO" in chan
    assert "MS-7D93_1" not in (ml3.read("list_NoAnimation", "ListString") or "")


def test_disable_allsync_resets():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB"], "Steady", {"color": [1, 2, 3]})
    be.disable_allsync()
    assert reg._values["AllSyncChan"] == "Style_Button_ABLdevice|ABLdevice|0|1,"
    assert reg._values["SyncMode"] == "3"


def test_read_allsync_roundtrip():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB", "MSI_DRAM"], "Breath", {"color": [255, 0, 255]})
    st = be.read_allsync()
    assert set(st["devices"]) == {"MSI_MB", "MSI_DRAM"}
    assert st["mode"] == "Breath"
    assert st["params"] == {"color": [255, 0, 255]}


def test_apply_bulk_auto_frees_synced_target_then_writes():
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB", "MSI_DRAM"], "Steady", {"color": [1, 2, 3]})
    pch = be.discovered_areas[0]                 # MSI_MB[0]
    reg.simulate_ledkeeper_ack(after_reads=1)
    be.set_area(pch, mode_index=7, r=9, g=9, b=9)
    # MB freed from AllSyncChan, DRAM still synced, per-area write applied
    assert "MS-7D93_1" not in reg._values["AllSyncChan"]
    assert "CORSAIR VENGEANCE RGB PRO" in reg._values["AllSyncChan"]
    assert "PCH,T,7,9,9,9" in reg._values["SettingData"]


def test_apply_bulk_409_when_synced_and_auto_free_off():
    reg = FakeRegistry(setting_data=BLOB)
    ml3 = FakeMl3Cfg()
    be = make_backend(reg, ml3, auto_free_allsync=False)
    be.initialize()
    be.set_allsync(["MSI_MB"], "Steady", {"color": [1, 2, 3]})
    with pytest.raises(MLAPIStatusError) as ei:
        be.set_area(be.discovered_areas[0], mode_index=7, r=9, g=9, b=9)
    assert ei.value.code == -103       # MLAPI_NOT_SUPPORTED -> HTTP 409


def test_apply_bulk_unsynced_target_writes_normally():
    reg, ml3, be = _ready()
    reg.simulate_ledkeeper_ack(after_reads=1)
    be.set_area(be.discovered_areas[0], mode_index=7, r=5, g=6, b=7)
    assert "PCH,T,7,5,6,7" in reg._values["SettingData"]


def test_apply_bulk_reread_empty_settingdata_raises_clean():
    # If SettingData momentarily vanishes during the auto-free reload, the
    # re-read must raise a clean MLAPI_TIMEOUT, not an opaque AttributeError.
    reg, ml3, be = _ready()
    be.set_allsync(["MSI_MB"], "Steady", {"color": [1, 2, 3]})
    orig_set = reg.set_value

    def hook(name, value):
        orig_set(name, value)
        if name == "StartAllSync" and value == "1":
            reg._values["SettingData"] = ""   # daemon wiped it mid-reload

    reg.set_value = hook
    reg.simulate_ledkeeper_ack(after_reads=1)
    with pytest.raises(MLAPIStatusError) as ei:
        be.set_area(be.discovered_areas[0], mode_index=7, r=9, g=9, b=9)
    assert ei.value.code == -2          # MLAPI_TIMEOUT, not AttributeError
