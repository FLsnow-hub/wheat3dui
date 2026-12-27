"""Wheat3D V2.4 completion service.

This module is imported by FastAPI even when PyTorch is not installed. Torch is
loaded lazily so V2.4 can still provide Open3D/SQLite/AI features while the
completion environment is being prepared.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import open3d as o3d

from .phenotype import build_point_summary
from .pointcloud_io import save_point_cloud

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CHECKPOINT = BASE_DIR / "completion" / "checkpoints" / "wheatpc_ssl_best.pt"


def _torch_installed() -> bool:
    return importlib.util.find_spec("torch") is not None


def completion_status(checkpoint_path: Path | None = None) -> Dict[str, Any]:
    checkpoint = Path(checkpoint_path or DEFAULT_CHECKPOINT)
    torch_ok = _torch_installed()
    checkpoint_ok = checkpoint.exists() and checkpoint.is_file()
    status: Dict[str, Any] = {
        "engine": "WheatPC-SSL-MaskedInpainting",
        "paradigm": "self-supervised masked inpainting",
        "completeGroundTruthRequired": False,
        "torchInstalled": torch_ok,
        "checkpointExists": checkpoint_ok,
        "checkpoint": str(checkpoint),
        "ready": bool(torch_ok and checkpoint_ok),
        "device": None,
        "gpu": None,
        "trainingMeta": None,
    }

    if not torch_ok:
        status["message"] = "PyTorch 尚未安装；Open3D 其余功能不受影响"
        return status
    try:
        import torch
        status["device"] = "cuda" if torch.cuda.is_available() else "cpu"
        status["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        if checkpoint_ok:
            payload = torch.load(checkpoint, map_location="cpu", weights_only=False)
            status["trainingMeta"] = payload.get("training_meta") or {}
            status["modelConfig"] = payload.get("model_config") or {}
            status["message"] = "真实自监督补全模型已就绪"
        else:
            status["message"] = "PyTorch 已安装，但尚未找到训练后的 wheatpc_ssl_best.pt"
    except Exception as exc:
        status["ready"] = False
        status["message"] = f"补全模型状态读取失败：{exc}"
    return status


def _relative_change(before: Any, after: Any) -> float | None:
    try:
        before_f = float(before)
        after_f = float(after)
    except (TypeError, ValueError):
        return None
    if abs(before_f) < 1e-12:
        return None
    return round((after_f - before_f) / abs(before_f) * 100.0, 2)


def complete_point_cloud(
    processed_cloud: o3d.geometry.PointCloud,
    output_path: Path,
    coordinate_unit: str = "m",
    vertical_axis: str = "z",
    checkpoint_path: Path | None = None,
) -> Tuple[o3d.geometry.PointCloud, Dict[str, Any], Dict[str, Any]]:
    status = completion_status(checkpoint_path)
    if not status.get("ready"):
        raise RuntimeError(status.get("message") or "真实补全模型尚未就绪")

    from completion.runtime import infer_missing_points

    points = np.asarray(processed_cloud.points, dtype=np.float64)
    predicted, runtime_report = infer_missing_points(points, Path(checkpoint_path or DEFAULT_CHECKPOINT), vertical_axis=vertical_axis)

    completed = o3d.geometry.PointCloud()
    completed_points = np.vstack([points, predicted])
    completed.points = o3d.utility.Vector3dVector(completed_points)

    # Preserve source colors and highlight predicted points in gold. These
    # colors are visualization metadata; geometric metrics use coordinates only.
    if processed_cloud.has_colors():
        source_colors = np.asarray(processed_cloud.colors, dtype=np.float64)
    else:
        source_colors = np.tile(np.asarray([[0.18, 0.62, 0.24]], dtype=np.float64), (len(points), 1))
    predicted_colors = np.tile(np.asarray([[0.95, 0.68, 0.12]], dtype=np.float64), (len(predicted), 1))
    completed.colors = o3d.utility.Vector3dVector(np.vstack([source_colors, predicted_colors]))

    save_point_cloud(completed, output_path)
    before_summary = build_point_summary(processed_cloud, coordinate_unit, vertical_axis)
    after_summary = build_point_summary(completed, coordinate_unit, vertical_axis)

    bm = before_summary.get("metrics") or {}
    am = after_summary.get("metrics") or {}
    report = {
        **runtime_report,
        "sourcePointCount": int(len(points)),
        "predictedMissingPointCount": int(len(predicted)),
        "completedPointCount": int(len(completed_points)),
        "pointAdditionRate": round(len(predicted) / max(len(points), 1) * 100.0, 2),
        "heightChangeRate": _relative_change(bm.get("height"), am.get("height")),
        "widthChangeRate": _relative_change(bm.get("width"), am.get("width")),
        "recommendedVolumeChangeRate": _relative_change(bm.get("recommendedVolume"), am.get("recommendedVolume")),
        "visualizationNote": "原始/预处理点采用绿色系，模型预测缺失点采用金色标记",
        "scientificNote": "补全结果来自训练后的自监督模型推理；proxyChamfer 是对随机遮挡已观测区域的伪真值一致性指标，不代表未知真实缺失区域误差。",
    }
    return completed, after_summary, report
