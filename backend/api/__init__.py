"""The /api routes, one module per concern. Shared fragments are in helpers.py."""

from fastapi import APIRouter

from backend.api import apps, ongoing, poller, tags, timeline, timeseries, totals

api_router = APIRouter(prefix="/api")
for module in (ongoing, poller, apps, tags, totals, timeseries, timeline):
    api_router.include_router(module.router)
