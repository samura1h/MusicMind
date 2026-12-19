from fastapi import APIRouter

from app.api.v1 import admin, analytics, auth, catalog, external, integrations, lists, ratings, reviews, system, users

router = APIRouter(prefix="/api/v1")
for module in (auth, catalog, ratings, reviews, lists, users, analytics, integrations, external, admin, system):
    router.include_router(module.router)
