from __future__ import annotations

from typing import Any, Dict, Optional


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def _fmt(value: Any, digits: int = 2) -> str:
    number = _num(value)
    if number is None:
        return "—"
    if digits == 0:
        return f"{round(number):,}"
    return f"{number:,.{digits}f}"


def _nested(data: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def _page_guidance(page: str) -> str:
    page = (page or "").lower()
    guides = {
        "index.html": "你可以从“数据上传与任务创建”开始，上传真实 PLY/XYZ/PCD 点云，再进入点云处理配置。",
        "upload.html": "上传页建议先确认点云坐标单位和高度轴，再填写品种、地块、采集日期与生育期后创建任务。",
        "config.html": "配置页建议先用 SOR + Voxel 的温和参数处理一次，再根据结果页的点数减少率与质量报告调整参数。",
        "result.html": "结果页建议先对比原始点云与处理后点云，再查看点数变化、株高、冠层宽度、体积、密度和质量提示。",
        "task.html": "任务中心可以查看 SQLite 中保存的历史任务，并进入结果、重新配置、导出或删除任务。",
        "compare.html": "多样本对比适合比较不同品种、地块或生育期任务；当前版本的 AI 重点解读单个真实任务。",
        "export.html": "报告导出页可以下载后端真实生成的 CSV；如需总结，可先让 AI 生成当前任务分析摘要。",
    }
    return guides.get(page, "你可以告诉我当前页面遇到的问题，或先选择一个任务，我会结合真实任务数据进行解释。")


def _task_context(task: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    task = task or {}
    summary = task.get("processedSummary") or task
    metrics = summary.get("metrics") or {}
    quality = task.get("qualityReport") or {}
    config = task.get("processConfig") or {}
    completion = task.get("completionReport") or {}
    completion_summary = task.get("completionSummary") or {}
    completion_metrics = completion_summary.get("metrics") or {}

    original_count = _num(task.get("pointCount"))
    final_count = _num(summary.get("pointCount"))
    reduction = _num(quality.get("totalReductionRate"))
    if reduction is None and original_count and final_count is not None:
        reduction = (original_count - final_count) / original_count * 100.0

    return {
        "task_id": task.get("taskId"),
        "status": task.get("status"),
        "file": task.get("originalFileName") or task.get("savedFileName"),
        "format": task.get("fileFormat"),
        "variety": task.get("variety"),
        "plot": task.get("plot"),
        "stage": task.get("stage"),
        "coordinate_unit": task.get("coordinateUnit") or "m",
        "vertical_axis": task.get("verticalAxis") or "Z",
        "original_count": original_count,
        "final_count": final_count,
        "after_denoise": _num(quality.get("afterDenoisePointCount")),
        "denoise_removed": _num(quality.get("denoiseRemovedCount")),
        "downsample_removed": _num(quality.get("downsampleRemovedCount")),
        "reduction": reduction,
        "processing_time": _num(quality.get("processingTimeSeconds")),
        "quality_level": quality.get("qualityLevel"),
        "warnings": quality.get("warnings") or [],
        "height_change": _num(quality.get("heightChangeRate")),
        "width_change": _num(quality.get("widthChangeRate")),
        "height": _num(metrics.get("height")),
        "width": _num(metrics.get("width")),
        "width_x": _num(metrics.get("widthX")),
        "width_y": _num(metrics.get("widthY")),
        "volume": _num(metrics.get("recommendedVolume")),
        "volume_unit": metrics.get("volumeUnit") or "",
        "bbox_volume": _num(metrics.get("volume")),
        "convex_volume": _num(metrics.get("convexHullVolume")),
        "occupied_volume": _num(metrics.get("occupiedVoxelVolume")),
        "density": _num(metrics.get("density")),
        "density_unit": metrics.get("densityUnit") or "",
        "spacing": _num(metrics.get("meanPointSpacing")),
        "spacing_unit": metrics.get("meanPointSpacingUnit") or "",
        "length_unit": metrics.get("lengthUnit") or "",
        "height_method": metrics.get("heightMethod") or "",
        "width_method": metrics.get("widthMethod") or "",
        "volume_method": metrics.get("volumeMethod") or "",
        "denoise": config.get("denoise"),
        "denoise_method": config.get("denoiseMethod"),
        "sor_neighbors": config.get("sorNeighbors"),
        "sor_std": config.get("sorStdRatio"),
        "ror_min": config.get("rorMinPoints"),
        "ror_radius_mm": config.get("rorRadiusMm"),
        "downsample": config.get("downsample"),
        "downsample_method": config.get("downsampleMethod"),
        "voxel_mm": config.get("voxelSizeMm"),
        "uniform_k": config.get("uniformEveryKPoints"),
        "completion_status": task.get("completionStatus"),
        "completion_model": completion.get("modelName"),
        "completion_paradigm": completion.get("trainingParadigm"),
        "completion_source_count": _num(completion.get("sourcePointCount")),
        "completion_predicted_count": _num(completion.get("predictedMissingPointCount")),
        "completion_total_count": _num(completion.get("completedPointCount")),
        "completion_proxy_chamfer": _num(completion.get("proxyChamfer")),
        "completion_time": _num(completion.get("inferenceTimeSeconds")),
        "completion_height": _num(completion_metrics.get("height")),
        "completion_width": _num(completion_metrics.get("width")),
        "completion_volume": _num(completion_metrics.get("recommendedVolume")),
    }


def _task_header(c: Dict[str, Any]) -> str:
    labels = [x for x in [c.get("variety"), c.get("plot"), c.get("stage")] if x]
    label_text = " / ".join(labels) if labels else "未填写完整样本标签"
    return (
        f"当前任务：{c.get('task_id') or '未选择'}\n"
        f"样本：{label_text}\n"
        f"文件：{c.get('file') or '—'}"
    )


def _processing_assessment(c: Dict[str, Any]) -> str:
    reduction = c.get("reduction")
    if reduction is None:
        return "当前任务还没有完整的点数变化数据。"
    if reduction < 5:
        return f"本次点数减少约 {_fmt(reduction, 2)}%，属于很轻的处理。"
    if reduction <= 25:
        return f"本次点数减少约 {_fmt(reduction, 2)}%，属于较温和的处理区间。"
    if reduction <= 50:
        return f"本次点数减少约 {_fmt(reduction, 2)}%，处理强度中等，建议结合处理前后点云检查细小叶片和穗部是否完整保留。"
    return f"本次点数减少约 {_fmt(reduction, 2)}%，处理强度偏高，建议重点检查是否存在过度去噪或体素尺寸过大的情况。"


def _parameter_text(c: Dict[str, Any]) -> str:
    parts = []
    if c.get("denoise"):
        if c.get("denoise_method") == "statistical":
            parts.append(f"SOR：邻域 {c.get('sor_neighbors') or '—'}，标准差倍数 {c.get('sor_std') or '—'}")
        elif c.get("denoise_method") == "radius":
            parts.append(f"ROR：最少邻居 {c.get('ror_min') or '—'}，半径 {c.get('ror_radius_mm') or '—'} mm")
    else:
        parts.append("去噪：关闭")
    if c.get("downsample"):
        if c.get("downsample_method") == "voxel":
            parts.append(f"Voxel：{c.get('voxel_mm') or '—'} mm")
        elif c.get("downsample_method") == "uniform":
            parts.append(f"Uniform：每 {c.get('uniform_k') or '—'} 点取 1 点")
    else:
        parts.append("下采样：关闭")
    return "；".join(parts)


def _quality_advice(c: Dict[str, Any]) -> str:
    notes = []
    reduction = c.get("reduction")
    h_change = abs(c.get("height_change") or 0)
    w_change = abs(c.get("width_change") or 0)

    if reduction is not None and reduction > 50:
        notes.append("点数减少较多；若主体结构有缺失，可增大 SOR 标准差倍数，或减小 Voxel 尺寸。")
    elif reduction is not None and reduction < 3:
        notes.append("点数变化很小；如果结果页仍能看到大量外围孤立噪声，可以适当增强去噪。")
    else:
        notes.append("当前点数减少幅度没有触发明显的强度警告。")

    if h_change > 10:
        notes.append(f"株高变化率约 {_fmt(c.get('height_change'), 2)}%，偏大，建议检查顶部或底部点是否被过度删除。")
    if w_change > 10:
        notes.append(f"宽度变化率约 {_fmt(c.get('width_change'), 2)}%，偏大，建议检查外围叶片是否被误删。")
    if c.get("warnings"):
        notes.append("系统质量提示：" + "；".join(str(x) for x in c["warnings"]))

    notes.append("参数是否最终合适仍应结合处理前后点云视觉对比和真实测量标定判断。")
    return "\n".join(f"- {note}" for note in notes)


def _summary(c: Dict[str, Any]) -> str:
    if c.get("status") != "processed":
        return (
            _task_header(c)
            + "\n\n当前任务尚未完成 Open3D 处理。建议先进入“点云处理配置”，完成去噪与下采样后再生成分析总结。"
        )

    warnings = "无明显质量警告" if not c.get("warnings") else "；".join(str(x) for x in c["warnings"])
    return (
        f"任务 {c.get('task_id')} 已完成 Open3D 点云预处理。"
        f"原始点云包含 {_fmt(c.get('original_count'), 0)} 个点，处理后保留 {_fmt(c.get('final_count'), 0)} 个点，"
        f"总减少率约 {_fmt(c.get('reduction'), 2)}%。"
        f"当前采用 {_parameter_text(c)}。"
        f"处理后株高估算为 {_fmt(c.get('height'), 2)} {c.get('length_unit') or ''}，"
        f"最大冠层宽度为 {_fmt(c.get('width'), 2)} {c.get('length_unit') or ''}，"
        f"推荐体积为 {_fmt(c.get('volume'), 3)} {c.get('volume_unit') or ''}，"
        f"点云体积密度为 {_fmt(c.get('density'), 3)} {c.get('density_unit') or ''}。"
        f"本次质量等级为 {c.get('quality_level') or '未评级'}，质量提示：{warnings}。"
        "上述表型属于基于三维点云的几何估算结果，正式科研分析仍建议结合人工实测进行标定与误差验证。"
    )


def answer_task_question(task: Optional[Dict[str, Any]], message: str, page: str = "") -> Dict[str, Any]:
    q = (message or "").strip().lower()
    c = _task_context(task)

    if any(key in q for key in ["平台能做什么", "这个平台", "平台功能", "有哪些功能", "能做什么"]):
        return {
            "answer": "麦穗智维目前可以完成真实点云上传、Open3D SOR/ROR 去噪、Voxel/Uniform 下采样、处理前后点云可视化、基础三维表型估算、SQLite 任务持久化、任务中心管理和 CSV 导出。V2.4 还加入 WheatPC-SSL 自监督点云补全接口：模型训练完成后可输出真实补全点云，并把补全报告继续提供给 AI 助手解读。",
            "taskFound": bool(task),
            "intent": "platform",
            "context": {"taskId": c.get("task_id")} if task else {},
        }
    if any(key in q for key in ["csv 里", "csv里", "导出什么", "导出结果", "报告导出"]):
        return {
            "answer": "报告导出会生成后端真实 CSV，包含任务与样本标签、坐标单位和高度轴、Open3D 处理参数、点数变化、处理耗时、质量等级与警告，以及株高、宽度、包围盒/凸包/体素体积、点云体积密度、最近邻间距等指标。",
            "taskFound": bool(task),
            "intent": "export",
            "context": {"taskId": c.get("task_id")} if task else {},
        }
    if any(key in q for key in ["任务中心怎么用", "任务中心有什么用"]):
        return {
            "answer": "任务中心直接读取 SQLite 历史任务，可以搜索和筛选任务、查看结果、重新配置、进入报告导出、选择多样本对比或删除任务。打开某个任务后，AI 助手会把它作为当前任务进行数据解读。",
            "taskFound": bool(task),
            "intent": "task_center",
            "context": {"taskId": c.get("task_id")} if task else {},
        }

    if not task:
        return {
            "answer": "当前没有读取到有效的后端任务。" + _page_guidance(page),
            "taskFound": False,
            "intent": "navigation",
            "context": {},
        }

    if not q:
        return {
            "answer": _task_header(c) + "\n\n你可以问我“解读当前结果”“参数是否合适”“株高怎么算”“生成分析总结”。",
            "taskFound": True,
            "intent": "overview",
            "context": c,
        }

    if any(key in q for key in ["生成分析总结", "生成总结", "分析总结", "报告摘要", "任务总结", "总结一下"]):
        answer = _summary(c)
        intent = "summary"
    elif any(key in q for key in ["当前结果", "处理得怎么样", "结果怎么样", "解读", "质量", "分析当前", "当前任务", "当前样本"]):
        if c.get("status") != "processed":
            answer = _task_header(c) + "\n\n当前任务尚未完成处理。" + _page_guidance("config.html")
        else:
            answer = (
                _task_header(c)
                + "\n\n"
                + _processing_assessment(c)
                + f"\n原始点数：{_fmt(c.get('original_count'), 0)}"
                + f"\n处理后点数：{_fmt(c.get('final_count'), 0)}"
                + f"\n处理耗时：{_fmt(c.get('processing_time'), 3)} s"
                + f"\n质量等级：{c.get('quality_level') or '未评级'}"
                + f"\n株高：{_fmt(c.get('height'), 2)} {c.get('length_unit') or ''}"
                + f"\n最大冠层宽度：{_fmt(c.get('width'), 2)} {c.get('length_unit') or ''}"
                + f"\n推荐体积：{_fmt(c.get('volume'), 3)} {c.get('volume_unit') or ''}"
                + "\n\n" + _quality_advice(c)
            )
        intent = "result_analysis"
    elif any(key in q for key in ["参数", "sor", "ror", "voxel", "体素", "下采样", "去噪", "怎么调", "合适吗", "优化"]):
        answer = (
            f"当前处理参数：{_parameter_text(c)}。\n"
            + _processing_assessment(c)
            + "\n\n参数建议：\n"
            + _quality_advice(c)
            + "\n\n通俗理解：SOR 负责找统计上不合群的杂点，ROR 负责找周围邻居太少的孤立点，Voxel 负责把过密点云按空间网格精简。"
        )
        intent = "parameter_advice"
    elif any(key in q for key in ["株高", "高度"]):
        answer = (
            f"当前任务株高估算为 {_fmt(c.get('height'), 2)} {c.get('length_unit') or ''}。"
            f"高度轴设置为 {c.get('vertical_axis')}，坐标单位为 {c.get('coordinate_unit')}。"
            f"当前计算口径：{c.get('height_method') or '基于点云高度分位数的稳健估算'}。"
            "它用于降低少量极端离群点对 max-min 高度的影响，但仍属于点云几何估算，需要用人工实测验证精度。"
        )
        intent = "height"
    elif any(key in q for key in ["冠层", "宽度", "width"]):
        answer = (
            f"当前最大冠层宽度为 {_fmt(c.get('width'), 2)} {c.get('length_unit') or ''}，"
            f"X 方向跨度 {_fmt(c.get('width_x'), 2)}，Y 方向跨度 {_fmt(c.get('width_y'), 2)} {c.get('length_unit') or ''}。"
            f"当前口径：{c.get('width_method') or '根据水平投影跨度估算'}。"
        )
        intent = "width"
    elif any(key in q for key in ["体积", "凸包", "包围盒", "占据体积"]):
        answer = (
            f"当前推荐体积：{_fmt(c.get('volume'), 3)} {c.get('volume_unit') or ''}。"
            f"包围盒体积：{_fmt(c.get('bbox_volume'), 3)}，凸包体积：{_fmt(c.get('convex_volume'), 3)}，"
            f"体素占据体积工程估算：{_fmt(c.get('occupied_volume'), 3)} {c.get('volume_unit') or ''}。"
            f"当前口径：{c.get('volume_method') or '多种几何体积指标综合展示'}。"
            "这些值反映点云空间占据情况，不等同于小麦真实生物材料体积。"
        )
        intent = "volume"
    elif any(key in q for key in ["密度", "点云密度", "最近邻", "间距"]):
        answer = (
            f"当前点云体积密度为 {_fmt(c.get('density'), 3)} {c.get('density_unit') or ''}，"
            f"平均最近邻间距为 {_fmt(c.get('spacing'), 4)} {c.get('spacing_unit') or ''}。"
            "这里的密度表示点云采样稠密程度，不是物理学上的质量密度。"
        )
        intent = "density"
    elif any(key in q for key in ["点数", "减少", "删了", "删除", "为什么变少", "变少"]):
        answer = (
            f"原始点数 {_fmt(c.get('original_count'), 0)}，去噪后 {_fmt(c.get('after_denoise'), 0)}，"
            f"最终 {_fmt(c.get('final_count'), 0)}。"
            f"其中去噪删除约 {_fmt(c.get('denoise_removed'), 0)} 点，下采样减少约 {_fmt(c.get('downsample_removed'), 0)} 点，"
            f"总减少率 {_fmt(c.get('reduction'), 2)}%。\n"
            + _processing_assessment(c)
            + "\n点数少并不一定更好，目标是降低噪声和冗余，同时保留麦穗、叶片和茎秆等主体结构。"
        )
        intent = "point_count"
    elif any(key in q for key in ["单位", "高度轴", "x轴", "y轴", "z轴", "坐标轴"]):
        answer = (
            f"当前任务坐标单位设置为 {c.get('coordinate_unit')}，高度轴设置为 {c.get('vertical_axis')}。"
            "系统会根据这两个设置换算株高、宽度、体积以及 ROR/Voxel 参数。"
            "如果单位或高度轴选错，后续表型数值会整体失真，因此正式样本应按采集设备或点云生成流程确认。"
        )
        intent = "coordinate"
    elif any(key in q for key in ["下一步", "怎么操作", "该干什么", "怎么用", "操作"]):
        answer = _page_guidance(page)
        if c.get("status") == "processed":
            answer += " 当前任务已经处理完成，可以继续查看结果、生成分析总结或进入报告导出。"
        intent = "navigation"
    elif any(key in q for key in ["open3d", "算法", "处理流程"]):
        answer = (
            f"当前任务的实际处理参数为：{_parameter_text(c)}。"
            "Open3D 在后端真正执行离群点去除和下采样，并把处理后的点云保存为 PLY。"
            "AI 助手读取的是 SQLite 中该任务真实保存的处理配置、质量报告和表型结果，而不是预先写死的示例数字。"
        )
        intent = "algorithm"
    else:
        answer = (
            "我已经读取到当前任务的真实后端数据，但这个问题不属于现有规则库的主要范围。"
            "你可以问：解读当前结果、当前参数是否合适、株高怎么计算、体积怎么看、为什么点数减少、生成分析总结。"
            "若已配置真实大模型 API，本问题会优先交由大模型结合当前任务上下文回答；API 不可用时自动退回本地规则。"
        )
        intent = "fallback"

    return {
        "answer": answer,
        "taskFound": True,
        "intent": intent,
        "context": {
            "taskId": c.get("task_id"),
            "status": c.get("status"),
            "qualityLevel": c.get("quality_level"),
            "originalPointCount": c.get("original_count"),
            "finalPointCount": c.get("final_count"),
            "totalReductionRate": c.get("reduction"),
        },
    }


def build_task_context(task: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Public, sanitized task context for the V2.3 LLM adapter."""
    return _task_context(task)
