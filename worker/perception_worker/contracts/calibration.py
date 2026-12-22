"""Strict contract for `calibration.json`, the manifest of a calibration dataset."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CalibrationSplit = Literal["train", "validation", "test"]


class CalibrationFrame(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    path: str = Field(min_length=1)
    sample_id: str = Field(min_length=1)
    split: CalibrationSplit
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    classes: tuple[str, ...]


class CalibrationManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_version: Literal["1"] = "1"
    dataset_version_id: str = Field(min_length=1)
    classes: tuple[str, ...] = Field(min_length=1)
    frames: tuple[CalibrationFrame, ...]
