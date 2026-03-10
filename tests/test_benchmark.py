"""Test that the RLM benchmark runs and shows token reduction vs baseline."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# Import run_benchmark helpers (run from repo root)
BENCH_DIR = Path(__file__).resolve().parent.parent / "benchmarks"
if str(BENCH_DIR.parent) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR.parent))
sys.path.insert(0, str(BENCH_DIR.parent))
import importlib.util
spec = importlib.util.spec_from_file_location("run_benchmark", BENCH_DIR / "run_benchmark.py")
run_benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_benchmark)


class TestBenchmark(unittest.TestCase):
    def test_run_benchmark_produces_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.py").write_text("def main(): pass\n")
            (Path(tmp) / "b.py").write_text("def foo(): pass\n")
            results = run_benchmark.run_token_benchmark(Path(tmp), max_tokens=4000)
        self.assertGreater(len(results), 0)
        for r in results:
            self.assertIn("rlm_tokens", r)
            self.assertIn("baseline_tokens", r)
            self.assertIn("reduction_pct", r)

    def test_rlm_reduces_tokens_vs_baseline(self):
        """RLM context should use fewer tokens than full-repo baseline when repo exceeds budget."""
        with tempfile.TemporaryDirectory() as tmp:
            # Build a repo larger than 8000 tokens so baseline > RLM cap
            for i in range(15):
                (Path(tmp) / f"file_{i}.py").write_text(
                    f"# module {i}\n" + "def x():\n    pass\n" * 50
                )
            results = run_benchmark.run_token_benchmark(Path(tmp), max_tokens=8000)
        self.assertGreater(len(results), 0)
        # At least one scenario should show positive reduction
        reductions = [r["reduction_pct"] for r in results]
        self.assertGreater(
            max(reductions),
            0,
            f"Expected positive token reduction for a repo over budget, got {reductions}",
        )
