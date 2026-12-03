from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.contract import Parameters
from src.enums import RunState


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: UUID | None = None
    dataset_ids: list[UUID] | None = Field(default=None, min_length=2, max_length=2)
    parameters: Parameters = Parameters()

    @model_validator(mode="after")
    def check_inputs(self):
        if (self.dataset_id is None) == (self.dataset_ids is None):
            raise ValueError("Provide exactly one of dataset_id or dataset_ids.")
        if self.dataset_ids is not None and len(set(self.dataset_ids)) != 2:
            raise ValueError("dataset_ids must name two distinct entrance batches.")
        return self

    def inputs(self) -> list[UUID]:
        return [self.dataset_id] if self.dataset_id is not None else list(self.dataset_ids)


class RunItem(BaseModel):
    id: UUID
    dataset_id: UUID | None
    dataset_ids: list[UUID] = Field(default_factory=list)
    state: RunState
    parameters: Parameters
    attempts: int
    created_at: datetime
    finished_at: datetime | None
    failure: str | None

    @model_validator(mode="after")
    def fill_inputs(self):
        if not self.dataset_ids and self.dataset_id is not None:
            self.dataset_ids = [self.dataset_id]
        return self


class RunDetail(RunItem):
    report: dict[str, Any] | None
