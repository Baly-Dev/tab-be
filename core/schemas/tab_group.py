"""Schemi dei TAB Group persistenti."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from core.schemas.connection import ConnectionPeerResponse


class CreateTabGroupRequest(BaseModel):
    """Crea un cerchio senza aprire un TAB."""

    title: str = Field(min_length=1, max_length=80)
    member_ids: list[uuid.UUID] = Field(default_factory=list)


class UpdateTabGroupRequest(BaseModel):
    """Aggiorna nome e membri. Solo l'host."""

    title: str = Field(min_length=1, max_length=80)
    member_ids: list[uuid.UUID] = Field(default_factory=list)


class JoinTabGroupRequest(BaseModel):
    """Entra nel cerchio con il link."""

    share_code: str = Field(min_length=1, max_length=80)


class TabGroupItem(BaseModel):
    """Cerchio visibile a host e membri."""

    id: uuid.UUID
    title: str
    host_user_id: uuid.UUID
    viewer_is_host: bool
    share_code: str | None = None
    members: list[ConnectionPeerResponse] = Field(default_factory=list)


class TabGroupListResponse(BaseModel):
    """Elenco TAB Group dell'utente."""

    items: list[TabGroupItem] = Field(default_factory=list)
