from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.deps import DB
from app.core.redis import get_redis

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(db: DB):
    checks = {}
    for name, probe in (("database", lambda: db.execute(text("SELECT 1"))), ("redis", lambda: get_redis().ping())):
        try:
            await probe()
            checks[name] = "ok"
        except Exception:
            checks[name] = "error"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse({"status": "ok" if ok else "error", **checks}, status_code=200 if ok else 503)
