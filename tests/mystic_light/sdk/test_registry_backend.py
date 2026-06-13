import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError
from msi_bridge.mystic_light.sdk import support_db as db
from msi_bridge.mystic_light.sdk.registry_backend import AreaWrite, RegistryBackend
from tests.mystic_light.sdk.fake_registry import FakeRegistry

BLOB = (
    "M01,MS-7D93_1,PCH,T,7,255,0,255,F,2,5"
    "|M01,MS-7D93_1,Audio Line,T,7,0,0,186,F,2,5"
    "|V01,0,10DE278251321462,NVIDIA GeForce RTX 4070 Ti,F,12,255,0,0,F,2,4"
    "|T01,CORSAIR VENGEANCE RGB PRO,CORSAIR VENGEANCE RGB PRO,F,1,255,0,0,F,2,0"
)

SUPPORT = "\r\n".join([
    "[SyncData]",
    "M01|MS-7D93_1|MS-7D93_1|"
    "PCH,54,64,13432C44411B1C154546A5A6A793949596C1C2C3C4C8222E,9,F,FF0000,3+2,5+4,+x"
    "|Audio Line,0B,64,13432C44411B1C154546A5A6A793949596C1C2C3C4C8222E,9,F,FF0000,3+2,5+4,+x",
    "V01|10DE278251321462|10DE278251321462|RX TRIO,71,50,1342617063644562601B1C1E15,1,RGB,3+2,5+4,+y",
    "T01|CORSAIR VENGEANCE RGB PRO|CORSAIR VENGEANCE RGB PRO|CORSAIR VENGEANCE RGB PRO,13151B71437742C8,1,FF0000,3+2,0+0,+z",
])


def make_backend(reg, **kw):
    sdb = db.SupportDb.from_text(SUPPORT)
    return RegistryBackend(env=reg, support_db=sdb, sleep=lambda s: None,
                           backoff=(0, 0, 0), wait_timeout_s=0, **kw)


def test_initialize_builds_area_inventory():
    reg = FakeRegistry(setting_data=BLOB)
    be = make_backend(reg)
    be.initialize()
    assert be.initialized
    keys = [(a.type, a.index) for a in be.discovered_areas]
    assert keys == [("MSI_MB", 0), ("MSI_MB", 1), ("MSI_VGA", 0), ("MSI_DRAM", 0)]
    pch = be.discovered_areas[0]
    assert pch.display_name == "PCH"
    assert pch.static_mode_index == 7


def test_initialize_degrades_when_services_down():
    reg = FakeRegistry(setting_data=BLOB, services_up=False)
    be = make_backend(reg)
    be.initialize()
    assert not be.initialized
    assert be.degraded
    assert "MSI" in (be.init_error or "")


def test_wait_loop_retries_then_succeeds():
    reg = FakeRegistry(setting_data=BLOB, services_up=False)
    calls = {"n": 0}

    def fake_sleep(_):
        calls["n"] += 1
        if calls["n"] == 2:
            reg.set_services_up(True)   # services come up on the 2nd backoff

    sdb = db.SupportDb.from_text(SUPPORT)
    be = RegistryBackend(env=reg, support_db=sdb, sleep=fake_sleep,
                         backoff=(0, 0, 0, 0), wait_timeout_s=99)
    be.initialize()
    assert be.initialized


def test_set_area_patches_rgb_and_triggers_once():
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ledkeeper_ack(after_reads=1)
    be = make_backend(reg)
    be.initialize()
    pch = be.discovered_areas[0]
    be.set_area(pch, mode_index=7, r=0, g=255, b=0)
    assert "M01,MS-7D93_1,PCH,T,7,0,255,0,F,2,5" in reg._values["SettingData"]
    assert reg.count("set", "ML_UI_Apply") == 1
    assert reg.count("set", "SettingData") == 1


def test_all_sync_no_longer_uses_currentpartpage(monkeypatch):
    # CurrentPartPage is UI-only; per-area control no longer keys off it.
    # With nothing in AllSyncChan, a write proceeds even if CurrentPartPage=="ALL".
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_external_write("CurrentPartPage", "ALL")
    reg.simulate_ledkeeper_ack(after_reads=1)
    be = make_backend(reg)
    be.initialize()
    be.set_area(be.discovered_areas[0], mode_index=7, r=0, g=255, b=0)
    assert "PCH,T,7,0,255,0" in reg._values["SettingData"]


def test_identical_write_is_a_noop_without_trigger():
    # Re-applying the exact current state must NOT fire a trigger: LEDKeeper2
    # ignores an unchanged SettingData and never resets ML_UI_Apply, which
    # otherwise hangs (the real cause of "send the same colour twice -> -2").
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_no_ack()                     # any fired trigger would time out
    be = make_backend(reg, ack_timeout_s=0.05)
    be.initialize()
    pch = be.discovered_areas[0]              # BLOB has PCH mode=7 rgb=255,0,255
    be.set_area(pch, mode_index=7, r=255, g=0, b=255)   # identical -> no-op, no raise
    assert reg.count("set", "SettingData") == 0
    assert reg.count("set", "ML_UI_Apply") == 0


