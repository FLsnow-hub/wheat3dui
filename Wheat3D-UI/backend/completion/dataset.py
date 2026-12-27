"""Dataset utilities for self-supervised masked inpainting on partial clouds."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Iterable, List, Tuple

import numpy as np
import torch
from torch.utils.data import Dataset

SUPPORTED = {".ply", ".pcd", ".xyz", ".txt"}


def list_pointcloud_files(root: Path) -> List[Path]:
    root = Path(root)
    if not root.exists():
        return []
    return sorted([p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED])


def _read_xyz(path: Path) -> np.ndarray:
    rows = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.replace(",", " ").split()
        if len(parts) < 3:
            continue
        try:
            xyz = [float(parts[0]), float(parts[1]), float(parts[2])]
        except ValueError:
            continue
        if np.isfinite(xyz).all():
            rows.append(xyz)
    if not rows:
        raise ValueError(f"No valid xyz points: {path}")
    return np.asarray(rows, dtype=np.float32)


def load_points(path: Path) -> np.ndarray:
    path = Path(path)
    if path.suffix.lower() in {".xyz", ".txt"}:
        points = _read_xyz(path)
    else:
        import open3d as o3d
        cloud = o3d.io.read_point_cloud(str(path), remove_nan_points=True, remove_infinite_points=True)
        points = np.asarray(cloud.points, dtype=np.float32)
    points = points[np.isfinite(points).all(axis=1)]
    if len(points) < 256:
        raise ValueError(f"Point cloud too small ({len(points)}): {path}")
    return points



def to_z_up(points: np.ndarray, vertical_axis: str = "z") -> np.ndarray:
    axis = str(vertical_axis or "z").lower()
    if axis == "x":
        return points[:, [1, 2, 0]]
    if axis == "y":
        return points[:, [0, 2, 1]]
    return points


def from_z_up(points: np.ndarray, vertical_axis: str = "z") -> np.ndarray:
    axis = str(vertical_axis or "z").lower()
    if axis == "x":
        return points[:, [2, 0, 1]]
    if axis == "y":
        return points[:, [0, 2, 1]]
    return points

def normalize_points(points: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
    center = points.mean(axis=0, keepdims=True)
    centered = points - center
    scale = float(np.linalg.norm(centered, axis=1).max())
    if not np.isfinite(scale) or scale < 1e-8:
        scale = 1.0
    return (centered / scale).astype(np.float32), center.reshape(3).astype(np.float32), scale


def sample_fixed(points: np.ndarray, count: int, rng: np.random.Generator) -> np.ndarray:
    replace = len(points) < count
    idx = rng.choice(len(points), size=count, replace=replace)
    return points[idx].astype(np.float32, copy=False)


def make_masked_inpainting_sample(
    points: np.ndarray,
    input_points: int,
    missing_points: int,
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray]:
    """Create pseudo input/target from one incomplete cloud.

    A spatially coherent kNN patch is removed from the observed partial cloud.
    The remaining observed points form the model input; removed observed points
    are pseudo ground truth. No complete point cloud is used.
    """
    normalized, _, _ = normalize_points(points)
    pool_count = max(input_points + missing_points, min(len(normalized), input_points * 2))
    pool = sample_fixed(normalized, pool_count, rng)

    anchor = pool[int(rng.integers(0, len(pool)))]
    dist2 = np.sum((pool - anchor) ** 2, axis=1)
    target_idx = np.argsort(dist2)[:missing_points]
    keep_mask = np.ones(len(pool), dtype=bool)
    keep_mask[target_idx] = False
    target = pool[target_idx]
    remain = pool[keep_mask]

    partial = sample_fixed(remain, input_points, rng)
    target = sample_fixed(target, missing_points, rng)

    # Light augmentation: z-axis rotation and tiny jitter. This assumes the
    # training clouds have already been brought to a consistent upright frame.
    angle = float(rng.uniform(-np.pi, np.pi))
    c, s = np.cos(angle), np.sin(angle)
    rot = np.asarray([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float32)
    partial = partial @ rot.T
    target = target @ rot.T
    partial += rng.normal(0.0, 0.002, size=partial.shape).astype(np.float32)
    return partial, target


class SelfSupervisedWheatDataset(Dataset):
    def __init__(
        self,
        files: Iterable[Path],
        input_points: int = 2048,
        missing_points: int = 1024,
        seed: int = 42,
        vertical_axis: str = "z",
    ):
        self.files = [Path(p) for p in files]
        self.input_points = int(input_points)
        self.missing_points = int(missing_points)
        self.seed = int(seed)
        self.vertical_axis = str(vertical_axis or "z").lower()
        if not self.files:
            raise ValueError("Dataset contains no point-cloud files")

    def __len__(self) -> int:
        return len(self.files)

    def __getitem__(self, index: int):
        path = self.files[index]
        points = to_z_up(load_points(path), self.vertical_axis)
        rng = np.random.default_rng(self.seed + index * 10007 + random.randint(0, 1_000_000))
        partial, target = make_masked_inpainting_sample(
            points, self.input_points, self.missing_points, rng
        )
        return torch.from_numpy(partial), torch.from_numpy(target), path.name
