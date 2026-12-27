from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
import csv
import shutil
import uuid

import numpy as np
import open3d as o3d
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import (
    DB_PATH,
    database_status,
    delete_task as db_delete_task,
    get_task as db_get_task,
    init_database,
    list_tasks as db_list_tasks,
    save_task,
)
from services import (
    build_point_summary,
    load_point_cloud,
    preprocess_point_cloud,
    save_point_cloud,
    answer_with_llm,
    public_assistant_status,
    build_comparison,
    completion_status,
    complete_point_cloud,
)


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
EXPORT_DIR = BASE_DIR / "exports"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)
init_database()


app = FastAPI(
    title="Wheat3D Backend",
    description="麦穗智维后端服务：Open3D 点云预处理、WheatPC-SSL 自监督补全、表型估算、SQLite 任务管理、任务感知 AI 助手、多样本后端对比与导出接口",
    version="2.4.0",
)

FRONTEND_ORIGINS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:5501",
    "http://localhost:5501",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AssistantHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1800)


class AssistantChatRequest(BaseModel):
    taskId: Optional[str] = None
    message: str = Field(min_length=1, max_length=3000)
    page: str = Field(default="", max_length=100)
    history: List[AssistantHistoryItem] = Field(default_factory=list, max_length=8)




class CompletionRunRequest(BaseModel):
    taskId: str


class CompareRequest(BaseModel):
    taskIds: List[str] = Field(min_length=2, max_length=8)

    def unique_task_ids(self) -> List[str]:
        result: List[str] = []
        seen = set()
        for value in self.taskIds:
            task_id = str(value or "").strip()
            if task_id and task_id not in seen:
                seen.add(task_id)
                result.append(task_id)
        return result


class ProcessConfig(BaseModel):
    taskId: str

    denoise: bool = True
    denoiseMethod: Literal["statistical", "radius"] = "statistical"
    denoiseStrength: Literal["low", "mid", "high"] = "mid"
    sorNeighbors: int = Field(default=20, ge=3, le=500)
    sorStdRatio: float = Field(default=2.0, gt=0.0, le=20.0)
    rorMinPoints: int = Field(default=8, ge=1, le=500)
    rorRadiusMm: float = Field(default=10.0, gt=0.0, le=1_000_000.0)
    rorRadiusRaw: float = Field(default=0.01, gt=0.0, le=1000.0)

    downsample: bool = True
    downsampleMethod: Literal["voxel", "uniform"] = "voxel"
    downsampleLevel: Literal["fine", "mid", "coarse"] = "mid"
    voxelSizeMm: float = Field(default=3.0, gt=0.0, le=1_000_000.0)
    voxelSizeRaw: float = Field(default=0.003, gt=0.0, le=1000.0)
    uniformEveryKPoints: int = Field(default=2, ge=1, le=10000)
    targetPoints: Optional[int] = Field(default=None, ge=100, le=10_000_000)

    # V2.4 completion is a separately trained self-supervised model. These
    # fields record whether completion was requested; actual inference is
    # exposed through /api/completion/run so preprocessing never fails merely
    # because a checkpoint has not been trained yet.
    completion: bool = False
    completionModel: str = "wheatpc_ssl"


def make_task_id() -> str:
    today = datetime.now().strftime("%Y%m%d")
    short_id = uuid.uuid4().hex[:6].upper()
    return f"WHEAT-{today}-{short_id}"


