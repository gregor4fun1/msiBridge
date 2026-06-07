from msi_bridge.sdk import ml3cfg
from tests.sdk.fake_ml3cfg import FakeMl3Cfg


def test_set_synced_clears_others_and_sets_target():
    cfg = FakeMl3Cfg({
        ("list_NoAnimation", "ListString"): "OLD",
        ("list_Breathing", "ListString"): "OLD",
    })
    ml3cfg.set_synced(cfg, "list_Breathing", ["MS-7D93_1", "CORSAIR"], (255, 0, 255))
    assert cfg.read("list_NoAnimation", "ListString") == ""
    assert cfg.read("list_Breathing", "ListString") == "MS-7D93_1,CORSAIR"
    assert cfg.read("list_Breathing", "ColorR") == "255"
    assert cfg.read("list_Breathing", "ColorB") == "255"


def test_set_synced_steady_mirrors_list_steady():
    cfg = FakeMl3Cfg()
    ml3cfg.set_synced(cfg, "list_NoAnimation", ["MS-7D93_1"], (1, 2, 3))
    assert cfg.read("list_NoAnimation", "ListString") == "MS-7D93_1"
    assert cfg.read("list_Steady", "ListString") == "MS-7D93_1"
    assert cfg.read("list_Steady", "ColorG") == "2"


def test_strip_device_removes_one_token_everywhere():
    cfg = FakeMl3Cfg({
        ("list_NoAnimation", "ListString"): "MS-7D93_1,10DE|0,CORSAIR",
        ("list_Breathing", "ListString"): "",
    })
    ml3cfg.strip_device(cfg, "10DE|0")
    assert cfg.read("list_NoAnimation", "ListString") == "MS-7D93_1,CORSAIR"


def test_read_synced_returns_mode_and_color():
    cfg = FakeMl3Cfg({
        ("list_Breathing", "ListString"): "MS-7D93_1",
        ("list_Breathing", "ColorR"): "255",
        ("list_Breathing", "ColorG"): "0",
        ("list_Breathing", "ColorB"): "255",
    })
    section, rgb = ml3cfg.read_synced(cfg)
    assert section == "list_Breathing"
    assert rgb == (255, 0, 255)


def test_read_synced_none_when_all_empty():
    cfg = FakeMl3Cfg({("list_NoAnimation", "ListString"): ""})
    assert ml3cfg.read_synced(cfg) == (None, None)
