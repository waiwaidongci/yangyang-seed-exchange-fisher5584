"""Run submission contract: one entrance or exactly two distinct entrances."""
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.schemas.runs import RunInput


def test_single_entrance_is_accepted():
    data = RunInput(dataset_id=uuid4())
    assert data.dataset_ids is None
    assert len(data.inputs()) == 1


def test_two_distinct_entrances_are_accepted():
    first, second = uuid4(), uuid4()
    data = RunInput(dataset_ids=[first, second])
    assert data.dataset_id is None
    assert data.inputs() == [first, second]


def test_exactly_one_input_style_is_required():
    with pytest.raises(ValidationError):
        RunInput()
    with pytest.raises(ValidationError):
        RunInput(dataset_id=uuid4(), dataset_ids=[uuid4(), uuid4()])


def test_entrances_must_be_two_and_distinct():
    same = uuid4()
    with pytest.raises(ValidationError):
        RunInput(dataset_ids=[same, same])
    with pytest.raises(ValidationError):
        RunInput(dataset_ids=[uuid4()])
    with pytest.raises(ValidationError):
        RunInput(dataset_ids=[uuid4(), uuid4(), uuid4()])
