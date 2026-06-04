"""FakeBackend with the same public interface as NativeHidBackend.

Used by controller tests so they don't need real USB hardware. Records
every call as a tuple in ``.calls`` for assertions.
"""
from __future__ import annotations


class FakeBackend:
    def __init__(self, board_pid: int | None = 0x7D93) -> None:
        self._configured_pid = board_pid or 0x7D93
        self._initialized = False
        self.calls: list[tuple] = []

    @property
    def initialized(self) -> bool:
        return self._initialized

    @property
    def board_pid(self) -> int | None:
        return self._configured_pid if self._initialized else None

    def initialize(self) -> None:
        self.calls.append(("initialize",))
        self._initialized = True

    def release(self) -> None:
        self.calls.append(("release",))
        self._initialized = False

    def set_area(
        self,
        area: int | list[int],
        *,
        mode: int,
        r: int,
        g: int,
        b: int,
        brightness: int,
        speed: int,
        color_selection: int,
    ) -> None:
        self.calls.append(
            (
                "set_area",
                list(area) if isinstance(area, list) else area,
                mode,
                r,
                g,
                b,
                brightness,
                speed,
                color_selection,
            ),
        )

    def set_global_switch(self, on: bool) -> None:
        self.calls.append(("set_global_switch", bool(on)))
