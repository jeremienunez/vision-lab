use std::sync::Arc;

use axum::{Extension, Json, Router, routing::get};
use perception_app::DependencyProbe;

use crate::dto::health::HealthResponse;

pub fn routes() -> Router {
    Router::new().route("/health", get(health))
}

async fn health(probe: Option<Extension<Arc<dyn DependencyProbe>>>) -> Json<HealthResponse> {
    let Some(Extension(probe)) = probe else {
        return Json(HealthResponse::healthy_without_configured_dependencies());
    };

    Json(HealthResponse::from_report(probe.report().await))
}
