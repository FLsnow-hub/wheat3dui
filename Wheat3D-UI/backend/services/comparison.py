"""Backend-driven multi-sample comparison utilities for Wheat3D V2.2.

All comparison values are derived from persisted SQLite task documents.  The
module deliberately separates cross-sectional comparison from longitudinal
trend interpretation so the UI does not over-claim agronomic growth when the
selected tasks belong to different varieties/plots or lack comparable dates.
"""

from __future__ import annotations

from datetime import datetime
from statistics import mean
from typing import Any, Dict, Iterable, List, Optional, Tuple


STAGE_ORDER = ["苗期", "分蘖期", "拔节期", "孕穗期", "抽穗期", "开花期", "灌浆期", "成熟期"]


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _nested(data: Dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _metric_source(task: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    processed = task.get("processedSummary")
    if isinstance(processed, dict) and processed.get("metrics"):
        return processed, "processed"
    return task, "raw"


def _reduction_rate(task: Dict[str, Any], current_count: Optional[float]) -> Optional[float]:
    quality = task.get("qualityReport") or {}
    direct = _number(quality.get("totalReductionRate"))
    if direct is not None:
        return direct
    raw = _number(task.get("pointCount"))
    if raw and raw > 0 and current_count is not None:
        return round((raw - current_count) / raw * 100.0, 2)
    return None


def _date_key(task: Dict[str, Any]) -> Tuple[int, str]:
    value = str(task.get("collectDate") or "").strip()
    if value:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
            try:
                dt = datetime.strptime(value, fmt)
                return (0, dt.strftime("%Y-%m-%d"))
            except ValueError:
                pass
    created = str(task.get("createdAt") or "")
    return (1, created)


def _stage_index(stage: str) -> int:
    try:
        return STAGE_ORDER.index(stage)
    except ValueError:
        return len(STAGE_ORDER) + 1


def build_comparison_item(task: Dict[str, Any]) -> Dict[str, Any]:
    source, basis = _metric_source(task)
    metrics = source.get("metrics") or {}
    quality = task.get("qualityReport") or {}
    original_count = _number(task.get("pointCount"))
    current_count = _number(source.get("pointCount") or task.get("pointCount"))

    recommended_volume = _number(metrics.get("recommendedVolume"))
    if recommended_volume is None:
        recommended_volume = _number(metrics.get("convexHullVolume"))
    if recommended_volume is None:
        recommended_volume = _number(metrics.get("volume"))

    length_unit = str(metrics.get("lengthUnit") or "cm")
    volume_unit = str(metrics.get("volumeUnit") or "L")
    density_unit = str(metrics.get("densityUnit") or "")
    coordinate_unit = str(task.get("coordinateUnit") or "legacy")
    vertical_axis = str(task.get("verticalAxis") or "Z").upper()
    coordinate_system = source.get("coordinateSystem") or task.get("coordinateSystem") or {}
    physical_known = coordinate_system.get("physicalUnitKnown")
    if physical_known is None:
        physical_known = coordinate_unit in {"m", "cm", "mm"}

    warnings = list(quality.get("warnings") or [])
    legacy = not bool(task.get("coordinateUnit")) or not bool(metrics.get("recommendedVolume"))
    if legacy:
        warnings.append("该任务来自较早版本，部分校准指标可能缺失，已使用可用字段兼容比较。")

    return {
        "taskId": task.get("taskId"),
        "originalFileName": task.get("originalFileName") or task.get("savedFileName") or "",
        "variety": task.get("variety") or "",
        "plot": task.get("plot") or "",
        "collectDate": task.get("collectDate") or "",
        "stage": task.get("stage") or "",
        "createdAt": task.get("createdAt") or "",
        "updatedAt": task.get("updatedAt") or task.get("processedAt") or task.get("createdAt") or "",
        "status": task.get("status") or "unknown",
        "analysisBasis": basis,
        "coordinateUnit": coordinate_unit,
        "verticalAxis": vertical_axis,
        "physicalUnitKnown": bool(physical_known),
        "originalPointCount": int(original_count) if original_count is not None else None,
        "currentPointCount": int(current_count) if current_count is not None else None,
        "reductionRate": _reduction_rate(task, current_count),
        "processingTimeSeconds": _number(quality.get("processingTimeSeconds")),
        "qualityLevel": quality.get("qualityLevel") or ("未评估" if basis == "raw" else "—"),
        "qualityWarnings": warnings,
        "metrics": {
            "height": _number(metrics.get("height")),
            "width": _number(metrics.get("width")),
            "widthX": _number(metrics.get("widthX")),
            "widthY": _number(metrics.get("widthY")),
            "widthZ": _number(metrics.get("widthZ")),
            "recommendedVolume": recommended_volume,
            "convexHullVolume": _number(metrics.get("convexHullVolume")),
            "occupiedVoxelVolume": _number(metrics.get("occupiedVoxelVolume")),
            "density": _number(metrics.get("density")),
            "meanPointSpacing": _number(metrics.get("meanPointSpacing")),
            "lengthUnit": length_unit,
            "volumeUnit": volume_unit,
            "densityUnit": density_unit,
            "spacingUnit": metrics.get("meanPointSpacingUnit") or length_unit,
            "recommendedVolumeMethod": metrics.get("recommendedVolumeMethod") or metrics.get("volumeMethod") or "",
            "heightMethod": metrics.get("heightMethod") or "",
            "widthMethod": metrics.get("widthMethod") or "",
        },
    }


def _metric_summary(items: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    values: List[Tuple[float, str]] = []
    for item in items:
        value = _number(_nested(item, "metrics", key))
        if value is not None:
            values.append((value, str(item.get("taskId") or "")))
    if not values:
        return {"count": 0, "min": None, "max": None, "average": None, "minTaskId": None, "maxTaskId": None}
    minimum = min(values, key=lambda pair: pair[0])
    maximum = max(values, key=lambda pair: pair[0])
    return {
        "count": len(values),
        "min": round(minimum[0], 4),
        "max": round(maximum[0], 4),
        "average": round(mean(pair[0] for pair in values), 4),
        "minTaskId": minimum[1],
        "maxTaskId": maximum[1],
    }


def _stage_span(items: List[Dict[str, Any]]) -> str:
    stages = [str(item.get("stage") or "") for item in items if item.get("stage")]
    if not stages:
        return "未填写"
    ordered = sorted(set(stages), key=_stage_index)
    return ordered[0] if len(ordered) == 1 else f"{ordered[0]} → {ordered[-1]}"


def _same_nonempty(items: List[Dict[str, Any]], key: str) -> bool:
    values = {str(item.get(key) or "").strip() for item in items}
    return len(values) == 1 and "" not in values


def _trend_statements(ordered: List[Dict[str, Any]], longitudinal: bool) -> List[str]:
    if len(ordered) < 2:
        return ["当前选择任务不足，无法形成变化分析。"]

    first, last = ordered[0], ordered[-1]
    statements: List[str] = []
    prefix = "同一品种/地块的所选时间序列中" if longitudinal else "本次横向比较中"

    for key, label, unit_key in (
        ("height", "株高估算", "lengthUnit"),
        ("width", "最大冠层宽度", "lengthUnit"),
        ("recommendedVolume", "推荐体积", "volumeUnit"),
    ):
        a = _number(_nested(first, "metrics", key))
        b = _number(_nested(last, "metrics", key))
        if a is None or b is None:
            continue
        unit = str(_nested(last, "metrics", unit_key) or "")
        delta = b - a
        sign = "+" if delta > 0 else ""
        if longitudinal:
            statements.append(f"{prefix}，从首个任务到末个任务的{label}变化 {sign}{delta:.2f} {unit}。")
        else:
            statements.append(f"{prefix}，首末排序任务的{label}差值为 {sign}{delta:.2f} {unit}；该差值不等同于单株生长量。")

    if not statements:
        statements.append("所选任务可用表型指标不足，暂无法计算首末差值。")
    return statements


def build_comparison(tasks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    task_list = list(tasks)
    items = [build_comparison_item(task) for task in task_list]
    items.sort(key=lambda item: (_date_key(item), _stage_index(str(item.get("stage") or ""))))

    same_variety = _same_nonempty(items, "variety")
    same_plot = _same_nonempty(items, "plot")
    dated_count = sum(1 for item in items if item.get("collectDate"))
    distinct_dates = len({item.get("collectDate") for item in items if item.get("collectDate")})
    longitudinal = same_variety and same_plot and dated_count == len(items) and distinct_dates >= 2
    all_processed = all(item.get("analysisBasis") == "processed" for item in items)
    all_physical = all(bool(item.get("physicalUnitKnown")) for item in items)
    vertical_axes = sorted({str(item.get("verticalAxis") or "") for item in items})

    warnings: List[str] = []
    if not all_processed:
        warnings.append("所选任务中包含尚未完成 Open3D 处理的任务，这些任务使用原始点云几何指标参与比较。")
    if not all_physical:
        warnings.append("至少一个任务未声明物理坐标单位，涉及 cm/L 的跨样本数值请谨慎解释。")
    if len(vertical_axes) > 1:
        warnings.append("所选任务使用了不同的高度轴，株高与冠层宽度的横向解释需确认采集坐标系一致。")
    if not same_variety or not same_plot:
        warnings.append("所选任务并非同一品种且同一地块，系统按横向样本比较处理，不将差值表述为单一群体的生长变化。")
    if same_variety and same_plot and not longitudinal:
        warnings.append("任务品种与地块一致，但采集日期不足或重复，暂不判定为完整时间序列长势变化。")

    summary = {
        "taskCount": len(items),
        "processedCount": sum(1 for item in items if item.get("analysisBasis") == "processed"),
        "sameVariety": same_variety,
        "samePlot": same_plot,
        "allProcessed": all_processed,
        "physicalComparable": all_physical and len(vertical_axes) == 1,
        "longitudinalComparable": longitudinal,
        "comparisonMode": "longitudinal" if longitudinal else "cross-sectional",
        "stageSpan": _stage_span(items),
        "verticalAxes": vertical_axes,
        "metrics": {
            "height": _metric_summary(items, "height"),
            "width": _metric_summary(items, "width"),
            "recommendedVolume": _metric_summary(items, "recommendedVolume"),
            "density": _metric_summary(items, "density"),
            "meanPointSpacing": _metric_summary(items, "meanPointSpacing"),
        },
    }

    trend = {
        "mode": summary["comparisonMode"],
        "orderedTaskIds": [item.get("taskId") for item in items],
        "statements": _trend_statements(items, longitudinal),
    }

    return {
        "items": items,
        "summary": summary,
        "trend": trend,
        "warnings": warnings,
    }
