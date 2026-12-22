"""FP16 conversion and post-training INT8 quantization of ONNX graphs."""

import importlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import onnx
from numpy.typing import NDArray
from PIL import Image, ImageOps

LETTERBOX_COLOR = (114, 114, 114)
# Only the weighted layers are quantized. The YOLO head concatenates pixel coordinates and class
# probabilities in one tensor: a single INT8 scale over both would round every score to zero.
QUANTIZED_OPERATORS = ["Conv", "Gemm", "MatMul"]


def convert_to_fp16(*, source_path: Path, output_path: Path) -> None:
    """Store weights and compute in FP16 while keeping FP32 inputs and outputs."""
    float16 = importlib.import_module("onnxruntime.transformers.float16")
    model = float16.convert_float_to_float16(onnx.load(source_path), keep_io_types=True)
    onnx.save(model, output_path)


def quantize_to_int8(
    *,
    source_path: Path,
    output_path: Path,
    frame_paths: tuple[Path, ...],
    input_name: str,
    input_size: tuple[int, int],
) -> None:
    """Static quantization: activation ranges come from the calibration frames."""
    quantization = importlib.import_module("onnxruntime.quantization")
    shape_inference = importlib.import_module("onnxruntime.quantization.shape_inference")
    # Folds constants and fuses batch norms so that every weight and bias can be quantized.
    prepared_path = source_path.with_name(f"{source_path.stem}-prepared.onnx")
    shape_inference.quant_pre_process(
        str(source_path),
        str(prepared_path),
        skip_symbolic_shape=True,
    )
    quantization.quantize_static(
        str(prepared_path),
        str(output_path),
        CalibrationFrameReader(
            frame_paths=frame_paths,
            input_name=input_name,
            input_size=input_size,
        ),
        quant_format=quantization.QuantFormat.QDQ,
        op_types_to_quantize=QUANTIZED_OPERATORS,
        per_channel=True,
        activation_type=quantization.QuantType.QUInt8,
        weight_type=quantization.QuantType.QInt8,
    )


class CalibrationFrameReader:
    """Feeds calibration frames to ONNX Runtime one at a time."""

    def __init__(
        self,
        *,
        frame_paths: tuple[Path, ...],
        input_name: str,
        input_size: tuple[int, int],
    ) -> None:
        self._frame_paths = frame_paths
        self._input_name = input_name
        self._input_size = input_size
        self._pending: Iterator[Path] = iter(frame_paths)

    def get_next(self) -> dict[str, NDArray[np.float32]] | None:
        frame_path = next(self._pending, None)
        if frame_path is None:
            return None
        return {self._input_name: image_tensor(frame_path, input_size=self._input_size)}

    def rewind(self) -> None:
        self._pending = iter(self._frame_paths)

    def set_range(self, start_index: int, end_index: int) -> None:
        self._pending = iter(self._frame_paths[start_index:end_index])

    def __len__(self) -> int:
        return len(self._frame_paths)

    def __iter__(self) -> Iterator[Any]:
        while (inputs := self.get_next()) is not None:
            yield inputs


def image_tensor(image_path: Path, *, input_size: tuple[int, int]) -> NDArray[np.float32]:
    """Letterbox an image into the (height, width) NCHW tensor expected by YOLO exports."""
    height, width = input_size
    with Image.open(image_path) as image:
        letterboxed = ImageOps.pad(
            image.convert("RGB"),
            (width, height),
            method=Image.Resampling.BILINEAR,
            color=LETTERBOX_COLOR,
        )
    pixels = np.asarray(letterboxed, dtype=np.float32) / 255.0

    return np.ascontiguousarray(pixels.transpose(2, 0, 1)[np.newaxis])
