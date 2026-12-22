use std::{path::PathBuf, time::Duration};

use async_trait::async_trait;
use perception_app::{DependencyProbe, DependencyReport, DependencyState};
use sqlx::PgPool;

const PROBE_TIMEOUT: Duration = Duration::from_secs(2);

/// Probes PostgreSQL, the queue table it hosts, and the local storage root.
pub struct PlatformDependencyProbe {
    pool: Option<PgPool>,
    storage_root: PathBuf,
}

impl PlatformDependencyProbe {
    /// A `None` pool means the API runs on transient in-memory repositories.
    pub fn new(pool: Option<PgPool>, storage_root: impl Into<PathBuf>) -> Self {
        Self {
            pool,
            storage_root: storage_root.into(),
        }
    }

    async fn query_state(&self, query: &'static str) -> DependencyState {
        let Some(pool) = &self.pool else {
            return DependencyState::NotConfigured;
        };

        match tokio::time::timeout(PROBE_TIMEOUT, sqlx::query(query).execute(pool)).await {
            Ok(Ok(_)) => DependencyState::Ready,
            Ok(Err(_)) | Err(_) => DependencyState::Unavailable,
        }
    }

    async fn storage_state(&self) -> DependencyState {
        match tokio::fs::create_dir_all(&self.storage_root).await {
            Ok(()) => DependencyState::Ready,
            Err(_) => DependencyState::Unavailable,
        }
    }
}

#[async_trait]
impl DependencyProbe for PlatformDependencyProbe {
    async fn report(&self) -> DependencyReport {
        DependencyReport {
            database: self.query_state("SELECT 1").await,
            storage: self.storage_state().await,
            queue: self
                .query_state("SELECT 1 FROM training_job_queue LIMIT 1")
                .await,
        }
    }
}
