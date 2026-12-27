"""Point-cloud input/output helpers for Open3D.

PLY and PCD are read through Open3D so ASCII and binary files are both
supported. XYZ text files are parsed explicitly to tolerate whitespace,
commas, comments, and optional RGB columns.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import open3d as o3d


def _normalize_colors(values: np.ndarray) -> np.ndarray:
    colors = values.astype(np.float64, copy=False)
    if colors.size == 0:
        return colors
    if float(np.nanmax(colors)) > 1.0:
        colors = colors / 255.0
    return np.clip(colors, 0.0, 1.0)


def _read_xyz_text(file_path: Path) -> Tuple[o3d.geometry.PointCloud, Dict[str, Any]]:
    points = []
    colors = []
    invalid_rows = 0

    text = file_path.read_text(encoding="utf-8", errors="ignore")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.replace(",", " ").split()
        if len(parts) < 3:
            invalid_rows += 1
            continue
        try:
            xyz = [float(parts[0]), float(parts[1]), float(parts[2])]
        except ValueError:
            invalid_rows += 1
            continue
        if not np.isfinite(xyz).all():
            invalid_rows += 1
            continue
        points.append(xyz)

        if len(parts) >= 6:
            try:
                rgb = [float(parts[3]), float(parts[4]), float(parts[5])]
                colors.append(rgb if np.isfinite(rgb).all() else [0.2, 0.65, 0.25])
            except ValueError:
                colors.append([0.2, 0.65, 0.25])

    if not points:
        raise ValueError("XYZ 文件中没有有效三维坐标")

    point_array = np.asarray(points, dtype=np.float64)
    cloud = o3d.geometry.PointCloud()
    cloud.points = o3d.utility.Vector3dVector(point_array)

    if len(colors) == len(points) and colors:
        cloud.colors = o3d.utility.Vector3dVector(
            _normalize_colors(np.asarray(colors, dtype=np.float64))
        )

    return cloud, {
        "reader": "Wheat3D XYZ parser",
        "inputRowCount": len(points) + invalid_rows,
        "validPointCount": len(points),
        "invalidPointCount": invalid_rows,
        "hasColors": cloud.has_colors(),
    }


def load_point_cloud(
    file_path: Path, file_format: str | None = None
) -> Tuple[o3d.geometry.PointCloud, Dict[str, Any]]:
    """Load and sanitize a PLY, PCD, or XYZ point cloud."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"点云文件不存在：{path}")

    fmt = (file_format or path.suffix.lstrip(".")).upper()
    if fmt == "XYZ":
        cloud, report = _read_xyz_text(path)
    elif fmt in {"PLY", "PCD"}:
        cloud = o3d.io.read_point_cloud(
            str(path), remove_nan_points=True, remove_infinite_points=True
        )
        if cloud.is_empty():
            raise ValueError(f"{fmt} 文件未解析到有效点云")
        report = {
            "reader": "Open3D",
            "inputRowCount": len(cloud.points),
            "validPointCount": len(cloud.points),
            "invalidPointCount": 0,
            "hasColors": cloud.has_colors(),
        }
    else:
        raise ValueError("当前仅支持 PLY、PCD 和 XYZ 点云")

    points = np.asarray(cloud.points)
    finite_mask = np.isfinite(points).all(axis=1)
    invalid_count = int((~finite_mask).sum())
    if invalid_count:
        indexes = np.flatnonzero(finite_mask).tolist()
        cloud = cloud.select_by_index(indexes)

    if cloud.is_empty():
        raise ValueError("清理非法坐标后点云为空")

    report["validPointCount"] = len(cloud.points)
    report["invalidPointCount"] = int(report.get("invalidPointCount", 0)) + invalid_count
    report["hasColors"] = cloud.has_colors()
    report["fileFormat"] = fmt
    return cloud, report


def point_cloud_to_points(cloud: o3d.geometry.PointCloud) -> np.ndarray:
    points = np.asarray(cloud.points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or len(points) == 0:
        raise ValueError("点云中没有有效的 Nx3 坐标")
    return points


def save_point_cloud(cloud: o3d.geometry.PointCloud, file_path: Path) -> None:
    """Save a processed cloud, preferring binary compressed PLY."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()

    if suffix == ".ply":
        # ASCII PLY keeps colors and remains directly readable by the current
        # browser-side preview parser. For very large production datasets this
        # can later be changed to binary PLY plus a binary WebGL loader.
        ok = o3d.io.write_point_cloud(
            str(path), cloud, write_ascii=True, compressed=False, print_progress=False
        )
    elif suffix in {".xyz", ".xyzn", ".xyzrgb", ".pcd"}:
        ok = o3d.io.write_point_cloud(str(path), cloud, print_progress=False)
    else:
        raise ValueError(f"不支持的输出格式：{suffix}")

    if not ok or not path.exists():
        raise IOError(f"处理后点云保存失败：{path}")
