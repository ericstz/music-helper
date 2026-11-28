# MIT License, Copyright (c) 2024 Institute of Computational Perception, JKU Linz.
# See LICENSE in this folder.
#
# Port of beat_this/model/beat_tracker.py and beat_this/model/roformer.py from
# https://github.com/CPJKU/beat_this @ b95c8ab0c58c2d9fcfd40508ae8dffbc05ac4f5c
# (roformer.py is itself adapted from lucidrains/BS-RoFormer, MIT).
#
# Kept identical on purpose: module/attribute names and nn.Sequential indices (the checkpoint's
# state_dict keys; the Dropout entries are kept so the indices do not shift), the computation.
# Removed: weight initialisation (weights are always loaded), the unused PartialRoformer and Head
# classes, the "_orig_mod." key handling for torch.compile checkpoints. Type hints added.

from collections import OrderedDict

import torch
import torch.nn.functional as F  # noqa: N812
from einops import rearrange
from einops.layers.torch import Rearrange
from rotary_embedding_torch import RotaryEmbedding
from torch import Tensor, nn

# ---------------------------------------------------------------- roformer.py


class RMSNorm(nn.Module):
    def __init__(self, size: int, dim: int = -1) -> None:
        super().__init__()
        self.scale = size**0.5
        if dim >= 0:
            raise ValueError(f"dim must be negative, got {dim}")
        self.gamma = nn.Parameter(torch.ones((size,) + (1,) * (abs(dim) - 1)))
        self.dim = dim

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = F.normalize(x, dim=self.dim) * self.scale * self.gamma
        return out


class FeedForward(nn.Module):
    def __init__(self, dim: int, mult: int = 4, dropout: float = 0.0) -> None:
        super().__init__()
        dim_inner = int(dim * mult)
        self.activation = nn.GELU()
        self.net = nn.Sequential(
            RMSNorm(dim),
            nn.Linear(dim, dim_inner),
            self.activation,
            nn.Dropout(dropout),
            nn.Linear(dim_inner, dim),
            nn.Dropout(dropout),
        )

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.net(x)
        return out


class Attention(nn.Module):
    def __init__(
        self,
        dim: int,
        heads: int = 8,
        dim_head: int = 64,
        dropout: float = 0.0,
        rotary_embed: RotaryEmbedding | None = None,
        gating: bool = True,
    ) -> None:
        super().__init__()
        self.heads = heads
        dim_inner = heads * dim_head
        self.rotary_embed = rotary_embed
        self.norm = RMSNorm(dim)
        self.to_qkv = nn.Linear(dim, dim_inner * 3, bias=False)
        self.to_gates = nn.Linear(dim, heads) if gating else None
        self.to_out = nn.Sequential(nn.Linear(dim_inner, dim, bias=False), nn.Dropout(dropout))

    def forward(self, x: Tensor) -> Tensor:
        x = self.norm(x)
        q, k, v = rearrange(self.to_qkv(x), "b n (qkv h d) -> qkv b h n d", qkv=3, h=self.heads)
        if self.rotary_embed is not None:
            q = self.rotary_embed.rotate_queries_or_keys(q)
            k = self.rotary_embed.rotate_queries_or_keys(k)
        out = F.scaled_dot_product_attention(q, k, v)  # Attend(): no scale override, no dropout
        if self.to_gates is not None:
            gates = self.to_gates(x)
            out = out * rearrange(gates, "b n h -> b h n 1").sigmoid()
        out = rearrange(out, "b h n d -> b n (h d)")
        result: Tensor = self.to_out(out)
        return result


class Transformer(nn.Module):
    def __init__(
        self,
        *,
        dim: int,
        depth: int,
        dim_head: int = 32,
        heads: int = 16,
        attn_dropout: float = 0.1,
        ff_dropout: float = 0.1,
        ff_mult: int = 4,
        norm_output: bool = True,
        rotary_embed: RotaryEmbedding | None = None,
        gating: bool = True,
    ) -> None:
        super().__init__()
        self.layers = nn.ModuleList([])
        for _ in range(depth):
            ff = FeedForward(dim=dim, mult=ff_mult, dropout=ff_dropout)
            attn = Attention(
                dim=dim,
                dim_head=dim_head,
                heads=heads,
                dropout=attn_dropout,
                rotary_embed=rotary_embed,
                gating=gating,
            )
            self.layers.append(nn.ModuleList([attn, ff]))
        self.norm: nn.Module = RMSNorm(dim) if norm_output else nn.Identity()

    def forward(self, x: Tensor) -> Tensor:
        for layer in self.layers:
            attn: nn.Module = layer[0]  # type: ignore[index]
            ff: nn.Module = layer[1]  # type: ignore[index]
            x = attn(x) + x
            x = ff(x) + x
        out: Tensor = self.norm(x)
        return out


