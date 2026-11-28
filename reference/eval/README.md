# Real-music evaluation set (story B7)

- `billboard/<id>.lab`: chord annotations from the **McGill Billboard** dataset v2.0.1 (Burgoyne,
  Wild, Fujinaga, ISMIR 2011), file `full.lab`, released under **CC0** (public domain). Song ids are
  Billboard ids.
- `billboard.json`: the songs (approved by the owner on 2026-11-28), the YouTube video used for
  each (personal evaluation only; audio is never committed), and the time offset between the
  YouTube audio and the annotation, found by `reference/eval_btc.py align`.

None of these artists is in BTC's training data (Isophonics, Robbie Williams, USPop2002):
`reference/pick_billboard.py`.
