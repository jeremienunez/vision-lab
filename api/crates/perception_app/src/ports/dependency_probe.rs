use async_trait::async_trait;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DependencyState {
    Ready,
    Unavailable,
    NotConfigured,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DependencyReport {
    pub database: DependencyState,
    pub storage: DependencyState,
    pub queue: DependencyState,
}

/// Reports whether the systems behind the API can be reached right now.
#[async_trait]
pub trait DependencyProbe: Send + Sync {
    async fn report(&self) -> DependencyReport;
}
