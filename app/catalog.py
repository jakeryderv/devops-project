from typing import Annotated, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Channel, Family, Modality, Model, Organization, Task, session

DB = Annotated[Session, Depends(session)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Label
    organization: Label
    family: Label | None = None
    description: str = Field(default="", max_length=2000)
    architecture: Label | None = None
    license: Label | None = None
    access: Literal["public", "gated", "private", "unknown"] = "unknown"
    tasks: list[Label] = Field(default_factory=list, max_length=20)
    inputs: list[Label] = Field(default_factory=list, max_length=12)
    outputs: list[Label] = Field(default_factory=list, max_length=12)
    specs: dict[str, int | str] = Field(default_factory=dict, max_length=30)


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


def register(db: Session, entry: Entry):
    try:
        model = save(db, entry)
        db.commit()
        return model
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Model already registered for this organization") from error


def describe(model: Model):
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


def search(db: Session, filters: Filters):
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
    return [describe(model) for model in db.scalars(query)]


def lookup(db: Session, model_id: int):
    model = db.get(Model, model_id)
    if not model:
        raise HTTPException(404, "Model not found")
    return describe(model)


def pair(db: Session, left: int, right: int):
    if left == right:
        raise HTTPException(422, "Choose two different models")
    return [lookup(db, left), lookup(db, right)]
