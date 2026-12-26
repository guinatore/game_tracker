import os

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api import api_router
from backend.events import events_router

app = FastAPI()
# Refuses a request whose Host isn't this machine (400): a page on a domain pointed at
# 127.0.0.1 (DNS rebinding) would otherwise count as same-origin, read the data and write.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

app.include_router(api_router)
app.include_router(events_router)


# Paths are resolved from this file rather than the working directory, so the
# app can be launched from anywhere.
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
FRONTEND_DIST = os.path.join(PROJECT_ROOT, "frontend", "dist")


# The Vue app owns the root. `dist/` is a build artefact and is gitignored, so
# it will be missing on a fresh clone - fail loudly with the fix rather than
# silently serving something else.
if not os.path.isdir(FRONTEND_DIST):
    raise RuntimeError(
        f"{FRONTEND_DIST} does not exist. "
        f"Build it first: cd frontend && npm install && npm run build"
    )

app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
