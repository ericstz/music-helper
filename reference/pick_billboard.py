"""List candidate songs for the real-music evaluation (story B7) from McGill Billboard.

Excludes every artist of BTC's training data (Isophonics: Beatles, Queen, Carole King, Zweieck;
Robbie Williams; USPop2002, artist list from tmc323/Chord-Annotations), then ranks top-10 hits by
how much of their duration has chords beyond maj/min (7ths, sus, 6ths, dim, ...).

Usage:  python -I reference/pick_billboard.py third_party/billboard [n]
"""

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ISOPHONICS_ETC = {"the beatles", "beatles", "queen", "carole king", "zweieck", "robbie williams"}


def norm(name):
    name = name.lower().replace("_", " ").replace("&", "and")
    name = re.sub(r"^the ", "", name)
    return re.sub(r"[^a-z0-9 ]", "", name).strip()


def main(root, n):
    root = Path(root)
    tree = json.loads((root / "uspop_tree.json").read_text())
    uspop_artists = {norm(p.split("/")[1]) for p in (e["path"] for e in tree["tree"])
                     if p.startswith("uspopLabels/") and p.count("/") >= 3}
    excluded = uspop_artists | {norm(a) for a in ISOPHONICS_ETC}
    rows = [r for r in csv.DictReader(open(root / "billboard-2.0-index.csv", encoding="utf-8")) if r["title"]]
    seen = set()
    cands = []
    for r in rows:
        if norm(r["artist"]) in excluded or (r["title"], r["artist"]) in seen:
            continue
        seen.add((r["title"], r["artist"]))
        lab = root / "McGill-Billboard" / f"{int(r['id']):04d}" / "full.lab"
        if not lab.exists() or not r["peak_rank"] or int(r["peak_rank"]) > 10:
            continue
        dur = defaultdict(float)
        total = 0.0
        for line in lab.read_text().splitlines():
            if not line.strip():
                continue
            a, b, label = line.split()[:3]
            d = float(b) - float(a)
            if label in ("N", "X"):
                continue
            q = label.split(":")[1].split("(")[0].split("/")[0] if ":" in label else "maj"
            dur[q] += d
            total += d
        if total < 60:
            continue
        rich = sum(v for q, v in dur.items() if q not in ("maj", "min")) / total
        top = sorted(((v / total, q) for q, v in dur.items() if q not in ("maj", "min")), reverse=True)[:3]
        cands.append((rich, r, top))
    cands.sort(key=lambda c: -c[0])
    print(f"{len(uspop_artists)} USPop2002 artists excluded; {len(cands)} top-10 candidates\n")
    for rich, r, top in cands[:n]:
        qs = ", ".join(f"{q} {p:.0%}" for p, q in top)
        print(f"{r['id']:>4} {r['chart_date'][:4]} #{r['peak_rank']:<2} {r['artist'][:24]:24s} {r['title'][:34]:34s} "
              f"non-triad {rich:4.0%} ({qs})")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40)
