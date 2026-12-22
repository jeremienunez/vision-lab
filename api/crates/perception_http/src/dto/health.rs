use perception_app::{DependencyReport, DependencyState};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct HealthResponse {
    pub status: &'static str,
    pub dependencies: HealthDependencies,
}

#[derive(Debug, Serialize)]
pub struct HealthDependencies {
    pub database: &'static str,
    pub storage: &'static str,
    pub queue: &'static str,
}

impl HealthResponse {
    pub fn healthy_without_configured_dependencies() -> Self {
        Self::from_report(DependencyReport {
            database: DependencyState::NotConfigured,
            storage: DependencyState::NotConfigured,
            queue: DependencyState::NotConfigured,
        })
    }

    pub fn from_report(report: DependencyReport) -> Self {
        let degraded =
            [report.database, report.storage, report.queue].contains(&DependencyState::Unavailable);

        Self {
            status: if degraded { "degraded" } else { "healthy" },
            dependencies: HealthDependencies {
                database: dependency_state_name(report.database),
                storage: dependency_state_name(report.storage),
                queue: dependency_state_name(report.queue),
            },
        }
    }
}

fn dependency_state_name(state: DependencyState) -> &'static str {
    match state {
        DependencyState::Ready => "ready",
        DependencyState::Unavailable => "unavailable",
        DependencyState::NotConfigured => "not_configured",
    }
}
