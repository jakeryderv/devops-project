from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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
