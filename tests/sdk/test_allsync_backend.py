import pytest

from tests.sdk.fake_registry import FakeRegistry
from tests.sdk.fake_ml3cfg import FakeMl3Cfg
from tests.sdk.test_registry_backend import BLOB, SUPPORT
from msi_bridge.sdk import support_db as db
from msi_bridge.sdk.registry_backend import RegistryBackend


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