def get_file_format(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return {
        ".ply": "PLY",
        ".xyz": "XYZ",
        ".pcd": "PCD",
    }.get(suffix, "UNKNOWN")


def get_nested(data: Dict[str, Any], *keys: str, default: Any = "") -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def require_task(task_id: str) -> Dict[str, Any]:
    task = db_get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _safe_delete_file(path_value: Any, allowed_parent: Path) -> bool:
    if not path_value:
        return False
    path = Path(str(path_value))
    if not _is_within(path, allowed_parent) or not path.exists() or not path.is_file():
        return False
    path.unlink()
    return True


def _processed_media_type(file_path: Path) -> str:
    if file_path.suffix.lower() in {".xyz", ".txt"}:
        return "text/plain; charset=utf-8"
    return "application/octet-stream"


@app.get("/", include_in_schema=False)
def root():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=500, detail="前端首页文件不存在")
    return FileResponse(index_file)


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "message": "Wheat3D backend service is healthy",
        "version": "2.4.0",
        "comparison": {"mode": "sqlite-backend", "endpoint": "/api/compare", "exportEndpoint": "/api/compare/export"},
        "completion": {**completion_status(), "runEndpoint": "/api/completion/run", "statusEndpoint": "/api/completion/status"},
        "assistant": {**public_assistant_status(), "endpoint": "/api/assistant/chat", "statusEndpoint": "/api/assistant/status"},
        "processingEngine": {
            "name": "Open3D",
            "version": o3d.__version__,
            "algorithms": ["SOR", "ROR", "Voxel Downsampling", "Uniform Downsampling"],
        },
        "database": database_status(),
    }


@app.post("/api/upload")
async def upload_pointcloud(
    file: UploadFile = File(...),
    variety: str = Form(""),
    plot: str = Form(""),
    collectDate: str = Form(""),
    stage: str = Form(""),
    note: str = Form(""),
    coordinateUnit: Literal["m", "cm", "mm", "unitless"] = Form("m"),
    verticalAxis: Literal["x", "y", "z"] = Form("z"),
) -> Dict[str, Any]:
    original_name = file.filename or "unknown"
    file_format = get_file_format(original_name)

    if file_format not in {"PLY", "XYZ", "PCD"}:
        raise HTTPException(status_code=400, detail="文件格式不支持，请上传 .ply、.xyz 或 .pcd 文件")

    task_id = make_task_id()
    suffix = Path(original_name).suffix.lower()
    saved_name = f"{task_id}{suffix}"
    saved_path = UPLOAD_DIR / saved_name

    try:
        with saved_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"文件保存失败：{exc}") from exc

    try:
        cloud, input_quality = load_point_cloud(saved_path, file_format)
        summary = build_point_summary(cloud, coordinateUnit, verticalAxis)
        parse_status = "success"
        parse_message = f"点云已由 Open3D 解析，共 {summary['pointCount']} 个有效点"
    except Exception as exc:
        summary = {
            "pointCount": 0,
            "bounds": None,
            "dimensions": None,
            "center": None,
            "metrics": None,
            "percentiles": None,
        }
        input_quality = {
            "reader": "Open3D",
            "validPointCount": 0,
            "invalidPointCount": 0,
            "hasColors": False,
            "fileFormat": file_format,
        }
        parse_status = "failed"
        parse_message = str(exc)

    task = {
        "taskId": task_id,
        "originalFileName": original_name,
        "savedFileName": saved_name,
        "fileFormat": file_format,
        "savedPath": str(saved_path),
        "variety": variety,
        "plot": plot,
        "collectDate": collectDate,
        "stage": stage,
        "note": note,
        "coordinateUnit": coordinateUnit,
        "verticalAxis": verticalAxis.upper(),
        "coordinateSystem": summary.get("coordinateSystem") if isinstance(summary, dict) else None,
        "createdAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "uploaded",
        "parseStatus": parse_status,
        "parseMessage": parse_message,
        "processingEngine": {"name": "Open3D", "version": o3d.__version__},
        "inputQuality": input_quality,
        "processedPath": None,
        "processConfig": None,
        "processedSummary": None,
        "qualityReport": None,
        "processSteps": [],
        "processedAt": None,
        "completionStatus": "not_run",
        "completionPath": None,
        "completionSummary": None,
        "completionReport": None,
        "completedAt": None,
        **summary,
    }
    task = save_task(task)
    return {"success": parse_status == "success", "message": parse_message, "task": task}


