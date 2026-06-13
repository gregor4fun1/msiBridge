from msi_bridge.models import ErrorResponse, HealthResponse


def test_health_response_serialises():
    h = HealthResponse(status="ok", sdk_initialized=True, areas=3, error=None)
    assert h.model_dump()["status"] == "ok"


def test_error_response():
    ErrorResponse(
        code="MLAPI_DEVICE_NOT_FOUND",
        mlapi_code=-102,
        message="not found",
        function="MLAPI_SetLedColor",
    )


def test_health_response_pacing_fields_default():
    h = HealthResponse(status="ok", sdk_initialized=True, areas=7)
    assert h.pending == 0
    assert h.last_apply is None
    h2 = HealthResponse(status="ok", sdk_initialized=True, areas=7,
                        pending=2, last_apply={"ok": True, "error": None,
                                               "at": 1.0, "areas": 2})
    assert h2.pending == 2 and h2.last_apply["ok"] is True
