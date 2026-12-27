"""Inference runtime for WheatPC-SSL checkpoints."""
from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import torch

from .dataset import normalize_points, sample_fixed, make_masked_inpainting_sample, to_z_up, from_z_up
from .model import CompletionModelConfig, WheatPCSSLNet, chamfer_distance


@lru_cache(maxsize=2)
def _load_model_cached(checkpoint_text: str, mtime_ns: int, device_text: str):
    path = Path(checkpoint_text)
    device = torch.device(device_text)
    payload = torch.load(path, map_location=device, weights_only=False)
    config = CompletionModelConfig(**payload["model_config"])
    model = WheatPCSSLNet(config).to(device)
    model.load_state_dict(payload["model_state"])
    model.eval()
    return model, config, payload.get("training_meta") or {}


def choose_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_model(checkpoint_path: Path):
    checkpoint_path = Path(checkpoint_path).resolve()
    device = choose_device()
    return (*_load_model_cached(str(checkpoint_path), checkpoint_path.stat().st_mtime_ns, str(device)), device)


def infer_missing_points(points: np.ndarray, checkpoint_path: Path, vertical_axis: str = "z", seed: int = 42) -> Tuple[np.ndarray, Dict[str, Any]]:
    started = time.perf_counter()
    points = np.asarray(points, dtype=np.float32)
    points = points[np.isfinite(points).all(axis=1)]
    if len(points) < 256:
        raise ValueError("点云点数过少，无法执行补全")

    model, config, training_meta, device = load_model(checkpoint_path)
    points_z = to_z_up(points, vertical_axis)
    normalized, center, scale = normalize_points(points_z)
    rng = np.random.default_rng(seed)
    model_input = sample_fixed(normalized, config.input_points, rng)
    tensor = torch.from_numpy(model_input).unsqueeze(0).to(device)

    with torch.no_grad():
        pred = model(tensor)[0].detach().cpu().numpy()
    pred = pred * scale + center.reshape(1, 3)
    pred = from_z_up(pred, vertical_axis)
    pred = pred[np.isfinite(pred).all(axis=1)]

    # Self-supervised proxy validation on the same observed partial cloud.
    pseudo_partial, pseudo_target = make_masked_inpainting_sample(
        points_z, config.input_points, config.missing_points, np.random.default_rng(seed + 1)
    )
    with torch.no_grad():
        p_in = torch.from_numpy(pseudo_partial).unsqueeze(0).to(device)
        p_target = torch.from_numpy(pseudo_target).unsqueeze(0).to(device)
        p_pred = model(p_in)
        proxy_cd = float(chamfer_distance(p_pred, p_target).item())

    elapsed = time.perf_counter() - started
    report = {
        "modelName": training_meta.get("modelName", "WheatPC-SSL-MaskedInpainting"),
        "trainingParadigm": training_meta.get("trainingParadigm", "self-supervised masked inpainting"),
        "completeGroundTruthUsed": bool(training_meta.get("completeGroundTruthUsed", False)),
        "checkpoint": str(Path(checkpoint_path).resolve()),
        "device": str(device),
        "gpu": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
        "torchVersion": torch.__version__,
        "modelInputPointCount": config.input_points,
        "verticalAxisRuntime": str(vertical_axis or "z").upper(),
        "predictedMissingPointCount": int(len(pred)),
        "proxyChamfer": round(proxy_cd, 6),
        "proxyChamferMeaning": "对已观测点云随机遮挡区域的自监督伪真值 Chamfer，仅用于模型内部一致性检查，不等同于真实缺失区域误差",
        "trainingMeta": training_meta,
        "inferenceTimeSeconds": round(elapsed, 4),
    }
    return pred.astype(np.float64), report
