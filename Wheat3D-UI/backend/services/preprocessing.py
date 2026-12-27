"""Professional Open3D preprocessing and calibrated engineering quality checks."""

from __future__ import annotations

from time import perf_counter
from typing import Any, Dict, Tuple

import open3d as o3d

from .phenotype import UNIT_TO_METER, build_point_summary


def _metric_change_rate(original: Dict[str, Any], current: Dict[str, Any], key: str) -> float:
    old = float((original.get("metrics") or {}).get(key) or 0)
    new = float((current.get("metrics") or {}).get(key) or 0)
    return round((new - old) / old * 100.0, 2) if old else 0.0


def _mm_to_raw(mm_value: float, coordinate_unit: str, raw_fallback: float) -> float:
    unit = str(coordinate_unit or "m").lower()
    scale_to_m = UNIT_TO_METER.get(unit)
    if scale_to_m is None:
        return float(raw_fallback)
    return (float(mm_value) / 1000.0) / scale_to_m


def preprocess_point_cloud(
    cloud: o3d.geometry.PointCloud,
    config: Any,
    original_summary: Dict[str, Any],
    coordinate_unit: str = "m",
    vertical_axis: str = "z",
    invalid_point_count: int = 0,
) -> Tuple[o3d.geometry.PointCloud, Dict[str, Any]]:
    start = perf_counter()
    working = cloud
    original_count = len(working.points)
    after_denoise_count = original_count
    process_steps = []
    algorithms = []

    if bool(config.denoise):
        method = str(config.denoiseMethod).lower()
        if method == "statistical":
            neighbors = max(3, min(int(config.sorNeighbors), max(original_count - 1, 3)))
            std_ratio = float(config.sorStdRatio)
            working, _ = working.remove_statistical_outlier(
                nb_neighbors=neighbors,
                std_ratio=std_ratio,
                print_progress=False,
            )
            process_steps.append(f"Open3D SOR(k={neighbors}, std={std_ratio:g})")
            algorithms.append(
                {
                    "stage": "denoise",
                    "method": "Open3D Statistical Outlier Removal",
                    "parameters": {"nbNeighbors": neighbors, "stdRatio": std_ratio},
                }
            )
        elif method == "radius":
            min_points = max(1, int(config.rorMinPoints))
            radius_raw = _mm_to_raw(
                float(config.rorRadiusMm), coordinate_unit, float(config.rorRadiusRaw)
            )
            working, _ = working.remove_radius_outlier(
                nb_points=min_points,
                radius=radius_raw,
                print_progress=False,
            )
            process_steps.append(
                f"Open3D ROR(n={min_points}, r={float(config.rorRadiusMm):g} mm)"
                if coordinate_unit != "unitless"
                else f"Open3D ROR(n={min_points}, r={radius_raw:g} raw)"
            )
            algorithms.append(
                {
                    "stage": "denoise",
                    "method": "Open3D Radius Outlier Removal",
                    "parameters": {
                        "minNeighborPoints": min_points,
                        "radiusRaw": radius_raw,
                        "radiusMm": float(config.rorRadiusMm) if coordinate_unit != "unitless" else None,
                    },
                }
            )
        else:
            raise ValueError("去噪方法仅支持 statistical 或 radius")
        after_denoise_count = len(working.points)

    if working.is_empty():
        raise ValueError("去噪后点云为空，请降低去噪强度或调整参数")

    after_downsample_count = after_denoise_count
    if bool(config.downsample):
        method = str(config.downsampleMethod).lower()
        if method == "voxel":
            voxel_raw = _mm_to_raw(
                float(config.voxelSizeMm), coordinate_unit, float(config.voxelSizeRaw)
            )
            working = working.voxel_down_sample(voxel_size=voxel_raw)
            process_steps.append(
                f"Open3D Voxel(voxel={float(config.voxelSizeMm):g} mm)"
                if coordinate_unit != "unitless"
                else f"Open3D Voxel(voxel={voxel_raw:g} raw)"
            )
            algorithms.append(
                {
                    "stage": "downsample",
                    "method": "Open3D Voxel Downsampling",
                    "parameters": {
                        "voxelSizeRaw": voxel_raw,
                        "voxelSizeMm": float(config.voxelSizeMm) if coordinate_unit != "unitless" else None,
                    },
                }
            )
        elif method == "uniform":
            every_k = max(1, int(config.uniformEveryKPoints))
            working = working.uniform_down_sample(every_k_points=every_k)
            process_steps.append(f"Open3D Uniform(k={every_k})")
            algorithms.append(
                {
                    "stage": "downsample",
                    "method": "Open3D Uniform Downsampling",
                    "parameters": {"everyKPoints": every_k},
                }
            )
        else:
            raise ValueError("下采样方法仅支持 voxel 或 uniform")
        after_downsample_count = len(working.points)

    if working.is_empty():
        raise ValueError("下采样后点云为空，请减小体素尺寸或降低采样间隔")

    current_summary = build_point_summary(working, coordinate_unit, vertical_axis)
    elapsed = perf_counter() - start
    final_count = int(current_summary["pointCount"])
    denoise_removed = max(original_count - after_denoise_count, 0)
    downsample_removed = max(after_denoise_count - final_count, 0)
    reduction_rate = round((original_count - final_count) / original_count * 100.0, 2)
    height_change = _metric_change_rate(original_summary, current_summary, "height")
    width_change = _metric_change_rate(original_summary, current_summary, "width")
    volume_change = _metric_change_rate(original_summary, current_summary, "recommendedVolume")

    warnings = []
    if reduction_rate > 80:
        warnings.append("总点数减少超过 80%，处理可能过强，建议降低去噪强度或减小体素尺寸。")
    elif reduction_rate > 60:
        warnings.append("总点数减少超过 60%，建议人工检查叶片、穗部和边缘结构是否被过度简化。")
    if final_count < 1000:
        warnings.append("处理后点数低于 1000，基础表型指标稳定性可能不足。")
    if abs(height_change) > 15:
        warnings.append("处理前后株高变化超过 15%，可能误删顶部或基部有效点。")
    if abs(width_change) > 15:
        warnings.append("处理前后冠层宽度变化超过 15%，建议检查边缘有效点是否被误删。")
    if bool(config.denoise) and denoise_removed == 0:
        warnings.append("当前去噪参数未移除点，可根据噪声情况适当加强。")

    if any("超过 80%" in text or "低于 1000" in text for text in warnings):
        quality_level = "高风险"
    elif warnings:
        quality_level = "需复核"
    else:
        quality_level = "正常"

    quality_report = {
        "engine": "Open3D",
        "coordinateUnit": coordinate_unit,
        "verticalAxis": str(vertical_axis).upper(),
        "originalPointCount": original_count,
        "validPointCount": original_count,
        "invalidPointCount": int(invalid_point_count or 0),
        "afterDenoisePointCount": after_denoise_count,
        "denoiseRemovedCount": denoise_removed,
        "afterDownsamplePointCount": after_downsample_count,
        "downsampleRemovedCount": downsample_removed,
        "finalPointCount": final_count,
        "totalReductionRate": reduction_rate,
        "heightChangeRate": height_change,
        "widthChangeRate": width_change,
        "recommendedVolumeChangeRate": volume_change,
        "processingTimeSeconds": round(elapsed, 4),
        "qualityLevel": quality_level,
        "warnings": warnings,
        "algorithms": algorithms,
        "processSteps": process_steps,
    }
    return working, quality_report
