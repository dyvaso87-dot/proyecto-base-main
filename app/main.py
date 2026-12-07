from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from strawberry.fastapi import GraphQLRouter

from .schema import schema
from .store import store


ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "dashboard"


async def get_context(request: Request) -> dict[str, object]:
    return {"request": request, "store": store}


app = FastAPI(title="Examen del tercer parcial")
app.include_router(
    GraphQLRouter(schema, context_getter=get_context),
    prefix="/graphql",
)
app.mount("/static", StaticFiles(directory=DASHBOARD), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(DASHBOARD / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
