from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select

from app.catalog import DB, Entry, Filters, lookup, pair, register, search
from app.database import Model

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/")
def explore(request: Request, db: DB, filters: Annotated[Filters, Query()]):
    records = search(db, filters)
    context = {"rows": records, "filters": filters.model_dump()}
    if request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request"):
        return templates.TemplateResponse(request, "cards.html", context)
    all_rows = search(db, Filters()) if any(filters.model_dump().values()) else records
    options = {}
    for key, field in [
        ("modality", "inputs"),
        ("task", "tasks"),
        ("architecture", "architecture"),
        ("license", "license"),
        ("access", "access"),
    ]:
        options[key] = sorted(
            {
                v
                for row in all_rows
                for v in (row[field] if isinstance(row[field], list) else [row[field]])
                if v
            }
        )
    options["modality"] = sorted(set(options["modality"]).union(*(r["outputs"] for r in all_rows)))
    return templates.TemplateResponse(
        request, "explore.html", {**context, "options": options, "total": len(all_rows)}
    )


@router.get("/models/{model_id}")
def details(request: Request, db: DB, model_id: int):
    return templates.TemplateResponse(request, "detail.html", {"model": lookup(db, model_id)})


@router.get("/compare")
def comparison(request: Request, db: DB, left: int | None = None, right: int | None = None):
    choices = db.execute(
        select(Model.id, Model.organization, Model.name).order_by(Model.name)
    ).all()
    rows = pair(db, left, right) if left and right and left != right else []
    return templates.TemplateResponse(
        request,
        "compare.html",
        {
            "choices": choices,
            "rows": rows,
            "selected": [left, right],
            "error": "Pick two different models." if left and left == right else None,
            "specs": sorted({k for row in rows for k in row["specs"]}),
        },
    )


@router.get("/add")
def form(request: Request):
    return templates.TemplateResponse(request, "add.html", {"values": {}})


@router.post("/add")
async def add(request: Request, db: DB):
    values = dict(await request.form())
    data: dict[str, object] = {key: value for key, value in values.items() if value}
    for key in ("inputs", "outputs", "tasks"):
        data[key] = [s.strip().lower() for s in str(values.get(key, "")).split(",") if s.strip()]
    try:
        model = register(db, Entry.model_validate(data))
        return RedirectResponse(f"/models/{model.id}", status_code=303)
    except (ValidationError, HTTPException) as exc:
        message = (
            exc.detail
            if isinstance(exc, HTTPException)
            else "Check the required fields and lengths."
        )
        return templates.TemplateResponse(
            request,
            "add.html",
            {"values": values, "error": message},
            status_code=409 if isinstance(exc, HTTPException) else 422,
        )
