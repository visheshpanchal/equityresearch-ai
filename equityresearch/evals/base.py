"""Eval dataset and metric primitives."""

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    """One benchmark question."""

    id: str
    question: str
    reference: str | None = None
    ticker: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvalResult(BaseModel):
    """Prediction and scores for one case."""

    case_id: str
    prediction: str
    latency_s: float
    scores: dict[str, float] = Field(default_factory=dict)
    error: str | None = None


class Metric(ABC):
    """Scores a prediction against a case."""

    name: str

    @abstractmethod
    def score(self, case: EvalCase, prediction: str) -> float:
        """Returns a score in [0, 1]."""


def load_dataset(path: Path) -> list[EvalCase]:
    """Loads a JSONL dataset of `EvalCase` rows."""
    with path.open(encoding="utf-8") as fh:
        return [EvalCase(**json.loads(line)) for line in fh if line.strip()]
