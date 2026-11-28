# B7 results: real-music evaluation and normalization (2026-11-28)

## Evaluation set

10 songs, 35.7 minutes, from the **McGill Billboard** annotations (CC0, `reference/eval/`), none
by an artist in BTC's training data (`reference/pick_billboard.py`). Audio from YouTube for
personal evaluation (owner-approved list; never committed). Rich in 7th chords on purpose:
maj7, m7 and dominant 7/9 make up most of their duration.

Alignment of each YouTube recording with its annotation is done **without the system under test**:
the offset that best matches the annotation's chord tones with the audio's chroma (tuning
compensated). Rule: usable when durations agree within 8 s and the chroma match is ≥ 0.5.

- Excluded: *September* (YouTube edit 200 s vs annotated 148 s), *Lovin' You* (chroma match 0.39,
  a different recording; also 38 cents off pitch). Replaced by the two approved spares; their
  audio was deleted.
- Lesson: a first version aligned with BTC's own output and flagged the funk vamps as
  "mismatches". That was circular: BTC is simply bad on them (see below).

## Results (`reference/eval_btc.py eval`, mir_eval, duration-weighted)

| method | root | majmin | sevenths | tetrads | mirex |
|---|---|---|---|---|---|
| published (no normalization) | 70.5 % | 65.8 % | 43.9 % | 39.4 % | 67.5 % |
| published, input at −6 dB | 69.8 % | 68.0 % | 48.5 % | 43.1 % | 69.5 % |
| feature mean → training mean | 70.4 % | 68.4 % | 48.8 % | 43.2 % | 70.1 % |
| LUFS −14 / −18 / −20 | ≈70 % | 66.2 / 67.1 / 68.8 % | 44.8 / 48.5 / 49.6 % | | |
| LUFS −23 / −26 / −30 | ≈71 % | 70.6 / 70.9 / 70.4 % | 49.8 / 49.9 / 48.6 % | | |
| **default: −23 LUFS + tuning** | **70.9 %** | **70.7 %** | **50.4 %** | **44.5 %** | **72.7 %** |
| default, input at −6 dB | 70.9 % | 70.7 % | 50.4 % | 44.5 % | 72.7 % |

- **Level matters:** BTC works best around −23…−26 LUFS (a plateau). −23 LUFS (the EBU R128 standard)
  was chosen as a principled value on the plateau rather than the single best point of 10 songs.
- **Tuning compensation** (CQT shifted by the estimated tuning) adds +0.1…+0.9 points on top;
  cost 0.2 s per song. Several recordings sit 15–27 cents off A440.
- **Volume no longer matters:** the default gives identical results at −6 dB (Done-when: within 2
  points).
- Cost of normalization: 0.3 s per 3.5-minute song.

Per song (majmin / sevenths), published → default:

| song | published | default |
|---|---|---|
| Mercy Mercy Me | 82 / 18 % | 85 / **59 %** |
| Ain't No Sunshine | 76 / 18 % | 77 / 33 % |
| Best Thing That Ever Happened To Me | 88 / 79 % | 88 / 78 % |
| Sara Smile | 76 / 69 % | 78 / 72 % |
| Chain Of Fools | 29 / 8 % | 25 / 5 % |
| You Make Me Feel Like Dancing | 36 / 19 % | 38 / 30 % |
| Play That Funky Music | 26 / 14 % | **79** / 15 % |
| Private Dancer | 80 / 56 % | 80 / 64 % |
| My Love | 79 / 55 % | 78 / 56 % |
| Lady (You Bring Me Up) | 61 / 53 % | 61 / 54 % |

**Where BTC fails:** riff-based funk/soul vamps on one dominant chord (Chain Of Fools, You Make Me
Feel Like Dancing): the riffs use the minor third over a major/dominant chord. Normalization does
not help there; a different or fine-tuned model would.

The set is small (10 songs) and hard by design (dense 7ths, funk vamps): treat differences of
±2 points as noise, and these numbers as this set's, not a general accuracy.
