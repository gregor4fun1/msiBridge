"""Parser/builder for MSI Center's SettingData registry string.

Format (verified 2026-06-05; see
docs/superpowers/notes/2026-06-05-msi-center-settingdata-format.md):

    entry|entry|entry      # device entries joined by '|'
    field,field,field      # fields within an entry joined by ','

Per-device-class field layout (CRITICAL -- GPU has an extra index column at
field 1 that shifts everything after it by one; the Phase-1 GPU controller
corruption came from ignoring this):

    Mainboard (M01) / RAM (T01): 11 fields
        0 type  1 id  2 name  3 enabled  4 mode  5 R  6 G  7 B
        8 rgb_mode  9 speed  10 brightness
    GPU (V01): 12 fields
        0 type  1 vga_index  2 pnp_id  3 name  4 enabled  5 mode  6 R  7 G
        8 B  9 rgb_mode  10 speed  11 brightness
"""
from __future__ import annotations

from dataclasses import dataclass

EXPECTED_FIELDS = {"M": 11, "T": 11, "V": 12}


@dataclass
class DeviceEntry:
    fields: list[str]

    @property
    def type_code(self) -> str:
        return self.fields[0]

    @property
    def kind(self) -> str:
        return self.fields[0][0]  # 'M', 'T', or 'V'

    @property
    def match_key(self) -> str:
        """Identity field used to correlate with a support-DB record.

        Mainboard: the UI area name (field 2). GPU: the PNP id (field 2).
        RAM: the id (field 1).
        """
        if self.kind == "T":
            return self.fields[1]
        return self.fields[2]

    @property
    def _off(self) -> tuple[int, int, int, int, int, int, int]:
        # (mode, r, g, b, rgb_mode, speed, brightness)
        if self.kind == "V":
            return (5, 6, 7, 8, 9, 10, 11)
        return (4, 5, 6, 7, 8, 9, 10)

    # ---- getters ----
    @property
    def mode(self) -> int:
        return int(self.fields[self._off[0]])

    @property
    def r(self) -> int:
        return int(self.fields[self._off[1]])

    @property
    def g(self) -> int:
        return int(self.fields[self._off[2]])

    @property
    def b(self) -> int:
        return int(self.fields[self._off[3]])

    @property
    def rgb_mode(self) -> str:
        return self.fields[self._off[4]]

    @property
    def speed(self) -> int:
        return int(self.fields[self._off[5]])

    @property
    def brightness(self) -> int:
        return int(self.fields[self._off[6]])

    # ---- mutators ----
    def set_mode(self, value: int) -> None:
        self.fields[self._off[0]] = str(int(value) & 0xFF)

    def set_rgb(self, r: int, g: int, b: int) -> None:
        _, ri, gi, bi, *_ = self._off
        self.fields[ri] = str(int(r) & 0xFF)
        self.fields[gi] = str(int(g) & 0xFF)
        self.fields[bi] = str(int(b) & 0xFF)

    def set_speed(self, value: int) -> None:
        self.fields[self._off[5]] = str(int(value) & 0xFF)

    def set_brightness(self, value: int) -> None:
        self.fields[self._off[6]] = str(int(value) & 0xFF)

    # ---- validation / render ----
    def validate(self) -> None:
        exp = EXPECTED_FIELDS.get(self.kind)
        if exp is None:
            raise ValueError(f"Unknown device class {self.type_code!r}")
        if len(self.fields) != exp:
            raise ValueError(
                f"{self.type_code} entry has {len(self.fields)} fields, "
                f"expected {exp}: {','.join(self.fields)!r}"
            )

    def render(self) -> str:
        return ",".join(self.fields)


def parse(blob: str) -> list[DeviceEntry]:
    entries = [DeviceEntry(part.split(",")) for part in blob.split("|") if part]
    for entry in entries:
        entry.validate()
    return entries


def build(entries: list[DeviceEntry]) -> str:
    return "|".join(entry.render() for entry in entries)


def find(entries: list[DeviceEntry], device_class: str, match_key: str) -> DeviceEntry:
    kind = device_class[0]
    for entry in entries:
        if entry.kind == kind and entry.match_key == match_key:
            return entry
    raise KeyError(f"No {device_class} entry matching {match_key!r}")
