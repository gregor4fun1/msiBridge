"""FakeBackend with the same public interface as NativeHidBackend.

Used by controller tests so they don't need real USB hardware. Records
every call as a tuple in ``.calls`` for assertions.
"""
from __future__ import annotations

import threading
import time


class FakeBackend:
    def __init__(self, board_pid: int | None = 0x7D93) -> None:
        self._configured_pid = board_pid or 0x7D93
        self._initialized = False
        self.calls: list[tuple] = []
        self._delays: dict[str, float] = {}
        self._errors: dict[str, BaseException] = {}
        self._lock = threading.Lock()

    @property
    def initialized(self) -> bool:
        return self._initialized

    @property
    def board_pid(self) -> int | None:
        return self._configured_pid if self._initialized else None

    def register_delay(self, method: str, seconds: float) -> None:
        with self._lock:
            self._delays[method] = seconds

    def force_error(self, method: str, exc: BaseException) -> None:
        with self._lock:
            self._errors[method] = exc

    def _maybe_delay(self, method: str) -> None:
        with self._lock:
            d = self._delays.get(method, 0.0)
        if d:
            time.sleep(d)

    def _maybe_error(self, method: str) -> None:
        with self._lock:
            e = self._errors.get(method)
        if e is not None:
            raise e

    def initialize(self) -> None:
        self._maybe_error("initialize")
        self._maybe_delay("initialize")
        self.calls.append(("initialize",))
        self._initialized = True

    def release(self) -> None:
        self._maybe_error("release")
        self._maybe_delay("release")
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
        self._maybe_error("set_area")
        self._maybe_delay("set_area")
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
        self._maybe_error("set_global_switch")
        self._maybe_delay("set_global_switch")
        self.calls.append(("set_global_switch", bool(on)))
