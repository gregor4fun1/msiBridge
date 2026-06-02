import asyncio
import threading
import time


async def test_no_parallel_sdk_calls_under_50_concurrent_set_colors(controller, fake_dll):
    """Wrap MLAPI_SetLedColor to count max concurrency; assert == 1."""

    state = {"in_flight": 0, "max": 0, "lock": threading.Lock()}
    original = fake_dll.MLAPI_SetLedColor

    def wrapped(type_, index, r, g, b):
        with state["lock"]:
            state["in_flight"] += 1
            if state["in_flight"] > state["max"]:
                state["max"] = state["in_flight"]
        try:
            # Hold the SDK long enough that overlap WOULD happen if not serialised
            time.sleep(0.02)
            return original(type_, index, r, g, b)
        finally:
            with state["lock"]:
                state["in_flight"] -= 1

    fake_dll.MLAPI_SetLedColor = wrapped  # type: ignore[method-assign]

    await asyncio.gather(*[
        controller.set_color("MSI_MB", 0, i, 0, 0) for i in range(50)
    ])
    assert state["max"] == 1, f"Max concurrent SDK calls was {state['max']}, expected 1"


async def test_color_and_per_led_dont_overlap(controller, fake_dll):
    """Mixed color + frame commands also serialised."""

    state = {"in_flight": 0, "max": 0, "lock": threading.Lock()}

    def wrap(fn):
        def w(*args, **kwargs):
            with state["lock"]:
                state["in_flight"] += 1
                state["max"] = max(state["max"], state["in_flight"])
            try:
                time.sleep(0.01)
                return fn(*args, **kwargs)
            finally:
                with state["lock"]:
                    state["in_flight"] -= 1
        return w

    fake_dll.MLAPI_SetLedColor = wrap(fake_dll.MLAPI_SetLedColor)
    fake_dll.MLAPI_SetLedColorsSync = wrap(fake_dll.MLAPI_SetLedColorsSync)

    async def color_loop():
        for i in range(20):
            await controller.set_color("MSI_MB", 0, i, 0, 0)

    async def frame_loop():
        for i in range(20):
            await controller.set_per_led_frame("MSI_MB", 0, [(i, 0, 0)] * 3)

    await asyncio.gather(color_loop(), frame_loop())
    assert state["max"] == 1
