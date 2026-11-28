# B4 results: beat and downbeat tracking (2026-11-28)

Decision: **Beat This!** (CPJKU, ISMIR 2024, MIT, commit `b95c8ab`, checkpoint `final0`) for the
network, with **our own post-processing**: a dynamic-programming beat tracker on the network's beat
activation, and the meter (3 or 4) and bar phase chosen by the downbeat activation.

madmom (DBN downbeat tracker) was **not measured**: no Windows wheel on PyPI and no C compiler on
this PC (Visual Studio Build Tools, ~6 GB, would be needed). Say so if you want it compared later.

## Fidelity of the vendored Beat This!

torchaudio has no build for torch 2.14, so the mel spectrogram was reimplemented in plain torch.
Reference: upstream Beat This! in an isolated environment (torch 2.11 + torchaudio 2.11,
`reference/beat_this_ref.py`), 6 synthetic songs + 1 real song.

| | max logit difference | beats and downbeats (upstream "minimal" postprocessing) |
|---|---|---|
| CPU | ≤ 5.3e-5 | identical on all 7 |
| GPU | ≤ 1.6e-2 (reduced-precision kernels) | identical on all 7 |

## Benchmark (`reference/measure_beats.py`)

Synthetic songs (known beats and bars; 4/4 and 3/4; 90–128 BPM). F = beat F-measure (70 ms),
dF = downbeat F-measure, bpb = beats per bar.

| | beat F | downbeat F | time signature | real song: local tempo over 30 s windows |
|---|---|---|---|---|
| **Beat This! + DP (default)** | 0.967 | 0.945 | 6/6 | **113.5–113.7 BPM** (399 beats) |
| Beat This!, upstream "minimal" | 0.976 | 0.951 | 6/6 | 113.5–**154.4** BPM (437 beats: ~20 extra beats in 2 passages) |
| v0.1 tracker (flux + DP) | 1.000 | — (no bars) | — (assumes 4/4) | 113.6–114.6 BPM (399 beats) |

- The synthetic songs are perfectly metronomic, the ideal case for v0.1's tempo-grid method;
  they cannot show the network's advantage on real music. Beat This!'s small F loss there comes from
  one or two extra beats where the music starts or stops.
- On the real song, the default agrees with v0.1 at F = 0.992 and adds bars and meter. The upstream
  "minimal" output would break the grid (bars with extra beats), hence the DP post-processing.
- Tempo is the mean inter-beat interval (0.5–1.5× median), not the median: beat times are on a
  20 ms grid, so the median gave 115.4 BPM for a 113.6 BPM song.

Limits: one meter per song (3/4 or 4/4), smoothly varying tempo. Real-music beat/downbeat accuracy
(with annotations) can be added to the B7 evaluation set.

## Timing (213 s song, RTX 5080)

0.11 s network + 0.06 s post-processing.
