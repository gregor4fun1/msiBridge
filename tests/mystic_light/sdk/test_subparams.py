import pytest

from msi_bridge.mystic_light.sdk import subparams as sp
from tests.mystic_light.sdk.fake_backend import rig_specs

SPECS = {s.display_name if s.device_class[0] == "M" else s.device_class: s
         for s in rig_specs()}
GPU = next(s for s in rig_specs() if s.device_class.startswith("V"))
RAM = next(s for s in rig_specs() if s.device_class.startswith("T"))


def test_direction_gpu_encode_decode():
    # GPU Wave (0x42) accepts direction; value 0/1 -> "VGA DIRECTION".
    enc = sp.encode_params(GPU, 0x42, {"direction": 1})
    assert enc == {"VGA DIRECTION": "1"}
    assert sp.decode_params(GPU, {"VGA DIRECTION": "1"}.get)["direction"] == 1


def test_direction_ram_offset():
    # RAM Rainbow (0x43): API 0/1 -> raw idx+2 = 2/3.
    enc = sp.encode_params(RAM, 0x43, {"direction": 1})
    assert enc == {"CORSAIR DRAM DIRECTION": "3"}
    assert sp.decode_params(RAM, {"CORSAIR DRAM DIRECTION": "3"}.get)["direction"] == 1


def test_direction_rejected_in_wrong_mode():
    with pytest.raises(sp.ParamError):
        sp.encode_params(GPU, 0x13, {"direction": 1})   # Disable, no direction


def test_direction_value_validated():
    with pytest.raises(sp.ParamError):
        sp.encode_params(GPU, 0x42, {"direction": 2})   # out of {0,1}


def test_unknown_param_rejected():
    with pytest.raises(sp.ParamError):
        sp.encode_params(GPU, 0x42, {"nope": 1})


JARGB = next(s for s in rig_specs()
             if s.device_class.startswith("M") and s.display_name == "JARGB_V2_2")
PCH = next(s for s in rig_specs()
           if s.device_class.startswith("M") and s.display_name == "PCH")


def test_cycle_number_jargb_only():
    enc = sp.encode_params(JARGB, 0x43, {"cycle_number": 30})   # Rainbow
    assert enc == {"JRAINBOW2_CycleNumber": "30", "CycleNumber": "*30"}
    # PCH (not a JARGB strip) does not accept cycle_number
    with pytest.raises(sp.ParamError):
        sp.encode_params(PCH, 0x43, {"cycle_number": 30})
    # not in Off/Static
    with pytest.raises(sp.ParamError):
        sp.encode_params(JARGB, 0x13, {"cycle_number": 30})


def test_cycle_number_decode_and_range():
    assert sp.decode_params(JARGB, {"JRAINBOW2_CycleNumber": "42"}.get)["cycle_number"] == 42
    with pytest.raises(sp.ParamError):
        sp.encode_params(JARGB, 0x43, {"cycle_number": 0})       # min 1


def test_palette_mb_flame():
    pal = [[255, 0, 0], [0, 255, 0]]
    enc = sp.encode_params(PCH, 0x2C, {"palette": pal})          # Flame
    expect = "255,0,0,0,255,0" + ",0,0,0" * 10
    assert enc == {"MultiColorsM": expect, "MultiColorsM_Flame": expect}
    got = sp.decode_params(PCH, {"MultiColorsM": expect}.get)["palette"]
    assert got[:2] == [[255, 0, 0], [0, 255, 0]]


def test_palette_gpu_colorcycle():
    enc = sp.encode_params(GPU, 0x70, {"palette": [[1, 2, 3]]})  # ColorCycle
    assert enc == {"MultiColors0": "1,2,3" + ",0,0,0" * 11}


def test_palette_validated():
    with pytest.raises(sp.ParamError):
        sp.encode_params(PCH, 0x2C, {"palette": [[256, 0, 0]]})  # out of range
    with pytest.raises(sp.ParamError):
        sp.encode_params(PCH, 0x2C, {"palette": [[0, 0, 0]] * 13})  # > 12


def test_cpu_temp_encode_decode():
    val = {"colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255]],
           "thresholds": [50, 70, 90]}
    enc = sp.encode_params(PCH, 0x46, {"cpu_temp": val})
    assert enc == {"MultiColorsMB_CPUTemp": "255,0,0,0,255,0,0,0,255",
                   "MB_CPUTemp0": "50", "MB_CPUTemp1": "70", "MB_CPUTemp2": "90"}
    read = {"MultiColorsMB_CPUTemp": "255,0,0,0,255,0,0,0,255",
            "MB_CPUTemp0": "50", "MB_CPUTemp1": "70", "MB_CPUTemp2": "90"}.get
    got = sp.decode_params(PCH, read)["cpu_temp"]
    assert got == val


def test_cpu_temp_validated():
    with pytest.raises(sp.ParamError):
        sp.encode_params(PCH, 0x46, {"cpu_temp": {"colors": [[0, 0, 0]],
                                                  "thresholds": [1, 2, 3]}})  # need 3 colours


def test_disable_zones_encode_decode():
    enc = sp.encode_params(GPU, 0x13, {"disable_zones": {"front": True, "side": False}})
    assert enc == {"0VGA_DISABLE_COMMAND": "0,1,0"}      # side,front,back
    got = sp.decode_params(GPU, {"0VGA_DISABLE_COMMAND": "0,1,0"}.get)["disable_zones"]
    assert got == {"side": False, "front": True}


def test_disable_zones_gpu_all_modes():
    # accepted in any GPU mode (written every apply)
    assert "disable_zones" in sp.descriptors_for(GPU, 0x42)
    assert "disable_zones" in sp.descriptors_for(GPU, 0x15)


def test_descriptor_defaults_in_shape():
    # MSI factory defaults, extracted from the decomp (see rig-subparams notes).
    assert sp.DIRECTION.shape()["default"] == 0
    assert sp.CYCLE_NUMBER.shape()["default"] == 100
    assert sp.CPU_TEMP.shape()["default"] == {
        "colors": [[0, 255, 0], [0, 0, 255], [255, 0, 0]],   # green/blue/red
        "thresholds": [50, 70, 90]}
    assert sp.DISABLE_ZONES.shape()["default"] == {"front": True, "side": True}
    assert sp.PALETTE.shape()["default"] == [[255, 0, 0]] * 12   # all red
    # defaults are themselves valid inputs
    sp.CPU_TEMP.validate(sp.CPU_TEMP.shape()["default"])
    sp.PALETTE.validate(sp.PALETTE.shape()["default"])
    sp.DISABLE_ZONES.validate(sp.DISABLE_ZONES.shape()["default"])


def test_params_by_mode_carries_defaults():
    pbm = sp.params_by_mode(GPU)
    wave = {p["name"]: p for p in pbm["Wave"]}
    assert wave["direction"]["default"] == 0
