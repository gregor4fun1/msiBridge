"""In-memory Ml3Cfg for tests (mirrors GetPrivateProfileString semantics)."""
from __future__ import annotations


class FakeMl3Cfg:
    def __init__(self, seed: dict[tuple[str, str], str] | None = None) -> None:
        self._v: dict[tuple[str, str], str] = dict(seed or {})
        self.path = "FAKE:ML3.cfg"

    def read(self, section: str, key: str) -> str | None:
        return self._v.get((section, key))

    def write(self, section: str, key: str, value: str) -> None:
        self._v[(section, key)] = value
