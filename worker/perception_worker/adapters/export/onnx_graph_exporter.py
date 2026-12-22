"""Turn a registered PyTorch artifact into an FP32 ONNX graph."""

import importlib
import os
import pickle
import shutil
from pathlib import Path
from typing import Any

import torch
from torch import nn

from perception_worker.domain.model_export import ModelExportError

TINY_FEATURE_COUNT = 4


def export_fp32_graph(*, artifact_path: Path, output_path: Path) -> bool:
    """Write the ONNX graph and return whether the model takes images as input."""
    tiny_checkpoint = load_tiny_checkpoint(artifact_path)
    if tiny_checkpoint is not None:
        export_tiny_graph(checkpoint=tiny_checkpoint, output_path=output_path)
        return False

    export_yolo_graph(artifact_path=artifact_path, output_path=output_path)
    return True


def load_tiny_checkpoint(artifact_path: Path) -> dict[str, Any] | None:
    try:
        checkpoint = torch.load(artifact_path, map_location="cpu", weights_only=True)
    except (pickle.UnpicklingError, RuntimeError, EOFError):
        return None

    if isinstance(checkpoint, dict) and {"model_state_dict", "classes"} <= checkpoint.keys():
        return checkpoint
    return None


def export_tiny_graph(*, checkpoint: dict[str, Any], output_path: Path) -> None:
    model = nn.Linear(TINY_FEATURE_COUNT, len(checkpoint["classes"]))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    torch.onnx.export(
        model,
        (torch.zeros(1, TINY_FEATURE_COUNT),),
        output_path,
        input_names=["features"],
        output_names=["logits"],
        opset_version=17,
        dynamo=False,
    )


def export_yolo_graph(*, artifact_path: Path, output_path: Path) -> None:
    # The worker environment is locked: Ultralytics must not install packages on its own.
    os.environ["YOLO_AUTOINSTALL"] = "false"
    yolo_class = importlib.import_module("ultralytics").YOLO

    # Ultralytics writes next to the weights, so export from a private copy.
    weights_path = output_path.with_suffix(".pt")
    shutil.copyfile(artifact_path, weights_path)
    try:
        model = yolo_class(str(weights_path))
        exported_path = Path(
            model.export(format="onnx", simplify=False, dynamic=False, device="cpu", verbose=False)
        )
    except (pickle.UnpicklingError, EOFError, TypeError) as error:
        raise ModelExportError(f"model artifact is not a readable checkpoint: {error}") from error
    finally:
        weights_path.unlink(missing_ok=True)

    if exported_path != output_path:
        exported_path.replace(output_path)
