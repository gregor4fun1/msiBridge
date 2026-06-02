from msi_bridge.sdk.style_picker import (
    LedArea,
    PER_LED_PREFERENCE,
    STATIC_PREFERENCE,
    pick_style,
)


def test_static_preference_order():
    assert STATIC_PREFERENCE == ["No animation", "Static", "NoAnimation"]


def test_per_led_preference_order():
    assert PER_LED_PREFERENCE == ["Direct All Sync", "Direct Lighting Control"]


def test_pick_returns_first_match():
    assert pick_style(["Breathing", "Static", "No animation"], STATIC_PREFERENCE) == "No animation"
    assert pick_style(["Breathing", "Static"], STATIC_PREFERENCE) == "Static"
    assert pick_style(["Breathing"], STATIC_PREFERENCE) is None


def test_per_led_pick():
    assert pick_style(["Direct All Sync"], PER_LED_PREFERENCE) == "Direct All Sync"
    assert pick_style(["Direct Lighting Control"], PER_LED_PREFERENCE) == "Direct Lighting Control"


def test_led_area_is_hashable_via_key_only():
    a = LedArea(
        type="MSI_MB", index=0, display_name="JRGB1", device_name="MB",
        supported_styles=["No animation"], led_names=["JRGB1"],
        max_bright=10, max_speed=5,
        static_style="No animation", per_led_style=None,
    )
    assert a.key == ("MSI_MB", 0)
