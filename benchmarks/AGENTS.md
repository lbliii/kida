<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: benchmarks

Owns: code: `benchmarks/`, `scripts/benchmark_compare.sh`, `scripts/benchmark_baseline.sh` · tests: `tests/test_cold_start_phase_benchmark.py` · docs: `benchmarks/RESULTS.md`, `docs/stability-gate.md`
- Cold-start and benchmark runners preserve preflight, provenance, timing/memory separation, and output schema before timing claims. — `uv run pytest tests/test_cold_start_phase_benchmark.py -q`
- Published performance claims name platform, Python build, GIL status, command, and Linux baseline provenance. — none
- Output-sanity precedes timing and thresholds name variance rationale.
- Linux 3.14t committed baselines are authoritative; Darwin runs are development evidence only.
