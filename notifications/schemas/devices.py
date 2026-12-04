"""Registrazione device push."""

from __future__ import annotations

from pydantic import BaseModel, Field

from config.constants import PushPlatform


class RegisterPushDeviceRequest(BaseModel):
    """Payload registrato dal client Flutter dopo permesso notifiche."""

    token: str = Field(min_length=10, max_length=4096)
    platform: PushPlatform
    locale: str | None = Field(default=None, max_length=16)


class RegisterPushDeviceResponse(BaseModel):
    """Esito registrazione token."""

    status: str = "registered"