"""Validated API requests and agent plans."""
from pydantic import BaseModel, ConfigDict, Field


class Command(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    value: str = Field(default="", max_length=500)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=1, max_length=40)
    value: str = Field(default="", max_length=1000)


class Task(BaseModel):
    vision: bool = False
    text: str = Field(min_length=1, max_length=600)
    steps: list[Step] = Field(default_factory=list, max_length=5)
