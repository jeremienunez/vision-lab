use async_trait::async_trait;
use perception_domain::{DatasetId, DatasetVersionId};

use crate::{DatasetVersionDraft, DatasetVersionMembers, UseCaseError};

#[async_trait]
pub trait DatasetVersionRepository: Send + Sync {
    /// Persists a version together with the samples and annotations it freezes.
    async fn create(
        &self,
        version: DatasetVersionDraft,
        members: DatasetVersionMembers,
    ) -> Result<DatasetVersionDraft, UseCaseError>;

    async fn get(
        &self,
        version_id: DatasetVersionId,
    ) -> Result<Option<DatasetVersionDraft>, UseCaseError>;

    async fn list_by_dataset(
        &self,
        dataset_id: DatasetId,
    ) -> Result<Vec<DatasetVersionDraft>, UseCaseError>;
}
