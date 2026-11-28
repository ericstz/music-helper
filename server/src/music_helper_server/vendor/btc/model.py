# MIT License, Copyright (c) 2019 Jonggwon Park. See LICENSE in this folder.
#
# Inference-only port of btc_model.py + utils/transformer_modules.py from
# https://github.com/jayg996/BTC-ISMIR19 @ 2682317be668032e6e4b269ded36adaa2ad57df0.
#
# Kept identical on purpose (the weights were trained with it):
#   - attribute names (the checkpoint's state_dict keys),
#   - LayerNorm with the *unbiased* std and eps added to the std,
#   - the feed-forward block applies ReLU after its last conv too (`i < len(layers)` is always
#     true upstream),
#   - forward attention masks the future, backward attention masks the past,
#   - the unused LSTM in the output layer (present in the checkpoint).
# Changed: dropout removed (inference only), masks and timing signal registered as non-persistent
# buffers (follow .to(device); state_dict unchanged), np.float -> float, type hints, the
# training loss and attention-map plumbing removed, a strict weights-only checkpoint loader added.

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F  # noqa: N812
from torch import Tensor, nn


@dataclass(frozen=True)
class BTCConfig:
    """Hyper-parameters of the published checkpoints (run_config.yaml, large vocabulary)."""

    feature_size: int = 144
    timestep: int = 108
    num_chords: int = 170
    num_layers: int = 8
    num_heads: int = 4
    hidden_size: int = 128
    total_key_depth: int = 128
    total_value_depth: int = 128
    filter_size: int = 128


def _gen_bias_mask(max_length: int) -> Tensor:
    """-inf above the diagonal: position i may only attend to positions <= i."""
    np_mask = np.triu(np.full([max_length, max_length], -np.inf), 1)
    return torch.from_numpy(np_mask).to(torch.float32).unsqueeze(0).unsqueeze(1)


def _gen_timing_signal(
    length: int, channels: int, min_timescale: float = 1.0, max_timescale: float = 1.0e4
) -> Tensor:
    """Sinusoidal position signal [1, length, channels] (tensor2tensor style)."""
    position = np.arange(length)
    num_timescales = channels // 2
    log_timescale_increment = math.log(float(max_timescale) / float(min_timescale)) / (
        float(num_timescales) - 1
    )
    inv_timescales = min_timescale * np.exp(
        np.arange(num_timescales).astype(float) * -log_timescale_increment
    )
    scaled_time = np.expand_dims(position, 1) * np.expand_dims(inv_timescales, 0)
    signal = np.concatenate([np.sin(scaled_time), np.cos(scaled_time)], axis=1)
    signal = np.pad(signal, [[0, 0], [0, channels % 2]], "constant", constant_values=[0.0, 0.0])
    return torch.from_numpy(signal.reshape([1, length, channels])).to(torch.float32)


class LayerNorm(nn.Module):
    def __init__(self, features: int, eps: float = 1e-6) -> None:
        super().__init__()
        self.gamma = nn.Parameter(torch.ones(features))
        self.beta = nn.Parameter(torch.zeros(features))
        self.eps = eps

    def forward(self, x: Tensor) -> Tensor:
        mean = x.mean(-1, keepdim=True)
        std = x.std(-1, keepdim=True)  # unbiased, as upstream
        out: Tensor = self.gamma * (x - mean) / (std + self.eps) + self.beta
        return out