@app.post("/api/process")
def process_pointcloud(config: ProcessConfig) -> Dict[str, Any]:
    task = require_task(config.taskId)
    if task.get("parseStatus") != "success":
        raise HTTPException(status_code=400, detail="任务点云未成功解析，无法处理")

    file_path = Path(str(task.get("savedPath", "")))
    file_format = str(task.get("fileFormat", ""))
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="原始点云文件不存在")

    try:
        cloud, input_quality = load_point_cloud(file_path, file_format)
        coordinate_unit = str(task.get("coordinateUnit") or "m").lower()
        vertical_axis = str(task.get("verticalAxis") or "Z").lower()
        original_summary = build_point_summary(cloud, coordinate_unit, vertical_axis)
        processed_cloud, quality_report = preprocess_point_cloud(
            cloud=cloud,
            config=config,
            original_summary=original_summary,
            coordinate_unit=coordinate_unit,
            vertical_axis=vertical_axis,
            invalid_point_count=int(input_quality.get("invalidPointCount") or 0),
        )
        processed_summary = build_point_summary(processed_cloud, coordinate_unit, vertical_axis)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Open3D 点云处理失败：{exc}") from exc

    output_file = OUTPUT_DIR / f"{config.taskId}_processed.ply"
    try:
        old_processed = task.get("processedPath")
        save_point_cloud(processed_cloud, output_file)
        if old_processed and Path(str(old_processed)) != output_file:
            _safe_delete_file(old_processed, OUTPUT_DIR)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"处理后点云保存失败：{exc}") from exc

    task.update(
        {
            **original_summary,
            "status": "processed",
            "processingEngine": {"name": "Open3D", "version": o3d.__version__},
            "coordinateUnit": coordinate_unit,
            "verticalAxis": vertical_axis.upper(),
            "coordinateSystem": processed_summary.get("coordinateSystem"),
            "inputQuality": input_quality,
            "processedPath": str(output_file),
            "processConfig": config.model_dump(),
            "processedSummary": processed_summary,
            "qualityReport": quality_report,
            "processSteps": quality_report["processSteps"],
            "processedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    save_task(task)

    original_count = int(quality_report["originalPointCount"])
    current_count = int(quality_report["finalPointCount"])
    return {
        "success": True,
        "message": "Open3D 专业点云处理完成",
        "taskId": config.taskId,
        "processingEngine": {"name": "Open3D", "version": o3d.__version__},
        "originalPointCount": original_count,
        "afterDenoisePointCount": quality_report["afterDenoisePointCount"],
        "currentPointCount": current_count,
        "pointChangeRate": round((current_count - original_count) / original_count * 100.0, 2)
        if original_count
        else 0.0,
        "processSteps": quality_report["processSteps"],
        "processedFile": str(output_file),
        "processedSummary": processed_summary,
        "qualityReport": quality_report,
    }


@app.get("/api/completion/status")
def get_completion_status() -> Dict[str, Any]:
    return {
        "success": True,
        "version": "2.4.0",
        **completion_status(),
    }


@app.post("/api/completion/run")
def run_completion(payload: CompletionRunRequest) -> Dict[str, Any]:
    task = require_task(payload.taskId)
    processed_path = task.get("processedPath")
    if not processed_path:
        raise HTTPException(status_code=400, detail="请先完成 Open3D 预处理，再运行无监督补全")

    path = Path(str(processed_path))
    if not path.exists():
        raise HTTPException(status_code=404, detail="处理后点云文件不存在")

    model_status = completion_status()
    if not model_status.get("ready"):
        task["completionStatus"] = "not_ready"
        task["completionMessage"] = model_status.get("message")
        save_task(task)
        raise HTTPException(status_code=409, detail=model_status.get("message") or "补全模型尚未就绪")

    try:
        processed_cloud, _ = load_point_cloud(path, "PLY")
        output_file = OUTPUT_DIR / f"{payload.taskId}_completed.ply"
        old_completion = task.get("completionPath")
        _, completion_summary, completion_report = complete_point_cloud(
            processed_cloud=processed_cloud,
            output_path=output_file,
            coordinate_unit=str(task.get("coordinateUnit") or "m").lower(),
            vertical_axis=str(task.get("verticalAxis") or "Z").lower(),
        )
        if old_completion and Path(str(old_completion)) != output_file:
            _safe_delete_file(old_completion, OUTPUT_DIR)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"自监督点云补全失败：{exc}") from exc

    task.update(
        {
            "completionStatus": "completed",
            "completionMessage": "WheatPC-SSL 自监督补全完成",
            "completionPath": str(output_file),
            "completionSummary": completion_summary,
            "completionReport": completion_report,
            "completedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    save_task(task)
    return {
        "success": True,
        "version": "2.4.0",
        "message": "WheatPC-SSL 自监督补全完成",
        "taskId": payload.taskId,
        "completionSummary": completion_summary,
        "completionReport": completion_report,
        "completedFile": str(output_file),
    }


@app.get("/api/assistant/status")
def assistant_status() -> Dict[str, Any]:
    return {
        "success": True,
        "version": "2.4.0",
        **public_assistant_status(),
    }


@app.post("/api/assistant/chat")
def assistant_chat(payload: AssistantChatRequest) -> Dict[str, Any]:
    task = db_get_task(payload.taskId) if payload.taskId else None
    result = answer_with_llm(
        task,
        payload.message,
        payload.page,
        [item.model_dump() for item in payload.history],
    )
    return {
        "success": True,
        "version": "2.4.0",
        **result,
    }


@app.post("/api/compare")
def compare_tasks(payload: CompareRequest) -> Dict[str, Any]:
    task_ids = payload.unique_task_ids()
    if len(task_ids) < 2:
        raise HTTPException(status_code=400, detail="请至少选择 2 个不同任务进行对比")

    tasks: List[Dict[str, Any]] = []
    missing: List[str] = []
    for task_id in task_ids:
        task = db_get_task(task_id)
        if task is None:
            missing.append(task_id)
        else:
            tasks.append(task)

    if missing:
        raise HTTPException(status_code=404, detail=f"以下任务不存在或已被删除：{'、'.join(missing)}")

    result = build_comparison(tasks)
    return {
        "success": True,
        "version": "2.4.0",
        "dataSource": "SQLite",
        "selectedTaskIds": task_ids,
        **result,
    }


@app.post("/api/compare/export")
def export_comparison_csv(payload: CompareRequest):
    task_ids = payload.unique_task_ids()
    if len(task_ids) < 2:
        raise HTTPException(status_code=400, detail="请至少选择 2 个不同任务进行导出")

    tasks: List[Dict[str, Any]] = []
    missing: List[str] = []
    for task_id in task_ids:
        task = db_get_task(task_id)
        if task is None:
            missing.append(task_id)
        else:
            tasks.append(task)
    if missing:
        raise HTTPException(status_code=404, detail=f"以下任务不存在或已被删除：{'、'.join(missing)}")

    comparison = build_comparison(tasks)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    export_path = EXPORT_DIR / f"wheat3d_compare_{timestamp}.csv"
    fieldnames = [
        "排序", "任务编号", "原始文件名", "品种", "地块", "采集日期", "生育期", "状态", "分析依据",
        "坐标单位", "高度轴", "原始点数", "当前点数", "点数减少率_%", "处理耗时_s", "质量等级",
        "株高", "长度单位", "最大冠层宽度", "X跨度", "Y跨度", "Z跨度",
        "推荐体积", "体积单位", "凸包体积", "体素占据体积", "点云体积密度", "密度单位",
        "平均最近邻间距", "间距单位", "质量警告",
    ]
    with export_path.open("w", encoding="utf-8-sig", newline="") as file_handle:
        writer = csv.DictWriter(file_handle, fieldnames=fieldnames)
        writer.writeheader()
        for index, item in enumerate(comparison["items"], start=1):
            metrics = item.get("metrics") or {}
            writer.writerow({
                "排序": index,
                "任务编号": item.get("taskId", ""),
                "原始文件名": item.get("originalFileName", ""),
                "品种": item.get("variety", ""),
                "地块": item.get("plot", ""),
                "采集日期": item.get("collectDate", ""),
                "生育期": item.get("stage", ""),
                "状态": item.get("status", ""),
                "分析依据": "处理后点云" if item.get("analysisBasis") == "processed" else "原始点云",
                "坐标单位": item.get("coordinateUnit", ""),
                "高度轴": item.get("verticalAxis", ""),
                "原始点数": item.get("originalPointCount", ""),
                "当前点数": item.get("currentPointCount", ""),
                "点数减少率_%": item.get("reductionRate", ""),
                "处理耗时_s": item.get("processingTimeSeconds", ""),
                "质量等级": item.get("qualityLevel", ""),
                "株高": metrics.get("height", ""),
                "长度单位": metrics.get("lengthUnit", ""),
                "最大冠层宽度": metrics.get("width", ""),
                "X跨度": metrics.get("widthX", ""),
                "Y跨度": metrics.get("widthY", ""),
                "Z跨度": metrics.get("widthZ", ""),
                "推荐体积": metrics.get("recommendedVolume", ""),
                "体积单位": metrics.get("volumeUnit", ""),
                "凸包体积": metrics.get("convexHullVolume", ""),
                "体素占据体积": metrics.get("occupiedVoxelVolume", ""),
                "点云体积密度": metrics.get("density", ""),
                "密度单位": metrics.get("densityUnit", ""),
                "平均最近邻间距": metrics.get("meanPointSpacing", ""),
                "间距单位": metrics.get("spacingUnit", ""),
                "质量警告": "；".join(item.get("qualityWarnings") or []),
            })

    return FileResponse(path=export_path, media_type="text/csv", filename=export_path.name)


@app.get("/api/tasks")
def list_tasks() -> Dict[str, Any]:
    tasks = db_list_tasks()
    return {"total": len(tasks), "tasks": tasks}


@app.get("/api/tasks/{task_id}")
def get_task(task_id: str) -> Dict[str, Any]:
    return require_task(task_id)


@app.get("/api/tasks/{task_id}/preview/{variant}", response_class=Response)
def cloud_preview(task_id: str, variant: Literal["raw", "processed", "completed"]):
    """Small XYZRGB preview for the browser, including binary PLY and PCD inputs."""
    task = require_task(task_id)
    key = {"raw": "savedPath", "processed": "processedPath", "completed": "completionPath"}[variant]
    path = Path(task.get(key) or "")
    root = UPLOAD_DIR if variant == "raw" else OUTPUT_DIR
    if not path.is_file() or not _is_within(path, root):
        raise HTTPException(status_code=404, detail="该点云文件暂不可用")
    try:
        cloud, _ = load_point_cloud(path)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail="无法读取该点云") from exc
    points = np.asarray(cloud.points)
    # Keep the payload below 1.2 MB. Center before converting georeferenced
    # positions to float32. All variants use the raw task's origin and scale.
    count = min(len(points), 48000)
    indices = np.linspace(0, len(points) - 1, count, dtype=np.intp)
    origin = task.get("center") or {}
    data = np.empty((count, 6), dtype="<f4")
    data[:, :3] = points[indices] - [origin.get(axis, 0) for axis in "xyz"]
    data[:, 3:] = np.asarray(cloud.colors)[indices] if cloud.has_colors() else -1
    return Response(data.tobytes(), media_type="application/octet-stream",
                    headers={"Cache-Control": "no-store"})


@app.get("/api/export/{task_id}")
def export_task_csv(task_id: str):
    task = require_task(task_id)
    original_summary = task
    current_summary = task.get("processedSummary") or task
    export_path = EXPORT_DIR / f"{task_id}_result.csv"
    process_steps = task.get("processSteps") or []
    process_config = task.get("processConfig") or {}
    quality = task.get("qualityReport") or {}
    engine = task.get("processingEngine") or {}

    row = {
        "任务编号": task.get("taskId", ""),
        "原始文件名": task.get("originalFileName", ""),
        "保存文件名": task.get("savedFileName", ""),
        "文件格式": task.get("fileFormat", ""),
        "品种": task.get("variety", ""),
        "地块": task.get("plot", ""),
        "采集日期": task.get("collectDate", ""),
        "生育期": task.get("stage", ""),
        "备注": task.get("note", ""),
        "坐标单位": task.get("coordinateUnit", "m"),
        "高度轴": task.get("verticalAxis", "Z"),
        "创建时间": task.get("createdAt", ""),
        "处理时间": task.get("processedAt", ""),
        "任务状态": task.get("status", ""),
        "解析状态": task.get("parseStatus", ""),
        "解析说明": task.get("parseMessage", ""),
        "处理引擎": engine.get("name", ""),
        "处理引擎版本": engine.get("version", ""),
        "原始点数": task.get("pointCount", ""),
        "去噪后点数": quality.get("afterDenoisePointCount", ""),
        "当前点数": current_summary.get("pointCount", ""),
        "去噪删除点数": quality.get("denoiseRemovedCount", ""),
        "下采样删除点数": quality.get("downsampleRemovedCount", ""),
        "总减少比例_%": quality.get("totalReductionRate", ""),
        "处理耗时_s": quality.get("processingTimeSeconds", ""),
        "质量等级": quality.get("qualityLevel", ""),
        "质量警告": "；".join(quality.get("warnings") or []),
        "非法坐标点数": quality.get("invalidPointCount", ""),
        "株高变化率_%": quality.get("heightChangeRate", ""),
        "宽度变化率_%": quality.get("widthChangeRate", ""),
        "推荐体积变化率_%": quality.get("recommendedVolumeChangeRate", ""),
        "处理流程": "；".join(process_steps),
        "是否去噪": process_config.get("denoise", ""),
        "去噪方法": process_config.get("denoiseMethod", ""),
        "SOR邻域点数": process_config.get("sorNeighbors", ""),
        "SOR标准差倍数": process_config.get("sorStdRatio", ""),
        "ROR最少邻居数": process_config.get("rorMinPoints", ""),
        "ROR搜索半径_mm": process_config.get("rorRadiusMm", ""),
        "是否下采样": process_config.get("downsample", ""),
        "下采样方法": process_config.get("downsampleMethod", ""),
        "体素尺寸_mm": process_config.get("voxelSizeMm", ""),
        "均匀采样间隔": process_config.get("uniformEveryKPoints", ""),
        "原始X范围": get_nested(original_summary, "dimensions", "spanX"),
        "原始Y范围": get_nested(original_summary, "dimensions", "spanY"),
        "原始Z范围": get_nested(original_summary, "dimensions", "spanZ"),
        "当前X范围": get_nested(current_summary, "dimensions", "spanX"),
        "当前Y范围": get_nested(current_summary, "dimensions", "spanY"),
        "当前Z范围": get_nested(current_summary, "dimensions", "spanZ"),
        "株高估算": get_nested(current_summary, "metrics", "height"),
        "X方向跨度": get_nested(current_summary, "metrics", "widthX"),
        "Y方向跨度": get_nested(current_summary, "metrics", "widthY"),
        "Z方向跨度": get_nested(current_summary, "metrics", "widthZ"),
        "冠层最大宽度": get_nested(current_summary, "metrics", "width"),
        "长度单位": get_nested(current_summary, "metrics", "lengthUnit"),
        "包围盒体积": get_nested(current_summary, "metrics", "volume"),
        "凸包体积": get_nested(current_summary, "metrics", "convexHullVolume"),
        "体素占据体积_工程估算": get_nested(current_summary, "metrics", "occupiedVoxelVolume"),
        "推荐体积": get_nested(current_summary, "metrics", "recommendedVolume"),
        "体积单位": get_nested(current_summary, "metrics", "volumeUnit"),
        "点云体积密度": get_nested(current_summary, "metrics", "density"),
        "密度单位": get_nested(current_summary, "metrics", "densityUnit"),
        "平均最近邻间距": get_nested(current_summary, "metrics", "meanPointSpacing"),
        "平均最近邻间距单位": get_nested(current_summary, "metrics", "meanPointSpacingUnit"),
        "株高计算方法": get_nested(current_summary, "metrics", "heightMethod"),
        "宽度计算方法": get_nested(current_summary, "metrics", "widthMethod"),
        "体积计算方法": get_nested(current_summary, "metrics", "volumeMethod"),
        "密度计算方法": get_nested(current_summary, "metrics", "densityMethod"),
        "中心点X": get_nested(current_summary, "center", "x"),
        "中心点Y": get_nested(current_summary, "center", "y"),
        "中心点Z": get_nested(current_summary, "center", "z"),
        "补全状态": task.get("completionStatus", ""),
        "补全时间": task.get("completedAt", ""),
        "补全模型": get_nested(task, "completionReport", "modelName"),
        "自监督范式": get_nested(task, "completionReport", "trainingParadigm"),
        "是否使用完整真值训练": get_nested(task, "completionReport", "completeGroundTruthUsed"),
        "补全前点数": get_nested(task, "completionReport", "sourcePointCount"),
        "预测缺失点数": get_nested(task, "completionReport", "predictedMissingPointCount"),
        "补全后点数": get_nested(task, "completionReport", "completedPointCount"),
        "补全点数增加率_%": get_nested(task, "completionReport", "pointAdditionRate"),
        "补全代理Chamfer": get_nested(task, "completionReport", "proxyChamfer"),
        "补全耗时_s": get_nested(task, "completionReport", "inferenceTimeSeconds"),
        "补全后株高": get_nested(task, "completionSummary", "metrics", "height"),
        "补全后冠层宽度": get_nested(task, "completionSummary", "metrics", "width"),
        "补全后推荐体积": get_nested(task, "completionSummary", "metrics", "recommendedVolume"),
        "原始文件路径": task.get("savedPath", ""),
        "处理后文件路径": task.get("processedPath", ""),
        "补全后文件路径": task.get("completionPath", ""),
    }

    with export_path.open("w", encoding="utf-8-sig", newline="") as file_handle:
        writer = csv.DictWriter(file_handle, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)

    return FileResponse(path=export_path, media_type="text/csv", filename=export_path.name)


@app.get("/api/tasks/{task_id}/raw-file")
def get_raw_pointcloud_file(task_id: str):
    task = require_task(task_id)
    file_path = Path(str(task.get("savedPath", "")))
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="原始点云文件不存在")
    return FileResponse(
        path=file_path,
        media_type=_processed_media_type(file_path),
        filename=task.get("originalFileName") or file_path.name,
    )


@app.get("/api/tasks/{task_id}/processed-file")
def get_processed_pointcloud_file(task_id: str):
    task = require_task(task_id)
    processed_path = task.get("processedPath")
    if not processed_path:
        raise HTTPException(status_code=400, detail="当前任务尚未生成处理后点云")

    file_path = Path(str(processed_path))
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="处理后点云文件不存在")

    return FileResponse(
        path=file_path,
        media_type=_processed_media_type(file_path),
        filename=file_path.name,
    )


