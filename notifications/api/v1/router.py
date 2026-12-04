"""Router HTTP v1 del modulo notifications."""

from fastapi import APIRouter

from notifications.api.v1 import devices, inbox

router = APIRouter()
router.include_router(inbox.router)
router.include_router(devices.router)