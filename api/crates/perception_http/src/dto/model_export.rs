use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

#[derive(Debug, Deserialize)]
pub struct CreateModelExportRequest {
    pub format: String,
    #[serde(default = "default_precision")]
    pub precision: String,
}

fn default_precision() -> String {
    "fp32".to_owned()
}

#[derive(Debug, Serialize)]
pub struct ModelExportResponse {
    pub id: String,
    pub model_id: String,
    pub format: String,
    pub precision: &'static str,
    pub artifact_uri: Option<String>,
    pub status: &'static str,
    pub error_message: Option<String>,
    pub benchmark_summary: BTreeMap<String, String>,
}

#[derive(Debug, Serialize)]
pub struct ListModelExportsResponse {
    pub exports: Vec<ModelExportResponse>,
}
