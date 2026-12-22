use std::collections::BTreeMap;

use async_trait::async_trait;
use perception_app::{
    DatasetVersionDraft, DatasetVersionMembers, DatasetVersionRepository, UseCaseError,
};
use perception_domain::{DatasetId, DatasetVersionId};
use sqlx::{PgPool, Row, postgres::PgRow, types::Json};

pub struct PostgresDatasetVersionRepository {
    pool: PgPool,
}

impl PostgresDatasetVersionRepository {
    pub fn new(pool: PgPool) -> Self {
        Self { pool }
    }
}

#[async_trait]
impl DatasetVersionRepository for PostgresDatasetVersionRepository {
    async fn create(
        &self,
        version: DatasetVersionDraft,
        members: DatasetVersionMembers,
    ) -> Result<DatasetVersionDraft, UseCaseError> {
        let mut transaction =
            self.pool.begin().await.map_err(|_| {
                UseCaseError::Repository("postgres dataset version transaction failed")
            })?;

        sqlx::query(
            r#"
            INSERT INTO dataset_versions (
                id, dataset_id, version_name, sample_count, annotation_count,
                classes_snapshot, split_config, created_by
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            "#,
        )
        .bind(version.id.into_uuid())
        .bind(version.dataset_id.into_uuid())
        .bind(&version.version_name)
        .bind(i32::try_from(version.sample_count).map_err(|_| {
            UseCaseError::Repository("postgres dataset version sample count overflow")
        })?)
        .bind(i32::try_from(version.annotation_count).map_err(|_| {
            UseCaseError::Repository("postgres dataset version annotation count overflow")
        })?)
        .bind(Json(&version.classes_snapshot))
        .bind(Json(&version.split_config))
        .bind(&version.created_by)
        .execute(&mut *transaction)
        .await
        .map_err(|_| UseCaseError::Repository("postgres dataset version create failed"))?;

        let (sample_ids, split_names): (Vec<uuid::Uuid>, Vec<&str>) = members
            .samples
            .iter()
            .map(|member| (member.sample_id.into_uuid(), member.split.as_str()))
            .unzip();
        sqlx::query(
            r#"
            INSERT INTO dataset_version_samples (
                dataset_version_id, dataset_id, sample_id, split_name
            )
            SELECT $1, $2, member.sample_id, member.split_name
            FROM UNNEST($3::uuid[], $4::text[]) AS member(sample_id, split_name)
            "#,
        )
        .bind(version.id.into_uuid())
        .bind(version.dataset_id.into_uuid())
        .bind(&sample_ids)
        .bind(&split_names)
        .execute(&mut *transaction)
        .await
        .map_err(|_| UseCaseError::Repository("postgres dataset version samples failed"))?;

        let annotation_ids: Vec<uuid::Uuid> = members
            .annotation_ids
            .iter()
            .map(|annotation_id| annotation_id.into_uuid())
            .collect();
        sqlx::query(
            r#"
            INSERT INTO dataset_version_annotations (
                dataset_version_id, dataset_id, annotation_id
            )
            SELECT $1, $2, member.annotation_id
            FROM UNNEST($3::uuid[]) AS member(annotation_id)
            "#,
        )
        .bind(version.id.into_uuid())
        .bind(version.dataset_id.into_uuid())
        .bind(&annotation_ids)
        .execute(&mut *transaction)
        .await
        .map_err(|_| UseCaseError::Repository("postgres dataset version annotations failed"))?;

        transaction
            .commit()
            .await
            .map_err(|_| UseCaseError::Repository("postgres dataset version commit failed"))?;

        Ok(version)
    }

    async fn get(
        &self,
        version_id: DatasetVersionId,
    ) -> Result<Option<DatasetVersionDraft>, UseCaseError> {
        let row = sqlx::query(
            r#"
            SELECT id, dataset_id, version_name, sample_count, annotation_count,
                   classes_snapshot, split_config, created_by
            FROM dataset_versions
            WHERE id = $1
            "#,
        )
        .bind(version_id.into_uuid())
        .fetch_optional(&self.pool)
        .await
        .map_err(|_| UseCaseError::Repository("postgres dataset version get failed"))?;

        row.map(row_to_dataset_version).transpose()
    }

    async fn list_by_dataset(
        &self,
        dataset_id: DatasetId,
    ) -> Result<Vec<DatasetVersionDraft>, UseCaseError> {
        let rows = sqlx::query(
            r#"
            SELECT id, dataset_id, version_name, sample_count, annotation_count,
                   classes_snapshot, split_config, created_by
            FROM dataset_versions
            WHERE dataset_id = $1
            ORDER BY version_name ASC, id ASC
            "#,
        )
        .bind(dataset_id.into_uuid())
        .fetch_all(&self.pool)
        .await
        .map_err(|_| UseCaseError::Repository("postgres dataset version list failed"))?;

        rows.into_iter().map(row_to_dataset_version).collect()
    }
}

fn row_to_dataset_version(row: PgRow) -> Result<DatasetVersionDraft, UseCaseError> {
    let id: uuid::Uuid = row.get("id");
    let dataset_id: uuid::Uuid = row.get("dataset_id");
    let sample_count: i32 = row.get("sample_count");
    let annotation_count: i32 = row.get("annotation_count");
    let classes_snapshot: Json<Vec<String>> = row.get("classes_snapshot");
    let split_config: Json<BTreeMap<String, String>> = row.get("split_config");

    Ok(DatasetVersionDraft {
        id: DatasetVersionId::parse(id.to_string())
            .map_err(|_| UseCaseError::Repository("postgres dataset version id invalid"))?,
        dataset_id: DatasetId::parse(dataset_id.to_string())
            .map_err(|_| UseCaseError::Repository("postgres dataset version dataset id invalid"))?,
        version_name: row.get("version_name"),
        sample_count: u64::try_from(sample_count).map_err(|_| {
            UseCaseError::Repository("postgres dataset version sample count invalid")
        })?,
        annotation_count: u64::try_from(annotation_count).map_err(|_| {
            UseCaseError::Repository("postgres dataset version annotation count invalid")
        })?,
        classes_snapshot: classes_snapshot.0,
        split_config: split_config.0,
        created_by: row.get("created_by"),
    })
}