class MultiHeadAttention(nn.Module):
    bias_mask: Tensor

    def __init__(
        self,
        input_depth: int,
        total_key_depth: int,
        total_value_depth: int,
        output_depth: int,
        num_heads: int,
        bias_mask: Tensor,
    ) -> None:
        super().__init__()
        self.num_heads = num_heads
        self.query_scale = (total_key_depth // num_heads) ** -0.5
        self.register_buffer("bias_mask", bias_mask, persistent=False)
        self.query_linear = nn.Linear(input_depth, total_key_depth, bias=False)
        self.key_linear = nn.Linear(input_depth, total_key_depth, bias=False)
        self.value_linear = nn.Linear(input_depth, total_value_depth, bias=False)
        self.output_linear = nn.Linear(total_value_depth, output_depth, bias=False)

    def _split_heads(self, x: Tensor) -> Tensor:
        b, t, d = x.shape
        return x.view(b, t, self.num_heads, d // self.num_heads).permute(0, 2, 1, 3)

    def _merge_heads(self, x: Tensor) -> Tensor:
        b, h, t, d = x.shape
        return x.permute(0, 2, 1, 3).contiguous().view(b, t, d * h)

    def forward(self, queries: Tensor, keys: Tensor, values: Tensor) -> Tensor:
        q = self._split_heads(self.query_linear(queries)) * self.query_scale
        k = self._split_heads(self.key_linear(keys))
        v = self._split_heads(self.value_linear(values))
        logits = torch.matmul(q, k.permute(0, 1, 3, 2))
        mask = self.bias_mask[:, :, : logits.shape[-2], : logits.shape[-1]]
        logits = logits + mask.type_as(logits)
        weights = F.softmax(logits, dim=-1)
        out: Tensor = self.output_linear(self._merge_heads(torch.matmul(weights, v)))
        return out


class Conv(nn.Module):
    """Conv1d over [batch, time, channels], padded on both sides ('both' in upstream)."""

    def __init__(self, input_size: int, output_size: int, kernel_size: int) -> None:
        super().__init__()
        self.pad = nn.ConstantPad1d((kernel_size // 2, (kernel_size - 1) // 2), 0)
        self.conv = nn.Conv1d(input_size, output_size, kernel_size=kernel_size, padding=0)

    def forward(self, inputs: Tensor) -> Tensor:
        out: Tensor = self.conv(self.pad(inputs.permute(0, 2, 1))).permute(0, 2, 1)
        return out


class PositionwiseFeedForward(nn.Module):
    """conv + ReLU + conv + ReLU (layer_config 'cc'; ReLU after the last conv too, as upstream)."""

    def __init__(self, input_depth: int, filter_size: int, output_depth: int) -> None:
        super().__init__()
        self.layers = nn.ModuleList(
            [Conv(input_depth, filter_size, 3), Conv(filter_size, output_depth, 3)]
        )
        self.relu = nn.ReLU()

    def forward(self, inputs: Tensor) -> Tensor:
        x = inputs
        for layer in self.layers:
            x = self.relu(layer(x))
        return x


class SelfAttentionBlock(nn.Module):
    def __init__(self, cfg: BTCConfig, bias_mask: Tensor) -> None:
        super().__init__()
        h = cfg.hidden_size
        self.multi_head_attention = MultiHeadAttention(
            h, cfg.total_key_depth, cfg.total_value_depth, h, cfg.num_heads, bias_mask
        )
        self.positionwise_convolution = PositionwiseFeedForward(h, cfg.filter_size, h)
        self.layer_norm_mha = LayerNorm(h)
        self.layer_norm_ffn = LayerNorm(h)

    def forward(self, inputs: Tensor) -> Tensor:
        x_norm = self.layer_norm_mha(inputs)
        x = inputs + self.multi_head_attention(x_norm, x_norm, x_norm)
        y: Tensor = x + self.positionwise_convolution(self.layer_norm_ffn(x))
        return y


class BiDirectionalSelfAttention(nn.Module):
    def __init__(self, cfg: BTCConfig) -> None:
        super().__init__()
        mask = _gen_bias_mask(cfg.timestep)
        self.attn_block = SelfAttentionBlock(cfg, mask)
        self.backward_attn_block = SelfAttentionBlock(cfg, torch.transpose(mask, dim0=2, dim1=3))
        self.linear = nn.Linear(cfg.hidden_size * 2, cfg.hidden_size)

    def forward(self, x: Tensor) -> Tensor:
        both = torch.cat((self.attn_block(x), self.backward_attn_block(x)), dim=2)
        out: Tensor = self.linear(both)
        return out


class BiDirectionalSelfAttentionLayers(nn.Module):
    timing_signal: Tensor

    def __init__(self, cfg: BTCConfig) -> None:
        super().__init__()
        self.register_buffer(
            "timing_signal", _gen_timing_signal(cfg.timestep, cfg.hidden_size), persistent=False
        )
        self.embedding_proj = nn.Linear(cfg.feature_size, cfg.hidden_size, bias=False)
        self.self_attn_layers = nn.Sequential(
            *[BiDirectionalSelfAttention(cfg) for _ in range(cfg.num_layers)]
        )
        self.layer_norm = LayerNorm(cfg.hidden_size)

    def forward(self, inputs: Tensor) -> Tensor:
        timing = self.timing_signal[:, : inputs.shape[1], :]
        x = self.embedding_proj(inputs) + timing.type_as(inputs)
        out: Tensor = self.layer_norm(self.self_attn_layers(x))
        return out


class SoftmaxOutputLayer(nn.Module):
    def __init__(self, hidden_size: int, output_size: int) -> None:
        super().__init__()
        self.output_projection = nn.Linear(hidden_size, output_size)
        # never used at inference, but part of the published checkpoints
        self.lstm = nn.LSTM(
            input_size=hidden_size,
            hidden_size=hidden_size // 2,
            batch_first=True,
            bidirectional=True,
        )

    def forward(self, hidden: Tensor) -> Tensor:
        logits: Tensor = self.output_projection(hidden)
        return logits


class BTCModel(nn.Module):
    """[batch, timestep, 144] normalized log-CQT -> [batch, timestep, num_chords] logits."""

    def __init__(self, cfg: BTCConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.self_attn_layers = BiDirectionalSelfAttentionLayers(cfg)
        self.output_layer = SoftmaxOutputLayer(cfg.hidden_size, cfg.num_chords)

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.output_layer(self.self_attn_layers(x))
        return out


def load_btc(path: Path, device: str = "cpu") -> tuple[BTCModel, float, float]:
    """Load a published BTC checkpoint with torch.load(weights_only=True).

    The checkpoint stores mean/std as numpy scalars, so exactly the numpy scalar reconstructor
    and float dtypes are allow-listed; nothing else can be unpickled.
    Returns (model in eval mode, feature mean, feature std).
    """
    np_scalar = np._core.multiarray.scalar  # type: ignore[attr-defined]
    allowed: list[Any] = [
        (np_scalar, "numpy.core.multiarray.scalar"),
        np.dtype,
        np.dtypes.Float64DType,
        np.dtypes.Float32DType,
    ]
    with torch.serialization.safe_globals(allowed):
        ckpt = torch.load(path, weights_only=True, map_location="cpu")
    num_chords = int(ckpt["model"]["output_layer.output_projection.weight"].shape[0])
    model = BTCModel(BTCConfig(num_chords=num_chords))
    model.load_state_dict(ckpt["model"], strict=True)
    model.eval().to(device)
    return model, float(ckpt["mean"]), float(ckpt["std"])
