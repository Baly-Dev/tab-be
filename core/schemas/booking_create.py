"""Richiesta di prenotazione dall'host autenticato."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from config.constants import GroupVisibility, PartyKind


class CreateHostBookingRequest(BaseModel):
    """Tavolo richiesto al locale."""

    venue_id: uuid.UUID
    menu_id: uuid.UUID
    party_kind: PartyKind
    scheduled_at: datetime
    party_size: int = Field(ge=1, le=15)
    group_title: str | None = None
    group_visibility: GroupVisibility = GroupVisibility.PRIVATE
    invitee_user_ids: list[uuid.UUID] = Field(default_factory=list)


class RebindGroupBookingRequest(BaseModel):
    """Nuovo locale e orario per un TAB il cui hold è scaduto."""

    venue_id: uuid.UUID
    menu_id: uuid.UUID
    scheduled_at: datetime
    party_size: int | None = Field(default=None, ge=1, le=15)


class ConvertBookingToGroupRequest(BaseModel):
    """Trasforma un tavolo solo in un TAB, senza creare un'altra prenotazione."""

    group_title: str | None = None
    group_visibility: GroupVisibility = GroupVisibility.PRIVATE
    invitee_user_ids: list[uuid.UUID] = Field(default_factory=list)


class JoinGroupRequest(BaseModel):
    """Adesione tramite ``share_code``."""

    share_code: str = Field(min_length=1)


class InviteGroupMembersRequest(BaseModel):
    """Invita dal network su un TAB già aperto."""

    invitee_user_ids: list[uuid.UUID] = Field(default_factory=list)


class UpdateGroupVisibilityRequest(BaseModel):
    """Host cambia se il TAB è visibile al network."""

    visibility: GroupVisibility


class RemoveGroupMemberRequest(BaseModel):
    """Rimuove un TABber dal roster (solo host)."""

    member_user_id: uuid.UUID


class GroupCapacityItem(BaseModel):
    """Posti ancora invitabili su una prenotazione esistente."""

    can_convert: bool
    party_size: int
    max_invitees: int
    remaining_extra: int
    max_party: int