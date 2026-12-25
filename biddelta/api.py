"""Stateless, same-origin loopback server. No storage, telemetry or external calls."""

from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .fixtures import DIRECTORY, ROOT
from .models import Decision, Review
from .review import csv_bytes, review

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
decisions_adapter = TypeAdapter(tuple[Decision, ...])


@app.middleware("http")
async def local_only(request, call_next):
    if request.method == "POST" and request.headers.get("origin", "") not in (
        "",
        str(request.base_url).rstrip("/"),
    ):
        return Response("Local requests only.", status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; connect-src 'self' blob:; worker-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/fixtures/{filename}")
async def fixture(filename: str):
    if filename not in ("tender.pdf", "addendum.pdf", "conflict.pdf"):
        raise HTTPException(404, "Unknown fixture.")
    return FileResponse(DIRECTORY / filename, media_type="application/pdf")


@app.post("/api/review", response_model=Review)
@app.post("/api/checklist.csv", response_class=Response)
async def compare(
    request: Request,
    original: Annotated[bytes, File()],
    addendum: Annotated[bytes, File()],
    decisions: Annotated[str, Form()] = "[]",
):
    try:
        result = review(original, addendum, decisions_adapter.validate_json(decisions))
    except ValidationError as exc:
        raise HTTPException(422, "Invalid review data.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if request.url.path.endswith(".csv"):
        return Response(
            csv_bytes(result),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="biddelta.csv"'},
        )
    return result


app.mount(
    "/", StaticFiles(directory=ROOT / "dist", html=True, check_dir=False), name="ui"
)
