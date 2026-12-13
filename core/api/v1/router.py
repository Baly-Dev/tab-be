from fastapi import APIRouter

from core.api.v1 import (
    bookings,
    connections,
    interests,
    locations,
    me,
    member_search,
    tab_groups,
    users,
    usual_venues,
    venues,
)

router = APIRouter()
router.include_router(me.router)
router.include_router(member_search.router, prefix="/users/search")
router.include_router(users.router, prefix="/users")
router.include_router(connections.router, prefix="/connections")
router.include_router(tab_groups.router, prefix="/tab-groups")
router.include_router(interests.router, prefix="/interests")
router.include_router(locations.router, prefix="/locations")
router.include_router(usual_venues.router)
router.include_router(bookings.router)
router.include_router(venues.router, prefix="/venues")
