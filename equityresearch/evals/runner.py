"""Runs a target over a dataset and scores it."""

import time
from collections.abc import Callable, Sequence
from statistics import mean

from equityresearch.evals.base import EvalCase, EvalResult, Metric

Target = Callable[[EvalCase], str]


def run_benchmark(
    cases: Sequence[EvalCase], target: Target, metrics: Sequence[Metric]
) -> tuple[list[EvalResult], dict[str, float]]:
    """Runs `target` on every case and applies `metrics`.

    Returns:
        Per-case results and the mean of each metric.
    """
    results: list[EvalResult] = []
    for case in cases:
        start = time.perf_counter()
        try:
            prediction, error = target(case), None
        except Exception as exc:
            prediction, error = "", repr(exc)
        result = EvalResult(
            case_id=case.id,
            prediction=prediction,
            latency_s=time.perf_counter() - start,
            error=error,
        )
        if error is None:
            result.scores = {m.name: m.score(case, prediction) for m in metrics}
        results.append(result)

    summary = {
        m.name: mean(r.scores.get(m.name, 0.0) for r in results) for m in metrics
    }
    summary["latency_s"] = mean(r.latency_s for r in results) if results else 0.0
    return results, summary
