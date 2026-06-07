from msi_bridge.sdk import allsync as a
from msi_bridge.sdk import settingdata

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
