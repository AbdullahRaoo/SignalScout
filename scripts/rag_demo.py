"""M2 demo: retrieval quality on five representative signals.

Run:  python scripts/rag_demo.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

from signalscout.rag.index import KeysightIndex  # noqa: E402
from signalscout.rag.retrieve import retrieve_solution_context  # noqa: E402

# (query, the solution area a human would expect)
QUERIES = [
    ("Hiring a test engineer for 800G optical transceiver and silicon photonics validation",
     "High-speed digital & optical test"),
    ("Building a new fab; need parametric test and wafer-level reliability engineers",
     "Semiconductor test"),
    ("RF engineer wanted for 5G mmWave over-the-air chamber measurements",
     "Wireless test"),
    ("Developing battery management systems and traction inverters for EV powertrain",
     "Automotive & energy"),
    ("Quantum startup hiring for qubit readout and cryogenic control electronics",
     "Quantum"),
]


def main() -> None:
    print(f"\nIndex: {KeysightIndex().path}  ({KeysightIndex().count()} chunks)\n")
    correct = 0
    for query, expected in QUERIES:
        hits = retrieve_solution_context(query, top_k=3)
        top = hits[0]["solution_area"] if hits else "(none)"
        ok = top == expected
        correct += ok
        print(f"{'PASS' if ok else 'FAIL'}  {query[:66]}")
        print(f"      expected: {expected}")
        for i, h in enumerate(hits):
            marker = "->" if i == 0 else "  "
            rr = h.get("rerank_score")
            rr_s = f" rerank={rr:+.2f}" if rr is not None else ""
            print(f"   {marker} [{h['score']:.3f}{rr_s}] {h['solution_area']}: {h['text'][:64]}...")
        print()
    print(f"top-1 solution-area accuracy: {correct}/{len(QUERIES)}\n")


if __name__ == "__main__":
    main()
