import pytest

from msi_bridge.mystic_light.sdk import allsync as a
from msi_bridge.mystic_light.sdk import settingdata

RIG_CHAN = ("Style_Button_MB|MS-7D93_1|0|5,"
            "Style_Button_VGA|10DE278251321462|5|1,"
            "Style_Button_DRAM|CORSAIR VENGEANCE RGB PRO|6|1,"
            "Style_Button_ABLdevice|ABLdevice|0|1,")


def test_parse_and_render_chan_roundtrip():
    segs = a.parse_chan(RIG_CHAN)
    assert [s.key for s in segs] == [
        "MS-7D93_1", "10DE278251321462", "CORSAIR VENGEANCE RGB PRO", "ABLdevice"]
    assert segs[0].start == 0 and segs[0].count == 5
    assert a.render_chan(segs) == RIG_CHAN


def test_synced_keys_excludes_abldevice():
    assert a.synced_keys(RIG_CHAN) == {
        "MS-7D93_1", "10DE278251321462", "CORSAIR VENGEANCE RGB PRO"}
    assert a.synced_keys("Style_Button_ABLdevice|ABLdevice|0|1,") == set()


def test_remove_keys_keeps_abldevice():
    segs = a.remove_keys(a.parse_chan(RIG_CHAN), {"10DE278251321462"})
    assert [s.key for s in segs] == [
        "MS-7D93_1", "CORSAIR VENGEANCE RGB PRO", "ABLdevice"]


def test_modes_table():
    assert a.MODE_BY_NAME["Steady"].index == 2
    assert a.MODE_BY_NAME["Steady"].section == "list_NoAnimation"
    assert a.MODE_BY_NAME["Steady"].param == "color"
    assert a.MODE_BY_NAME["CPUTemp"].param == "cpu_temp"
    assert a.MODE_BY_NAME["Music"].param == "music"
    assert a.MODE_BY_NAME["Wave"].param is None
    assert "MLG" not in a.MODE_BY_NAME


def test_device_key_for_entry():
    entries = settingdata.parse(
        "M01,MS-7D93_1,PCH,T,7,255,0,255,F,2,5"
        "|V01,0,10DE278251321462,RTX,F,12,255,0,0,F,2,4"
        "|T01,CORSAIR,CORSAIR,F,1,255,0,0,F,2,0")
    assert a.device_key_for_entry(entries[0]) == "MS-7D93_1"   # M -> field[1]
    assert a.device_key_for_entry(entries[1]) == "10DE278251321462"  # V -> match_key
    assert a.device_key_for_entry(entries[2]) == "CORSAIR"     # T -> match_key


RIG_BLOB = (
    "M01,MS-7D93_1,PCH,T,7,255,0,255,F,2,5"
    "|M01,MS-7D93_1,Audio Line,T,7,0,0,186,F,2,5"
    "|M01,MS-7D93_1,JRGB1,T,7,255,0,0,F,2,5"
    "|M01,MS-7D93_1,JARGB_V2_1,T,7,255,0,0,F,2,5"
    "|M01,MS-7D93_1,JARGB_V2_2,T,7,255,0,0,F,2,5"
    "|V01,0,10DE278251321462,NVIDIA GeForce RTX 4070 Ti,F,12,255,0,0,F,2,4"
    "|T01,CORSAIR VENGEANCE RGB PRO,CORSAIR VENGEANCE RGB PRO,F,1,255,0,0,F,2,0")


def test_build_sync_devices_groups_and_indexes():
    devs = a.build_sync_devices(settingdata.parse(RIG_BLOB))
    assert [(d.type, d.key, d.start, d.count) for d in devs] == [
        ("MSI_MB", "MS-7D93_1", 0, 5),
        ("MSI_VGA", "10DE278251321462", 5, 1),
        ("MSI_DRAM", "CORSAIR VENGEANCE RGB PRO", 6, 1)]
    assert devs[1].gpu_index == 0


def test_segment_for_and_render():
    devs = a.build_sync_devices(settingdata.parse(RIG_BLOB))
    assert a.segment_for(devs[0]).render() == "Style_Button_MB|MS-7D93_1|0|5"
    assert a.segment_for(devs[1]).render() == "Style_Button_VGA|10DE278251321462|5|1"


def test_ml3_token():
    devs = a.build_sync_devices(settingdata.parse(RIG_BLOB))
    assert a.ml3_token(devs[0]) == "MS-7D93_1"              # MB bare
    assert a.ml3_token(devs[1]) == "10DE278251321462|0"     # VGA key|gpu_index
    assert a.ml3_token(devs[2]) == "CORSAIR VENGEANCE RGB PRO"


def test_sync_status_matches_rig_capture():
    devs = a.build_sync_devices(settingdata.parse(RIG_BLOB))
    assert a.sync_status(devs) == "0,1,2,3,4,5,6|M0110,V0115,T0116"


def test_build_chan_for_devices_appends_abl():
    devs = a.build_sync_devices(settingdata.parse(RIG_BLOB))
    chan = a.build_chan(devs[:1])   # only MB synced
    assert chan == "Style_Button_MB|MS-7D93_1|0|5,Style_Button_ABLdevice|ABLdevice|0|1,"


def test_params_for_gating():
    assert a.params_for("Steady") == "color"
    assert a.params_for("CPUTemp") == "cpu_temp"
    assert a.params_for("Music") == "music"
    assert a.params_for("Off") is None


def test_color_encode_decode():
    ml3_rgb, regs = a.encode_param("color", [10, 20, 30])
    assert ml3_rgb == (10, 20, 30)
    assert regs == {"CurrentAllSyncR": "10", "CurrentAllSyncG": "20",
                    "CurrentAllSyncB": "30"}
    assert a.decode_param("color", (10, 20, 30), {}.get) == [10, 20, 30]
    with pytest.raises(a.AllSyncParamError):
        a.encode_param("color", [256, 0, 0])


def test_cpu_temp_encode_decode():
    val = {"colors": [[0, 255, 0], [0, 0, 255], [255, 0, 0]],
           "thresholds": [50, 70, 90]}
    ml3_rgb, regs = a.encode_param("cpu_temp", val)
    assert ml3_rgb is None
    assert regs == {"MultiColorsAllsync_CPUTemp": "0,255,0,0,0,255,255,0,0,",
                    "Allsync_CPUTemp0": "50", "Allsync_CPUTemp1": "70",
                    "Allsync_CPUTemp2": "90"}
    read = regs.get
    assert a.decode_param("cpu_temp", None, read) == val


def test_music_encode_decode():
    val = {"rainbow": False,
           "colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]],
           "toggles": [True, True, True, False]}
    ml3_rgb, regs = a.encode_param("music", val)
    assert ml3_rgb is None
    assert regs["Allsync_MusicRainbow"] == "False"
    assert regs["Allsync_MultiColors"] == "255,0,0,0,255,0,0,0,255,255,255,255,"
    assert regs["AllSync_MusicToggles"] == "True,True,True,False,"
    assert a.decode_param("music", None, regs.get) == val


def test_param_defaults():
    assert a.param_default("color") == [255, 0, 0]
    assert a.param_default("cpu_temp") == {
        "colors": [[0, 255, 0], [0, 0, 255], [255, 0, 0]],
        "thresholds": [50, 70, 90]}
    assert a.param_default("music") == {
        "rainbow": True,
        "colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]],
        "toggles": [True, True, True, True]}
