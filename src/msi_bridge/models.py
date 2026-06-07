"""Pydantic schemas for HTTP requests/responses and WS messages."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RGB(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)


class AreaRef(BaseModel):
    type: str = Field(min_length=1)
    index: int = Field(ge=0)


class SetColorRequest(AreaRef, RGB):
    pass


class SetStyleRequest(AreaRef):
    style: str = Field(min_length=1)
    params: dict | None = None


class SetBrightnessRequest(AreaRef):
    level: int = Field(ge=0)


class SetSpeedRequest(AreaRef):
    speed: int = Field(ge=0)


class LedAreaInfo(BaseModel):
    type: str
    index: int
    display_name: str
    device_name: str
    supported_styles: list[str]          # back-compat alias of supported_modes
    supported_modes: list[str] = []      # spec name
    led_names: list[str]
    max_bright: int
    max_speed: int
    static_style: str | None
    per_led_style: str | None
    params_by_mode: dict[str, list[dict]] = {}
    current_params: dict | None = None
    # live state (None when degraded / area absent from the live blob)
    mode_index: int | None = None
    mode_name: str | None = None
    color: RGB | None = None
    brightness: int | None = None
    speed: int | None = None


class ApplyAreaItem(AreaRef):
    mode: str | None = None
    r: int | None = Field(default=None, ge=0, le=255)
    g: int | None = Field(default=None, ge=0, le=255)
    b: int | None = Field(default=None, ge=0, le=255)
    brightness: int | None = Field(default=None, ge=0)
    speed: int | None = Field(default=None, ge=0)
    params: dict | None = None


class ApplyRequest(BaseModel):
    areas: list[ApplyAreaItem] = Field(min_length=1)


class LedAreaState(BaseModel):
    type: str
    index: int
    color: RGB
    style: str
    brightness: int | None
    speed: int | None


class DevicesResponse(BaseModel):
    initialized: bool
    init_error: str | None
    areas: list[LedAreaInfo]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    sdk_initialized: bool
    areas: int
    error: str | None = None
    pending: int = 0
    last_apply: dict | None = None


class ErrorResponse(BaseModel):
    code: str
    mlapi_code: int
    message: str
    function: str


class AllSyncState(BaseModel):
    devices: list[str] = []
    mode: str | None = None
    params: dict | None = None


class SetAllSyncRequest(BaseModel):
    devices: list[str] = Field(min_length=1)
    mode: str = Field(min_length=1)
    params: dict | None = None
