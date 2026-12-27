"""Lightweight self-supervised point-cloud completion network for Wheat3D V2.4.

The model is intentionally Windows-friendly: pure PyTorch, no custom CUDA ops.
It is trained with masked inpainting on partial wheat point clouds, so complete
point-cloud ground truth is not required.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict

import torch
from torch import nn


@dataclass
class CompletionModelConfig:
    input_points: int = 2048
    missing_points: int = 1024
    latent_dim: int = 512
    coarse_points: int = 256
    grid_size: int = 2

    def to_dict(self) -> Dict[str, int]:
        return asdict(self)


class WheatPCSSLNet(nn.Module):
    """PointNet-style encoder + coarse-to-fine folding decoder.

    Input:  [B, N, 3] partial point cloud normalized to roughly [-1, 1]
    Output: [B, M, 3] predicted missing-region points in the same coordinates
    """

    def __init__(self, config: CompletionModelConfig | None = None):
        super().__init__()
        self.config = config or CompletionModelConfig()
        c = self.config
        if c.coarse_points * (c.grid_size ** 2) != c.missing_points:
            raise ValueError("coarse_points * grid_size^2 must equal missing_points")

        self.encoder = nn.Sequential(
            nn.Conv1d(3, 64, 1), nn.BatchNorm1d(64), nn.ReLU(inplace=True),
            nn.Conv1d(64, 128, 1), nn.BatchNorm1d(128), nn.ReLU(inplace=True),
            nn.Conv1d(128, 256, 1), nn.BatchNorm1d(256), nn.ReLU(inplace=True),
            nn.Conv1d(256, c.latent_dim, 1), nn.BatchNorm1d(c.latent_dim), nn.ReLU(inplace=True),
        )

        self.coarse_decoder = nn.Sequential(
            nn.Linear(c.latent_dim, 1024), nn.ReLU(inplace=True),
            nn.Linear(1024, 1024), nn.ReLU(inplace=True),
            nn.Linear(1024, c.coarse_points * 3),
        )

        fine_in = c.latent_dim + 3 + 2
        self.fine_decoder = nn.Sequential(
            nn.Conv1d(fine_in, 256, 1), nn.ReLU(inplace=True),
            nn.Conv1d(256, 128, 1), nn.ReLU(inplace=True),
            nn.Conv1d(128, 3, 1),
        )

        axis = torch.linspace(-0.06, 0.06, c.grid_size)
        gx, gy = torch.meshgrid(axis, axis, indexing="ij")
        grid = torch.stack([gx.reshape(-1), gy.reshape(-1)], dim=1)
        self.register_buffer("folding_grid", grid, persistent=False)

    def forward(self, partial: torch.Tensor) -> torch.Tensor:
        if partial.ndim != 3 or partial.shape[-1] != 3:
            raise ValueError("partial must have shape [B,N,3]")

        x = partial.transpose(1, 2)
        features = self.encoder(x)
        global_feature = torch.max(features, dim=2).values

        b = partial.shape[0]
        c = self.config
        coarse = self.coarse_decoder(global_feature).view(b, c.coarse_points, 3)
        coarse = torch.tanh(coarse) * 0.95

        repeats = c.grid_size ** 2
        coarse_rep = coarse.unsqueeze(2).expand(-1, -1, repeats, -1).reshape(b, c.missing_points, 3)
        grid = self.folding_grid.view(1, 1, repeats, 2).expand(b, c.coarse_points, -1, -1)
        grid = grid.reshape(b, c.missing_points, 2)
        global_rep = global_feature.unsqueeze(1).expand(-1, c.missing_points, -1)
        fine_input = torch.cat([global_rep, coarse_rep, grid], dim=2).transpose(1, 2)
        offset = torch.tanh(self.fine_decoder(fine_input).transpose(1, 2)) * 0.12
        return torch.clamp(coarse_rep + offset, -1.15, 1.15)


def chamfer_distance(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Symmetric Chamfer-L1 distance using torch.cdist; no custom CUDA ops."""
    distances = torch.cdist(pred, target, p=2)
    pred_to_target = distances.min(dim=2).values.mean(dim=1)
    target_to_pred = distances.min(dim=1).values.mean(dim=1)
    return (pred_to_target + target_to_pred).mean()
