"""Calibrated geometry and lightweight phenotype summaries for Wheat3D V2.1.1.

The module keeps raw coordinate extents for traceability, while converting
length/volume outputs according to the coordinate unit selected at upload.
These are geometric estimates, not automatically equivalent to agronomic
ground-truth measurements.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
import open3d as o3d


UNIT_TO_METER = {
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
}
AXIS_TO_INDEX = {"x": 0, "y": 1, "z": 2}


def _safe_round(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def coordinate_meta(coordinate_unit: str = "m", vertical_axis: str = "z") -> Dict[str, Any]:
    unit = str(coordinate_unit or "m").lower()
    axis = str(vertical_axis or "z").lower()
    if unit not in {*UNIT_TO_METER.keys(), "unitless"}:
        unit = "m"
    if axis not in AXIS_TO_INDEX:
        axis = "z"

    scale_to_m = UNIT_TO_METER.get(unit)
    return {
        "coordinateUnit": unit,
        "verticalAxis": axis.upper(),
        "scaleToMeter": scale_to_m,
        "physicalUnitKnown": scale_to_m is not None,
        "lengthDisplayUnit": "cm" if scale_to_m is not None else "coord",
        "volumeDisplayUnit": "L" if scale_to_m is not None else "coord³",
        "densityDisplayUnit": "点/L" if scale_to_m is not None else "点/coord³",
    }


def _convert_length_to_cm(raw_value: float, scale_to_m: float | None) -> float:
    return float(raw_value) * scale_to_m * 100.0 if scale_to_m is not None else float(raw_value)


def _convert_volume_to_l(raw_value: float, scale_to_m: float | None) -> float:
    return float(raw_value) * (scale_to_m ** 3) * 1000.0 if scale_to_m is not None else float(raw_value)


def _occupied_voxel_volume(
    points: np.ndarray,
    mean_spacing_raw: float | None,
    scale_to_m: float | None,
) -> Tuple[float | None, float | None, int | None]:
    """Estimate occupied volume with an automatically chosen engineering voxel.

    This value is intentionally reported as an estimate. The voxel edge uses
    max(2 * mean nearest-neighbour spacing, bounding-box diagonal / 250), which
    keeps the estimate data-adaptive without claiming biological ground truth.
    """
    if len(points) < 2:
        return None, None, None

    spans = points.max(axis=0) - points.min(axis=0)
    diagonal = float(np.linalg.norm(spans))
    if diagonal <= 0:
        return None, None, None

    spacing = float(mean_spacing_raw or 0.0)
    voxel_raw = max(spacing * 2.0, diagonal / 250.0, np.finfo(float).eps)
    origin = points.min(axis=0)
    grid = np.floor((points - origin) / voxel_raw).astype(np.int64)
    unique_count = int(np.unique(grid, axis=0).shape[0])
    raw_volume = unique_count * (voxel_raw ** 3)
    return _convert_volume_to_l(raw_volume, scale_to_m), voxel_raw, unique_count


def build_point_summary(
    cloud: o3d.geometry.PointCloud,
    coordinate_unit: str = "m",
    vertical_axis: str = "z",
) -> Dict[str, Any]:
    points = np.asarray(cloud.points, dtype=np.float64)
    if len(points) == 0:
        raise ValueError("点云为空，无法计算几何指标")

    meta = coordinate_meta(coordinate_unit, vertical_axis)
    scale_to_m = meta["scaleToMeter"]
    axis_index = AXIS_TO_INDEX[meta["verticalAxis"].lower()]
    horizontal_indexes = [idx for idx in (0, 1, 2) if idx != axis_index]

    minimum = points.min(axis=0)
    maximum = points.max(axis=0)
    spans = maximum - minimum
    center = (minimum + maximum) / 2.0

    height_values = points[:, axis_index]
    p5_height, p95_height = np.percentile(height_values, [5, 95])
    robust_height_raw = max(float(p95_height - p5_height), 0.0)
    horizontal_raw = [float(spans[idx]) for idx in horizontal_indexes]
    crown_width_raw = max(horizontal_raw) if horizontal_raw else 0.0

    # Robust AABB volume uses P5-P95 only on the selected vertical axis.
    bbox_volume_raw = robust_height_raw
    for idx in horizontal_indexes:
        bbox_volume_raw *= float(spans[idx])
    bbox_volume_raw = max(float(bbox_volume_raw), 0.0)

    mean_spacing_raw = None
    if len(points) >= 2:
        try:
            distances = np.asarray(cloud.compute_nearest_neighbor_distance())
            if len(distances):
                mean_spacing_raw = float(np.mean(distances))
        except Exception:
            mean_spacing_raw = None

    convex_hull_volume = None
    if len(points) >= 4:
        try:
            hull, _ = cloud.compute_convex_hull(joggle_inputs=True)
            hull_volume_raw = float(hull.get_volume())
            if np.isfinite(hull_volume_raw):
                convex_hull_volume = _convert_volume_to_l(hull_volume_raw, scale_to_m)
        except Exception:
            convex_hull_volume = None

    occupied_volume, occupied_voxel_raw, occupied_voxel_count = _occupied_voxel_volume(
        points, mean_spacing_raw, scale_to_m
    )

    bbox_volume = _convert_volume_to_l(bbox_volume_raw, scale_to_m)
    density_denominator = convex_hull_volume if convex_hull_volume not in (None, 0) else bbox_volume
    point_density = float(len(points)) / density_denominator if density_denominator and density_denominator > 0 else 0.0

    length_unit = meta["lengthDisplayUnit"]
    volume_unit = meta["volumeDisplayUnit"]
    density_unit = meta["densityDisplayUnit"]

    span_display = [_convert_length_to_cm(value, scale_to_m) for value in spans]
    height_display = _convert_length_to_cm(robust_height_raw, scale_to_m)
    width_display = _convert_length_to_cm(crown_width_raw, scale_to_m)
    spacing_display = (
        _convert_length_to_cm(mean_spacing_raw, scale_to_m)
        if mean_spacing_raw is not None
        else None
    )

    recommended_volume = convex_hull_volume if convex_hull_volume is not None else bbox_volume
    recommended_method = "Open3D 三维凸包体积" if convex_hull_volume is not None else "P5-P95 轴对齐包围盒近似"

    return {
        "pointCount": int(len(points)),
        "coordinateSystem": meta,
        "bounds": {
            "minX": _safe_round(minimum[0]),
            "maxX": _safe_round(maximum[0]),
            "minY": _safe_round(minimum[1]),
            "maxY": _safe_round(maximum[1]),
            "minZ": _safe_round(minimum[2]),
            "maxZ": _safe_round(maximum[2]),
        },
        "dimensions": {
            "spanX": _safe_round(spans[0]),
            "spanY": _safe_round(spans[1]),
            "spanZ": _safe_round(spans[2]),
        },
        "dimensionsDisplay": {
            "spanX": round(span_display[0], 3),
            "spanY": round(span_display[1], 3),
            "spanZ": round(span_display[2], 3),
            "unit": length_unit,
        },
        "center": {
            "x": _safe_round(center[0]),
            "y": _safe_round(center[1]),
            "z": _safe_round(center[2]),
        },
        "metrics": {
            "height": round(height_display, 2),
            "width": round(width_display, 2),
            "widthX": round(span_display[0], 2),
            "widthY": round(span_display[1], 2),
            "widthZ": round(span_display[2], 2),
            "horizontalAxes": ["XYZ"[idx] for idx in horizontal_indexes],
            "verticalAxis": meta["verticalAxis"],
            "lengthUnit": length_unit,
            "volume": round(bbox_volume, 3),
            "convexHullVolume": round(convex_hull_volume, 3) if convex_hull_volume is not None else None,
            "occupiedVoxelVolume": round(occupied_volume, 3) if occupied_volume is not None else None,
            "occupiedVoxelSizeRaw": round(float(occupied_voxel_raw), 8) if occupied_voxel_raw is not None else None,
            "occupiedVoxelCount": occupied_voxel_count,
            "recommendedVolume": round(recommended_volume, 3) if recommended_volume is not None else None,
            "volumeUnit": volume_unit,
            "density": round(point_density, 3),
            "densityUnit": density_unit,
            "meanPointSpacing": round(spacing_display, 5) if spacing_display is not None else None,
            "meanPointSpacingUnit": length_unit,
            "heightMethod": f"{meta['verticalAxis']}轴 P5-P95 稳健高度估算",
            "widthMethod": f"垂直于 {meta['verticalAxis']} 轴的两个方向最大跨度",
            "volumeMethod": "P5-P95 轴对齐包围盒近似",
            "convexHullVolumeMethod": "Open3D 三维凸包体积",
            "occupiedVoxelVolumeMethod": "自适应体素占据体积工程估算（用于结构比较，非生物实体真体积）",
            "recommendedVolumeMethod": recommended_method,
            "densityMethod": f"有效点数 / {'凸包体积' if convex_hull_volume is not None else '包围盒体积'}（{density_unit}）",
        },
        "percentiles": {
            "p5HeightAxis": _safe_round(p5_height),
            "p95HeightAxis": _safe_round(p95_height),
            # Compatibility fields for earlier pages/tasks.
            "p5Z": _safe_round(np.percentile(points[:, 2], 5)),
            "p95Z": _safe_round(np.percentile(points[:, 2], 95)),
        },
    }
