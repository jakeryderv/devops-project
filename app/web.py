from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import func, select

from app.catalog import DB, Entry, Filters, describe, lookup, matching, pair, register
from app.database import DatasetUse, Evaluation, Modality, Model, ModelTask, Task
from app.research import charts, measurement
from app.tasks import GUIDES

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


class Page(Filters):
    page: int = 1


@router.get("/")
def explore(request: Request, db: DB, filters: Annotated[Page, Query()]) -> Response:
    statement = matching(filters)
    count = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    pages = max(1, (count + 17) // 18)
    page = max(1, min(filters.page, pages))
    records = [describe(m) for m in db.scalars(statement.offset((page - 1) * 18).limit(18))]
    ids = [m["id"] for m in records]
    scores = dict(
        db.execute(
            select(Evaluation.model_id, func.count())
            .where(Evaluation.model_id.in_(ids))
            .group_by(Evaluation.model_id)
        ).all()
    )
    params = filters.model_dump(exclude={"page"}, exclude_defaults=True)
    context = {
        "rows": records,
        "scores": scores,
        "filters": filters.model_dump(),
        "page": page,
        "pages": pages,
        "count": count,
        "paging": "/?" + urlencode(params) + ("&" if params else "") + "page=",
    }
    if request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request"):
        return templates.TemplateResponse(request, "cards.html", context)
    options = {}
    for key, column in [
        ("modality", Modality.name),
        ("task", Task.name),
        ("architecture", Model.architecture),
        ("license", Model.license),
        ("access", Model.access),
    ]:
        options[key] = list(
            db.scalars(select(column).distinct().where(column.is_not(None)).order_by(column))
        )
    options["evidence"] = ["Reported scores"]
    total = db.scalar(select(func.count(Model.id)))
    evaluated = db.scalar(select(func.count(Evaluation.model_id.distinct())))
    return templates.TemplateResponse(
        request,
        "explore.html",
        {**context, "options": options, "total": total, "evaluated": evaluated},
    )


@router.get("/tasks")
@router.get("/datasets")
@router.get("/benchmarks")
def directory(request: Request, db: DB, q: str = "", name: str = "", page: int = 1) -> Response:
    kind = request.url.path[1:]
    table, field = {
        "tasks": (ModelTask, ModelTask.task),
        "datasets": (DatasetUse, DatasetUse.dataset),
        "benchmarks": (Evaluation, Evaluation.dataset),
    }[kind]
    items = (
        select(field, func.count(table.model_id.distinct()))
        .group_by(field)
        .order_by(func.count(table.model_id.distinct()).desc(), field)
    )
    if q:
        items = items.where(field.icontains(q.strip(), autoescape=True))
    entries = db.execute(items).all()
    models = []
    if name:
        models = [
            describe(m)
            for m in db.scalars(
                select(Model)
                .where(Model.id.in_(select(table.model_id).where(field == name)))
                .order_by(Model.name)
            )
        ]
        if not models:
            raise HTTPException(404, "Entry not found")
        ids = [m["id"] for m in models]
        uses = db.scalars(
            select(DatasetUse).where(DatasetUse.model_id.in_(ids), DatasetUse.dataset == name)
        )
        by_id = {m["id"]: m for m in models}
        for m in models:
            m.update(evaluations=[], roles=[])
        for use in uses:
            by_id[use.model_id]["roles"].append(use.role)
        results = (
            select(Evaluation)
            .where(Evaluation.model_id.in_(ids))
            .order_by(Evaluation.dataset, Evaluation.id)
        )
        if kind != "tasks":
            results = results.where(Evaluation.dataset == name)
        for evaluation in db.scalars(results):
            by_id[evaluation.model_id]["evaluations"].append(measurement(evaluation))
    pages = max(1, (len(entries) + 35) // 36)
    page = max(1, min(pages, page))
    return templates.TemplateResponse(
        request,
        "directory.html",
        {
            "kind": kind,
            "guide": GUIDES.get(name),
            "name": name,
            "q": q,
            "entries": entries[(page - 1) * 36 : page * 36],
            "pages": pages,
            "page": page,
            "count": len(entries),
            "paging": "?" + urlencode({"q": q}) + "&page=",
            "models": models,
            "charts": charts(models) if kind != "tasks" else [],
        },
    )


@router.get("/models/{model_id}")
def details(request: Request, db: DB, model_id: int) -> Response:
    return templates.TemplateResponse(
        request, "detail.html", {"model": lookup(db, model_id), "guides": GUIDES}
    )


@router.get("/compare")
def comparison(
    request: Request, db: DB, left: int | None = None, right: int | None = None
) -> Response:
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
            "charts": charts(rows),
            "selected": [left, right],
            "error": "Pick two different models." if left and left == right else None,
            "specs": sorted({k for row in rows for k in row["specs"]}),
        },
    )


@router.get("/add")
def form(request: Request) -> Response:
    return templates.TemplateResponse(request, "add.html", {"values": {}})


@router.post("/add")
async def add(request: Request, db: DB) -> Response:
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
