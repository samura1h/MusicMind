import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.api.v1 import router
from app.core.config import get_settings
from app.core.errors import AppError

logging.basicConfig(level=logging.INFO)
# httpx logs full URLs at INFO level, which would put search queries of people into the logs
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(title="MusicMind API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[get_settings().frontend_url], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    first = exc.errors()[0]
    field = ".".join(str(x) for x in first["loc"][1:])
    return error(422, "validation_error", f"{field}: {first['msg']}")


@app.exception_handler(IntegrityError)
async def conflict(_: Request, exc: IntegrityError):
    """Two identical requests at once (a double click): the database keeps the first one."""
    logging.getLogger("api").warning("conflict: %s", type(exc.orig).__name__)
    return error(409, "conflict", "Дані щойно змінилися. Спробуйте ще раз")


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return error(exc.status_code, "http_error", str(exc.detail))
