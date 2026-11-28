"""Simple built-in metrics. Add ragas-backed metrics here later."""

from equityresearch.evals.base import EvalCase, Metric


class ContainsReference(Metric):
    """1.0 if the reference answer appears in the prediction."""

    name = "contains_reference"

    def score(self, case: EvalCase, prediction: str) -> float:
        """Returns a score in [0, 1]."""
        if not case.reference:
            return 0.0
        return float(case.reference.lower() in prediction.lower())