# ------------------------------------------------------------ beat_tracker.py


class PartialFTTransformer(nn.Module):
    """Self-attention + feed-forward across frequencies, then across time, on (b, c, f, t)."""

    def __init__(
        self, dim: int, dim_head: int, n_head: int, rotary_embed: RotaryEmbedding, dropout: float
    ) -> None:
        super().__init__()
        assert dim % dim_head == 0, "dim must be divisible by dim_head"
        assert dim // dim_head == n_head, "n_head must be equal to dim // dim_head"
        self.attnF = Attention(
            dim, heads=n_head, dim_head=dim_head, dropout=dropout, rotary_embed=rotary_embed
        )
        self.ffF = FeedForward(dim, dropout=dropout)
        self.attnT = Attention(
            dim, heads=n_head, dim_head=dim_head, dropout=dropout, rotary_embed=rotary_embed
        )
        self.ffT = FeedForward(dim, dropout=dropout)

    def forward(self, x: Tensor) -> Tensor:
        b = len(x)
        x = rearrange(x, "b c f t -> (b t) f c")
        x = x + self.attnF(x)
        x = x + self.ffF(x)
        x = rearrange(x, "(b t) f c ->(b f) t c", b=b)
        x = x + self.attnT(x)
        x = x + self.ffT(x)
        out: Tensor = rearrange(x, "(b f) t c -> b c f t", b=b)
        return out


class SumHead(nn.Module):
    """Beat logits = beat + downbeat logits (downbeats are beats too)."""

    def __init__(self, input_dim: int) -> None:
        super().__init__()
        self.beat_downbeat_lin = nn.Linear(input_dim, 2)

    def forward(self, x: Tensor) -> dict[str, Tensor]:
        beat, downbeat = rearrange(self.beat_downbeat_lin(x), "b t c -> c b t", c=2)
        with torch.autocast(beat.device.type, enabled=False):
            beat = beat.float() + downbeat.float()
        return {"beat": beat, "downbeat": downbeat}


class BeatThis(nn.Module):
    """(batch, time, 128) log-mel spectrogram at 50 fps -> beat and downbeat logits (batch, time)."""

    def __init__(
        self,
        spect_dim: int = 128,
        transformer_dim: int = 512,
        ff_mult: int = 4,
        n_layers: int = 6,
        head_dim: int = 32,
        stem_dim: int = 32,
    ) -> None:
        super().__init__()
        rotary_embed = RotaryEmbedding(head_dim)  # shared by frontend and transformer blocks
        stem = nn.Sequential(
            OrderedDict(
                rearrange_tf=Rearrange("b t f -> b f t"),
                bn1d=nn.BatchNorm1d(spect_dim),
                add_channel=Rearrange("b f t -> b 1 f t"),
                conv2d=nn.Conv2d(
                    1, stem_dim, kernel_size=(4, 3), stride=(4, 1), padding=(0, 1), bias=False
                ),
                bn2d=nn.BatchNorm2d(stem_dim),
                activation=nn.GELU(),
            )
        )
        spect_dim //= 4
        blocks = []
        dim = stem_dim
        for _ in range(3):
            blocks.append(
                nn.Sequential(
                    OrderedDict(
                        partial=PartialFTTransformer(
                            dim, head_dim, dim // head_dim, rotary_embed, 0.1
                        ),
                        conv2d=nn.Conv2d(
                            dim,
                            dim * 2,
                            kernel_size=(2, 3),
                            stride=(2, 1),
                            padding=(0, 1),
                            bias=False,
                        ),
                        norm=nn.BatchNorm2d(dim * 2),
                        activation=nn.GELU(),
                    )
                )
            )
            dim *= 2
            spect_dim //= 2
        self.frontend = nn.Sequential(
            OrderedDict(
                stem=stem,
                blocks=nn.Sequential(*blocks),
                concat=Rearrange("b c f t -> b t (c f)"),
                linear=nn.Linear(dim * spect_dim, transformer_dim),
            )
        )
        self.transformer_blocks = Transformer(
            dim=transformer_dim,
            depth=n_layers,
            heads=transformer_dim // head_dim,
            attn_dropout=0.2,
            ff_dropout=0.2,
            rotary_embed=rotary_embed,
            ff_mult=ff_mult,
            dim_head=head_dim,
            norm_output=True,
        )
        self.task_heads = SumHead(transformer_dim)

    def forward(self, x: Tensor) -> dict[str, Tensor]:
        out: dict[str, Tensor] = self.task_heads(self.transformer_blocks(self.frontend(x)))
        return out
