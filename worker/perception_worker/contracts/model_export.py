"""Strict contracts for model exports consumed by the worker."""

from pydantic import BaseModel, ConfigDict, Field

from perception_worker.contracts.mobile_benchmark import ExportFormat, ExportPrecision


class ModelExportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    export_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    dataset_version_id: str = Field(min_length=1)
    artifact_uri: str = Field(min_length=1)
    format: ExportFormat
    precision: ExportPrecision
