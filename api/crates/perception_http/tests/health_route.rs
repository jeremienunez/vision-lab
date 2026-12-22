use std::sync::Arc;

use async_trait::async_trait;
use axum::body::to_bytes;
use axum::http::{Request, StatusCode};
use perception_app::{DependencyProbe, DependencyReport, DependencyState};
use serde_json::Value;
use tower::ServiceExt;

#[tokio::test]
async fn health_route_returns_platform_status_and_dependencies() {
    let response = perception_http::router()
        .oneshot(
            Request::builder()
                .uri("/health")
                .body(axum::body::Body::empty())
                .expect("request is valid"),
        )
        .await
        .expect("route responds");

    assert_eq!(response.status(), StatusCode::OK);

    let body = to_bytes(response.into_body(), 1024)
        .await
        .expect("body is readable");
    let json: Value = serde_json::from_slice(&body).expect("body is JSON");

    assert_eq!(json["status"], "healthy");
    assert_eq!(json["dependencies"]["database"], "not_configured");
    assert_eq!(json["dependencies"]["storage"], "not_configured");
    assert_eq!(json["dependencies"]["queue"], "not_configured");
}

struct StaticProbe(DependencyReport);

#[async_trait]
impl DependencyProbe for StaticProbe {
    async fn report(&self) -> DependencyReport {
        self.0
    }
}

async fn probed_health(report: DependencyReport) -> Value {
    let app = perception_http::with_dependency_probe(
        perception_http::router(),
        Arc::new(StaticProbe(report)),
    );
    let response = app
        .oneshot(
            Request::builder()
                .uri("/health")
                .body(axum::body::Body::empty())
                .expect("request is valid"),
        )
        .await
        .expect("route responds");

    assert_eq!(response.status(), StatusCode::OK);
    let body = to_bytes(response.into_body(), 1024)
        .await
        .expect("body is readable");
    serde_json::from_slice(&body).expect("body is JSON")
}

#[tokio::test]
async fn health_route_reports_probed_dependency_states() {
    let ready = probed_health(DependencyReport {
        database: DependencyState::Ready,
        storage: DependencyState::Ready,
        queue: DependencyState::Ready,
    })
    .await;
    assert_eq!(ready["status"], "healthy");
    assert_eq!(ready["dependencies"]["database"], "ready");

    let degraded = probed_health(DependencyReport {
        database: DependencyState::Unavailable,
        storage: DependencyState::Ready,
        queue: DependencyState::Unavailable,
    })
    .await;
    assert_eq!(degraded["status"], "degraded");
    assert_eq!(degraded["dependencies"]["database"], "unavailable");
    assert_eq!(degraded["dependencies"]["storage"], "ready");
}
