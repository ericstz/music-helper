"""BTC: Bi-directional Transformer for Chord recognition (Park et al., ISMIR 2019).

Vendored from https://github.com/jayg996/BTC-ISMIR19 at commit
2682317be668032e6e4b269ded36adaa2ad57df0 (MIT License, see LICENSE in this folder).
Only the inference path is kept; see model.py for what changed.
"""

from music_helper_server.vendor.btc.model import BTCConfig, BTCModel, load_btc

__all__ = ["BTCConfig", "BTCModel", "load_btc"]
