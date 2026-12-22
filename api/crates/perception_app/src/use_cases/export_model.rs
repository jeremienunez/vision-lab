use std::collections::BTreeMap;

use perception_domain::{ExportPrecision, ExportStatus, ModelExportId, ModelId, ModelStatus};

use crate::{ModelExportDraft, ModelExportRepository, ModelRepository, UseCaseError};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ExportModelCommand {
    pub model_id: ModelId,
    pub format: String,
    pub precision: String,
}

/// Queues a model export for the Python worker, which owns the actual conversion.
pub struct ExportModelUseCase<'repository> {
    model_repository: &'repository dyn ModelRepository,
    export_repository: &'repository dyn ModelExportRepository,
}

impl<'repository> ExportModelUseCase<'repository> {
    pub fn new(
        model_repository: &'repository dyn ModelRepository,
        export_repository: &'repository dyn ModelExportRepository,
    ) -> Self {
        Self {
            model_repository,
            export_repository,
        }
    }

    pub async fn execute(
        &self,
        command: ExportModelCommand,
    ) -> Result<ModelExportDraft, UseCaseError> {
        let format = normalized_format(&command.format)?;
        let precision = ExportPrecision::parse(&command.precision)
            .map_err(|_| UseCaseError::Validation("unsupported model export precision"))?;

        if format == "coreml" && precision == ExportPrecision::Int8 {
            return Err(UseCaseError::Validation("int8 export requires onnx format"));
        }

        let model = self
            .model_repository
            .get(command.model_id)
            .await?
            .ok_or(UseCaseError::NotFound("model not found"))?;

        if model.status == ModelStatus::Archived {
            return Err(UseCaseError::Validation(
                "archived model cannot be exported",
            ));
        }

        self.export_repository
            .create(ModelExportDraft {
                id: ModelExportId::new(),
                model_id: model.id,
                format,
                precision,
                artifact_uri: None,
                status: ExportStatus::Queued,
                error_message: None,
                benchmark_summary: BTreeMap::new(),
            })
            .await
    }
}

fn normalized_format(format: &str) -> Result<String, UseCaseError> {
    let normalized = format.trim().to_ascii_lowercase();

    if matches!(normalized.as_str(), "onnx" | "coreml") {
        Ok(normalized)
    } else {
        Err(UseCaseError::Validation("unsupported model export format"))
    }
}
