"""Persone raggiungibili dal profilo di un contatto connesso."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from core.schemas.public_profile import ViewerConnectionContext
from services.storage import PublicMediaUrl

ProfileNetworkRelationship = Literal[
    "mutual",
    "connection",
    "second_degree",
    "shared_group",
]


class ProfileNetworkDiscoverItem(BaseModel):
    """Peer con contesto viewer e tipo di legame col subject."""

    id: uuid.UUID
    username: str
    first_name: str | None = None
    last_name: str | None = None
    avatar_url: PublicMediaUrl = None
    is_self: bool = False
    connection: ViewerConnectionContext | None = None
    relationship: ProfileNetworkRelationship = Field(
        description="mutual | connection | second_degree | shared_group",
    )


class ProfileNetworkDiscoverResponse(BaseModel):
    """Network espanso visibile a un contatto 1° grado del subject."""

    items: list[ProfileNetworkDiscoverItem]
    total: int