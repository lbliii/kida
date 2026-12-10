# Reading this baseline

`make graphify-baseline` rewrites `docs/audit/graphify-baseline.md` and does not touch this file.

`kida.environment` is the coupling hub (fan-out 11, fan-in 12). Next: send new callers through the public `kida` surface instead of environment submodules.
`kida.compiler` → `kida.nodes` (290) and `kida.analysis` → `kida.nodes` (221) dominate the edges. `kida.nodes` has fan-out 0, so leave that sink in place.
One component cycle spans 17 core components, with a 29-module cycle inside it. Break the 2-module loop `kida.tstring` ↔ `kida.utils.html` first by making the import one-directional.
The worst internal-reach file is `src/kida/diagnostic_collection.py` (8), then `src/kida/_cli/check.py` (4). Next: publish those adapter helpers and delete the matching internal-import baseline rows.
