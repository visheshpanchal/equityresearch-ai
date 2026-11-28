from equityresearch.config import get_settings
from equityresearch.evals import load_dataset, run_benchmark
from equityresearch.evals.metrics import ContainsReference


def test_sample_benchmark_runs() -> None:
    cases = load_dataset(get_settings().evals_dir / "datasets" / "sample.jsonl")
    results, summary = run_benchmark(
        cases, lambda c: c.reference or "", [ContainsReference()]
    )
    assert len(results) == len(cases)
    assert summary["contains_reference"] == 1.0
