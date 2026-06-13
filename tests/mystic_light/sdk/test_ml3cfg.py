from msi_bridge.mystic_light.sdk import ml3cfg
from tests.mystic_light.sdk.fake_ml3cfg import FakeMl3Cfg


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


def test_clear_all_clears_every_daemon_section():
    # A stale section left non-empty by a previous MSI Center state must be
    # cleared so it cannot override the bridge's chosen mode (the daemon picks
    # the highest-priority non-empty [list_<Mode>]).
    seed = {(s, "ListString"): "STALE" for s in ml3cfg._SECTIONS}
    cfg = FakeMl3Cfg(seed)
    ml3cfg.clear_all(cfg)
    for s in ml3cfg._SECTIONS:
        assert cfg.read(s, "ListString") == ""
    # the daemon-readable animation sections must be in the cleared set
    for s in ("list_Marquee", "list_Movie", "list_Sequence", "list_Lapped",
              "list_CustomSteady"):
        assert s in ml3cfg._SECTIONS


def test_set_synced_clears_stale_foreign_section():
    cfg = FakeMl3Cfg({("list_Marquee", "ListString"): "MS-7D93_1"})
    ml3cfg.set_synced(cfg, "list_Music", ["MS-7D93_1"], None)
    assert cfg.read("list_Marquee", "ListString") == ""    # won't override Music
    assert cfg.read("list_Music", "ListString") == "MS-7D93_1"
