"""Train WheatPC-SSL using only partial wheat point clouds.

Example:
python -m completion.train_self_supervised --train-dir completion/data/train --epochs 100
"""
from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from .dataset import SelfSupervisedWheatDataset, list_pointcloud_files
from .model import CompletionModelConfig, WheatPCSSLNet, chamfer_distance


def split_files(files, val_ratio: float, seed: int):
    files = list(files)
    rng = random.Random(seed)
    rng.shuffle(files)
    if len(files) < 5:
        return files, []
    val_count = max(1, int(round(len(files) * val_ratio)))
    return files[val_count:], files[:val_count]


def parse_args():
    parser = argparse.ArgumentParser(description="Wheat3D V2.4 self-supervised point-cloud completion training")
    parser.add_argument("--train-dir", type=Path, default=Path("completion/data/train"))
    parser.add_argument("--val-dir", type=Path, default=Path("completion/data/val"))
    parser.add_argument("--checkpoint", type=Path, default=Path("completion/checkpoints/wheatpc_ssl_best.pt"))
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--input-points", type=int, default=2048)
    parser.add_argument("--missing-points", type=int, default=1024)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--workers", type=int, default=0, help="Windows建议0")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--val-ratio", type=float, default=0.1)
    parser.add_argument("--vertical-axis", choices=["x", "y", "z"], default="z", help="训练点云统一高度轴")
    return parser.parse_args()


def evaluate(model, loader, device):
    if loader is None:
        return None
    model.eval()
    losses = []
    with torch.no_grad():
        for partial, target, _ in loader:
            partial = partial.to(device, non_blocking=True)
            target = target.to(device, non_blocking=True)
            pred = model(partial)
            losses.append(float(chamfer_distance(pred, target).item()))
    return float(np.mean(losses)) if losses else None


def main():
    args = parse_args()
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    random.seed(args.seed)

    train_files = list_pointcloud_files(args.train_dir)
    explicit_val = list_pointcloud_files(args.val_dir)
    if not train_files:
        raise SystemExit(f"No training point clouds found under: {args.train_dir}")

    if explicit_val:
        val_files = explicit_val
    else:
        train_files, val_files = split_files(train_files, args.val_ratio, args.seed)

    if len(train_files) < 20:
        print(f"[WARN] Only {len(train_files)} training clouds found. A real wheat model normally needs much more data.")

    config = CompletionModelConfig(
        input_points=args.input_points,
        missing_points=args.missing_points,
        coarse_points=args.missing_points // 4,
        grid_size=2,
    )

    train_ds = SelfSupervisedWheatDataset(train_files, config.input_points, config.missing_points, args.seed, args.vertical_axis)
    val_ds = SelfSupervisedWheatDataset(val_files, config.input_points, config.missing_points, args.seed + 999, args.vertical_axis) if val_files else None
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=args.workers, drop_last=False, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=args.workers, drop_last=False, pin_memory=True) if val_ds else None

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")
    if device.type == "cuda":
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    model = WheatPCSSLNet(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1), eta_min=args.lr * 0.05)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_metric = float("inf")
    args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
    history = []
    started = time.perf_counter()

    for epoch in range(1, args.epochs + 1):
        model.train()
        running = []
        for partial, target, _ in train_loader:
            partial = partial.to(device, non_blocking=True)
            target = target.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=(device.type == "cuda")):
                pred = model(partial)
                loss = chamfer_distance(pred, target)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            scaler.step(optimizer)
            scaler.update()
            running.append(float(loss.item()))
        scheduler.step()

        train_loss = float(np.mean(running)) if running else float("nan")
        val_loss = evaluate(model, val_loader, device)
        metric = val_loss if val_loss is not None else train_loss
        history.append({"epoch": epoch, "trainChamfer": train_loss, "valChamfer": val_loss})
        print(f"Epoch {epoch:03d}/{args.epochs} | train CD={train_loss:.6f} | val CD={val_loss if val_loss is not None else 'n/a'}")

        if metric < best_metric:
            best_metric = metric
            checkpoint = {
                "model_state": model.state_dict(),
                "model_config": config.to_dict(),
                "training_meta": {
                    "modelName": "WheatPC-SSL-MaskedInpainting",
                    "trainingParadigm": "self-supervised masked inpainting",
                    "completeGroundTruthUsed": False,
                    "trainCloudCount": len(train_files),
                    "valCloudCount": len(val_files),
                    "bestProxyChamfer": best_metric,
                    "epoch": epoch,
                    "trainedAt": datetime.now().isoformat(timespec="seconds"),
                    "device": str(device),
                    "torchVersion": torch.__version__,
                    "verticalAxisTraining": args.vertical_axis.upper(),
                },
            }
            torch.save(checkpoint, args.checkpoint)

    elapsed = time.perf_counter() - started
    log_path = args.checkpoint.with_suffix(".training.json")
    log_path.write_text(json.dumps({"history": history, "elapsedSeconds": elapsed}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Best checkpoint: {args.checkpoint}")
    print(f"Best proxy Chamfer: {best_metric:.6f}")
    print(f"Elapsed: {elapsed/60:.1f} min")


if __name__ == "__main__":
    main()