def test_trigger_reasserted_until_acked():
    # A trigger fired while MSI Center is mid-sync (SyncMode=3) can be missed
    # and never re-read after the sync completes. The backend must re-assert
    # ML_UI_Apply until LEDKeeper2 picks it up — without rewriting SettingData.
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ack_after_n_triggers(2)   # first trigger ignored; ack on the 2nd
    be = make_backend(reg, ack_timeout_s=1.0)
    be.initialize()
    be.set_area(be.discovered_areas[0], mode_index=7, r=1, g=1, b=1)  # must NOT time out
    assert reg.count("set", "ML_UI_Apply") >= 2     # re-asserted
    assert reg.count("set", "SettingData") == 1     # SettingData written exactly once
    assert reg._values["ML_UI_Apply"] == "False"    # finally acknowledged


def test_set_area_gpu_uses_12_field_offsets():
    # Regression: writing GPU RGB must not clobber the mode int (field 5).
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ledkeeper_ack()
    be = make_backend(reg)
    be.initialize()
    gpu = next(a for a in be.discovered_areas if a.type == "MSI_VGA")
    be.set_area(gpu, r=128, g=0, b=255)
    entry = [e for e in reg._values["SettingData"].split("|") if e.startswith("V01")][0]
    f = entry.split(",")
    assert f[5] == "12"                 # mode int preserved
    assert (f[6], f[7], f[8]) == ("128", "0", "255")


def test_apply_bulk_one_read_one_write_one_trigger():
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ledkeeper_ack()
    be = make_backend(reg)
    be.initialize()
    areas = be.discovered_areas
    reg.call_log.clear()
    be.apply_bulk([
        AreaWrite(areas[0], mode_index=7, r=1, g=2, b=3),
        AreaWrite(areas[1], mode_index=7, r=4, g=5, b=6),
        AreaWrite(areas[2], r=7, g=8, b=9),
    ])
    assert reg.count("set", "SettingData") == 1
    assert reg.count("set", "ML_UI_Apply") == 1
    blob = reg._values["SettingData"]
    assert "M01,MS-7D93_1,PCH,T,7,1,2,3,F,2,5" in blob
    assert "M01,MS-7D93_1,Audio Line,T,7,4,5,6,F,2,5" in blob


def test_write_denied_gives_clear_admin_hint():
    # A non-elevated HKLM write raises PermissionError; the backend must turn
    # that into a clear "run as administrator" message, not a raw OSError.
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_write_denied()
    be = make_backend(reg)
    be.initialize()
    with pytest.raises(MLAPIStatusError) as ei:
        be.set_area(be.discovered_areas[0], mode_index=7, r=1, g=1, b=1)
    assert "administrator" in ei.value.message.lower()


def test_ack_timeout_raises_mlapi_timeout():
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_no_ack()
    be = make_backend(reg, ack_timeout_s=0.05)
    be.initialize()
    with pytest.raises(MLAPIStatusError) as ei:
        be.set_area(be.discovered_areas[0], r=1, g=1, b=1)
    assert ei.value.code == -2          # MLAPI_TIMEOUT


def test_live_snapshot_reflects_external_write():
    reg = FakeRegistry(setting_data=BLOB)
    be = make_backend(reg)
    be.initialize()
    # MSI Center changes PCH to blue behind our back.
    reg.simulate_external_write(
        "SettingData",
        reg._values["SettingData"].replace(
            "M01,MS-7D93_1,PCH,T,7,255,0,255", "M01,MS-7D93_1,PCH,T,7,0,0,255"),
    )
    snap = {(a.type, a.index): a for a in be.live_state_snapshot()}
    pch = snap[("MSI_MB", 0)]
    assert (pch.r, pch.g, pch.b) == (0, 0, 255)


def test_apply_bulk_writes_extra_and_one_trigger():
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ledkeeper_ack()
    be = make_backend(reg)
    be.initialize()
    spec = be.discovered_areas[0]
    be.apply_bulk([AreaWrite(spec, mode_index=1)], extra={"VGA DIRECTION": "1"})
    assert reg._values["VGA DIRECTION"] == "1"
    assert reg.count("set", "ML_UI_Apply") == 1        # exactly one trigger


def test_apply_bulk_param_only_triggers_despite_unchanged_settingdata():
    reg = FakeRegistry(setting_data=BLOB)
    reg.simulate_ledkeeper_ack()
    be = make_backend(reg)
    be.initialize()
    spec = be.discovered_areas[0]
    be.apply_bulk([AreaWrite(spec)], extra={"MultiColorsM": "1,2,3"})
    assert reg._values["MultiColorsM"] == "1,2,3"
    assert reg.count("set", "ML_UI_Apply") == 1


def test_apply_bulk_true_noop_when_nothing_changed():
    reg = FakeRegistry(setting_data=BLOB)
    be = make_backend(reg)
    be.initialize()
    spec = be.discovered_areas[0]
    be.apply_bulk([AreaWrite(spec)], extra=None)
    assert reg.count("set", "ML_UI_Apply") == 0        # no-op


def test_service_and_process_checks_suppress_console_window(monkeypatch):
    # Frozen windowed exe: sc/tasklist children must not flash a console window.
    import msi_bridge.mystic_light.sdk.registry_backend as rb

    seen = []

    class _R:
        stdout = "RUNNING"

    def fake_run(*args, **kwargs):
        seen.append(kwargs.get("creationflags"))
        return _R()

    monkeypatch.setattr(rb.subprocess, "run", fake_run)
    env = rb.WinRegEnvironment()
    env._service_running("X")
    env._process_alive("Y.exe")
    assert seen == [rb._NO_WINDOW, rb._NO_WINDOW]
