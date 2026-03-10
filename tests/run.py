#!/usr/bin/env python3
"""Discover and run all tests, with optional coverage."""

import sys
from pathlib import Path

# Ensure src is on path for discovery
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

if __name__ == "__main__":
    try:
        import coverage
        cov = coverage.Coverage(
            source=["src/context_engine"],
            omit=["*/tests/*"],
        )
        cov.start()
    except ImportError:
        cov = None

    import unittest
    loader = unittest.TestLoader()
    start_dir = Path(__file__).resolve().parent
    suite = loader.discover(str(start_dir), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    if cov is not None:
        cov.stop()
        cov.save()
        cov.report(show_missing=True)
        print("")

    sys.exit(0 if result.wasSuccessful() else 1)
