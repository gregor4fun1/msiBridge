"""Shared pytest fixtures for msiBridge tests."""
import pytest

from tests.fakes.mlapi_dll import AreaSpec, FakeMlapiDll


@pytest.fixture
def fake_device_inventory() -> list[AreaSpec]:
    return [
        AreaSpec(
            type="MSI_MB", led_count=2, device_name="MSI MEG X670E",
            areas=[
                {"name": "JRGB1",
                 "styles": ["No animation", "Static", "Breathing", "Rainbow", "Direct All Sync"],
                 "leds": ["JRGB1", "JRAINBOW1_1", "JRAINBOW1_2"],
                 "max_bright": 10, "max_speed": 5},
                {"name": "JCORSAIR1",
                 "styles": ["Static", "Direct Lighting Control"],
                 "leds": ["JCORSAIR1"],
                 "max_bright": 0, "max_speed": 0},
            ],
        ),
    ]


@pytest.fixture
def fake_dll(fake_device_inventory) -> FakeMlapiDll:
    return FakeMlapiDll(fake_device_inventory)
