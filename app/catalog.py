from typing import Annotated

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Channel, Evaluation, Family, Modality, Model, Organization, Task, session
from app.research import profile
from app.schemas import Entry

DB = Annotated[Session, Depends(session)]


def save(db: Session, entry: Entry, model: Model | None = None) -> Model:
    for cls, names in [
        (Organization, [entry.organization]),
        (Family, [entry.family]),
        (Task, entry.tasks),
        (Modality, entry.inputs + entry.outputs),
    ]:
        for name in sorted({n for n in names if n}):
            db.execute(insert(cls).values(name=name).on_conflict_do_nothing())
    if model is None:
        model = Model()
    for key, value in entry.model_dump(exclude={"inputs", "outputs", "tasks"}).items():
        setattr(model, key, value)
    model.tasks = list(db.scalars(select(Task).where(Task.name.in_(entry.tasks))))
    model.channels = [
        Channel(direction=d, modality=m)
        for d in ("inputs", "outputs")
        for m in sorted(set(getattr(entry, d)))
    ]
    db.add(model)
    db.flush()
    return model


def register(db: Session, entry: Entry) -> Model:
    try:
        model = save(db, entry)
        db.commit()
        return model
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Model already registered for this organization") from error


def describe(model: Model) -> dict:
    source = model.source
    return {
        **{c.name: getattr(model, c.name) for c in Model.__table__.columns},
        "tasks": [t.name for t in model.tasks],
        **{
            d: [c.modality for c in model.channels if c.direction == d]
            for d in ("inputs", "outputs")
        },
        "source": {"url": source.url, "retrieved_at": source.retrieved_at, "id": source.external_id}
        if source
        else None,
    }


class Filters(BaseModel):
    q: str = Field(default="", max_length=200)
    modality: str = ""
    task: str = ""
    architecture: str = ""
    license: str = ""
    access: str = ""
    evidence: str = ""


def matching(filters: Filters) -> Select[Model]:
    query = select(Model).order_by(func.lower(Model.name), Model.organization)
    if filters.q:
        query = query.where(
            or_(
                *(
                    col.icontains(filters.q.strip(), autoescape=True)
                    for col in (Model.name, Model.organization, Model.description)
                )
            )
        )
    if filters.modality:
        query = query.where(Model.channels.any(Channel.modality == filters.modality))
    if filters.task:
        query = query.where(Model.tasks.any(Task.name == filters.task))
    for attr in ("architecture", "license", "access"):
        if value := getattr(filters, attr):
            query = query.where(getattr(Model, attr) == value)
    if filters.evidence == "Reported scores":
        query = query.where(Model.id.in_(select(Evaluation.model_id)))
    return query


def search(db: Session, filters: Filters) -> list[dict]:
    return [describe(model) for model in db.scalars(matching(filters))]


def lookup(db: Session, model_id: int) -> dict:
    model = db.get(Model, model_id)
    if not model:
        raise HTTPException(404, "Model not found")
    return {**describe(model), **profile(db, model)}


def pair(db: Session, left: int, right: int) -> list[dict]:
    if left == right:
        raise HTTPException(422, "Choose two different models")
    return [lookup(db, left), lookup(db, right)]
