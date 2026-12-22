"""Domain rules for calibration datasets used by post-training quantization."""

from dataclasses import dataclass
from pathlib import Path

RECOMMENDED_MINIMUM_FRAMES = 100


@dataclass(frozen=True)
class CalibrationValidation:
    root: Path
    dataset_version_id: str | None
    frame_paths: tuple[Path, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.errors

    def to_summary(self) -> dict[str, object]:
        return {
            "root": str(self.root),
            "dataset_version_id": self.dataset_version_id,
            "frame_count": len(self.frame_paths),
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def evenly_spaced_indexes(*, total: int, limit: int) -> tuple[int, ...]:
    """Pick up to `limit` indexes spread over the whole range, deterministically."""
    if total <= limit:
        return tuple(range(total))

    return tuple(index * total // limit for index in range(limit))