@app.get("/api/tasks/{task_id}/completed-file")
def get_completed_pointcloud_file(task_id: str):
    task = require_task(task_id)
    completion_path = task.get("completionPath")
    if not completion_path:
        raise HTTPException(status_code=400, detail="当前任务尚未生成补全点云")
    file_path = Path(str(completion_path))
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="补全点云文件不存在")
    return FileResponse(
        path=file_path,
        media_type=_processed_media_type(file_path),
        filename=file_path.name,
    )


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: str) -> Dict[str, Any]:
    task = require_task(task_id)
    deleted_files: List[str] = []

    if _safe_delete_file(task.get("savedPath"), UPLOAD_DIR):
        deleted_files.append("原始点云")
    if _safe_delete_file(task.get("processedPath"), OUTPUT_DIR):
        deleted_files.append("处理后点云")
    if _safe_delete_file(task.get("completionPath"), OUTPUT_DIR):
        deleted_files.append("补全后点云")

    export_path = EXPORT_DIR / f"{task_id}_result.csv"
    if _safe_delete_file(export_path, EXPORT_DIR):
        deleted_files.append("CSV 导出文件")

    if not db_delete_task(task_id):
        raise HTTPException(status_code=500, detail="数据库任务记录删除失败")

    return {
        "success": True,
        "message": "任务已删除",
        "taskId": task_id,
        "deletedFiles": deleted_files,
    }

# Render single-service deployment: serve frontend and API from the same origin.
# This mount is intentionally registered after all /api routes.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

