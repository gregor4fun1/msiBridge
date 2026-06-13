"""In-memory RegistryEnvironment for RegistryBackend tests.

Simulates the SettingData / ML_UI_Apply registry values plus the
LEDKeeper2 acknowledgement (it flips ML_UI_Apply back to "False").
"""
from __future__ import annotations


class FakeRegistry:
    def __init__(self, *, setting_data: str = "", services_up: bool = True) -> None:
        self._values: dict[str, str] = {"SettingData": setting_data,
                                        "ML_UI_Apply": "False"}
        self._services_up = services_up
        self._ack_after: int = 0       # flip ML_UI_Apply->False after N reads
        self._reads_since_trigger: int = 0
        self._ack_after_triggers: int = 10 ** 9   # ack once "True" written N times
        self._trigger_writes: int = 0
        self._write_denied = False
        self.call_log: list[tuple[str, str]] = []   # ("set", name) / ("read", name)

    # ---- RegistryEnvironment protocol ----
    def read_value(self, name: str) -> str | None:
        self.call_log.append(("read", name))
        if name == "ML_UI_Apply" and self._values.get("ML_UI_Apply") == "True":
            self._reads_since_trigger += 1
            if (self._reads_since_trigger >= self._ack_after
                    or self._trigger_writes >= self._ack_after_triggers):
                self._values["ML_UI_Apply"] = "False"
        if name == "StartAllSync" and self._values.get("StartAllSync") == "1":
            self._values["StartAllSync"] = ""   # daemon self-clears on its event
        return self._values.get(name)

    def set_value(self, name: str, value: str) -> None:
        if self._write_denied:
            raise PermissionError(13, "Access is denied")
        self.call_log.append(("set", name))
        self._values[name] = value
        if name == "ML_UI_Apply" and value == "True":
            self._reads_since_trigger = 0
            self._trigger_writes += 1

    def services_ready(self) -> bool:
        return self._services_up

    # ---- test helpers ----
    def set_services_up(self, up: bool) -> None:
        self._services_up = up

    def simulate_ledkeeper_ack(self, after_reads: int = 1) -> None:
        """LEDKeeper2 acknowledges by resetting ML_UI_Apply to 'False' after
        `after_reads` polls (1 = immediate)."""
        self._ack_after = after_reads

    def simulate_no_ack(self) -> None:
        self._ack_after = 10 ** 9

    def simulate_ack_after_n_triggers(self, n: int) -> None:
        """LEDKeeper2 ignores the trigger until ML_UI_Apply has been written
        "True" `n` times (models a trigger missed during an MSI Center sync
        window that only takes once the backend re-asserts it)."""
        self._ack_after = 10 ** 9          # never ack on reads alone
        self._ack_after_triggers = n

    def simulate_external_write(self, name: str, value: str) -> None:
        """An external actor (MSI Center UI) changes a value out from under us."""
        self._values[name] = value

    def simulate_write_denied(self) -> None:
        """set_value raises PermissionError, as a non-elevated HKLM write does."""
        self._write_denied = True

    def count(self, action: str, name: str) -> int:
        return sum(1 for a, n in self.call_log if a == action and n == name)
