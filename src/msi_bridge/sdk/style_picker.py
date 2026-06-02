"""Per-area style picking + the LedArea inventory dataclass."""
from __future__ import annotations

from dataclasses import dataclass

STATIC_PREFERENCE: list[str] = ["No animation", "Static", "NoAnimation"]
PER_LED_PREFERENCE: list[str] = ["Direct All Sync", "Direct Lighting Control"]


def pick_style(supported: list[str], preference: list[str]) -> str | None:
    """Return the first style in `preference` that appears in `supported`."""
    for p in preference:
        if p in supported:
            return p
    return None


@dataclass(frozen=True)
class LedArea:
    type: str
    index: int
    display_name: str
    device_name: str
    supported_styles: list[str]
    led_names: list[str]
    max_bright: int
    max_speed: int
    static_style: str | None
    per_led_style: str | None

    @property
    def key(self) -> tuple[str, int]:
        return (self.type, self.index)
