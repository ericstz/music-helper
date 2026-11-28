# B5 results: beat grid, key, Simplify, analysis document (2026-11-28)

`pipeline/analysis.py` (Analyzer → `Analysis`, JSON schema_version 1, documented in the module
docstring) combines B2 chords, B4 beats and the grid (`pipeline/grid.py`, port of v0.1's rules).

## Synthetic songs (`tests/test_grid.py`, full pipeline on CPU)

A beat counts as right when its simplified chord matches the truth **or** it has the same notes
(BTC names symmetric chords on another root: Bdim7 → Ddim7, Bm7b5 → Dm6, same pitch classes).

| song | meter | beats right | bars on true downbeats | key |
|---|---|---|---|---|
| pop7 (C G7 Am7 Fmaj7) | 4/4 | 32/32 | ≥ 90 % | C major |
| jazz (ii-V-I + minor ii-V) | 4/4 | 64/64 | ≥ 90 % | (not asserted) |
| waltz (F Dm Gsus4 C7) | 3/4 | 24/24 | ≥ 90 % | C major (BTC hears Gsus4 as G, so not asserted) |
| color (sus2 aug dim7 mMaj7 6 m6 dim) | 4/4 | 62/63 | ≥ 90 % | (not asserted) |
| v0.1 C G Am F | 4/4 | 32/32 | ≥ 90 % | C major |
| v0.1 Dm Bb F C | 4/4 | 32/32 | ≥ 90 % | F major |

## Real song (213 s pop song, Ab major)

Key **Ab major** (flat spelling), **113.6 BPM**, **4/4**, 399 beats. First bars as the app will show
them:

```
 1.4s | Ebm7    Ab      .       .
 3.5s | Fm      Bbm     .       .
 5.6s | Bbm     Ab      .       .
 7.7s | Fm      .       Db      .
14.1s | Gbmaj7  Ab      .       .
```

BTC finds maj7 and m7 chords on real music (Gbmaj7, Ebm7) although it found no maj7 on the
synthetic saw-wave songs (docs/results-b2-btc.md): another sign the synthetic numbers understate
the rare qualities. Real-music accuracy: story B7.

Timing, first call (model loading 0.3 s and GPU warm-up included): decode 0.21 s, chords 1.71 s,
beats 0.38 s, grid 0.01 s. Warm: ~0.5 s per song.

Note: chord frames are placed at their exact times (10 s chunks of 108 frames with a 92.9 ms hop),
not at BTC's 10/108 s unit, which drifts up to 31 ms per chunk.
