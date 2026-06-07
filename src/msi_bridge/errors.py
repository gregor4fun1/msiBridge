"""MLAPI status codes, exceptions, and HTTP mapping."""

MLAPI_OK = 0
MLAPI_ERROR = -1
MLAPI_TIMEOUT = -2
MLAPI_NO_IMPLEMENTED = -3
MLAPI_NOT_INITIALIZED = -4
MLAPI_INVALID_ARGUMENT = -101
MLAPI_DEVICE_NOT_FOUND = -102
MLAPI_NOT_SUPPORTED = -103

MLAPI_STATUS_NAMES: dict[int, str] = {
    MLAPI_OK: "MLAPI_OK",
    MLAPI_ERROR: "MLAPI_ERROR",
    MLAPI_TIMEOUT: "MLAPI_TIMEOUT",
    MLAPI_NO_IMPLEMENTED: "MLAPI_NO_IMPLEMENTED",
    MLAPI_NOT_INITIALIZED: "MLAPI_NOT_INITIALIZED",
    MLAPI_INVALID_ARGUMENT: "MLAPI_INVALID_ARGUMENT",
    MLAPI_DEVICE_NOT_FOUND: "MLAPI_DEVICE_NOT_FOUND",
    MLAPI_NOT_SUPPORTED: "MLAPI_NOT_SUPPORTED",
}

_MLAPI_TO_HTTP: dict[int, int] = {
    MLAPI_OK: 200,
    MLAPI_DEVICE_NOT_FOUND: 404,
    MLAPI_INVALID_ARGUMENT: 422,
    MLAPI_NOT_SUPPORTED: 409,
    MLAPI_NOT_INITIALIZED: 503,
    MLAPI_NO_IMPLEMENTED: 503,
    MLAPI_TIMEOUT: 502,
    MLAPI_ERROR: 502,
}


def mlapi_status_to_http(code: int) -> int:
    """Map an MLAPI status code to an HTTP status code. Unknown -> 500."""
    return _MLAPI_TO_HTTP.get(code, 500)


class MLAPIStatusError(Exception):
    """Raised when an MLAPI_* function returns a non-zero status."""

    def __init__(self, code: int, *, function: str, message: str = "") -> None:
        self.code = code
        self.name = MLAPI_STATUS_NAMES.get(code, f"MLAPI_UNKNOWN({code})")
        self.function = function
        self.message = message or self.name
        super().__init__(f"{function} returned {self.name} ({code}): {self.message}")


class SdkNotInitializedError(Exception):
    """Raised when the SDK could not be initialised at startup."""


def raise_for_status(code: int, *, function: str, message: str = "") -> None:
    """Raise MLAPIStatusError when code != 0."""
    if code != MLAPI_OK:
        raise MLAPIStatusError(code, function=function, message=message)
