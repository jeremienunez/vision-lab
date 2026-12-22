use std::{collections::BTreeMap, path::Path};

use perception_app::{
    AnnotationDraft, AnnotationRepository, DatasetDraft, DatasetRepository, DatasetSplit,
    DatasetVersionDraft, DatasetVersionMembers, DatasetVersionRepository, DatasetVersionSample,
    SampleDraft, SampleRepository, TaskType,
};
use perception_domain::{AnnotationId, DatasetId, DatasetStatus, DatasetVersionId, SampleId};
use perception_infra::{
    PostgresAnnotationRepository, PostgresDatasetRepository, PostgresDatasetVersionRepository,
    PostgresSampleRepository,
};

fn dataset_fixture(name: &str) -> DatasetDraft {
    DatasetDraft {
        id: DatasetId::new(),
        name: name.to_owned(),
        description: Some("Dataset for version repository".to_owned()),
        task_type: TaskType::ObjectDetection,
        classes: vec!["cup".to_owned(), "book".to_owned()],
        status: DatasetStatus::Draft,
    }
}

fn version_fixture(dataset_id: DatasetId) -> DatasetVersionDraft {
    DatasetVersionDraft {
        id: DatasetVersionId::new(),
        dataset_id,
        version_name: "v1".to_owned(),
        sample_count: 2,
        annotation_count: 3,
        classes_snapshot: vec!["cup".to_owned(), "book".to_owned()],
        split_config: BTreeMap::from([
            ("train".to_owned(), "80".to_owned()),
            ("validation".to_owned(), "10".to_owned()),
            ("test".to_owned(), "10".to_owned()),
        ]),
        created_by: "local-user".to_owned(),
    }
}

fn sample_fixture(dataset_id: DatasetId, checksum: &str) -> SampleDraft {
    SampleDraft {
        id: SampleId::new(),
        dataset_id,
        storage_uri: "file:///tmp/cup.png".to_owned(),
        filename: "cup.png".to_owned(),
        mime_type: "image/png".to_owned(),
        width: 640,
        height: 480,
        size_bytes: 14,
        checksum: checksum.to_owned(),
        source: "upload".to_owned(),
        metadata: BTreeMap::new(),
    }
}

fn annotation_fixture(dataset_id: DatasetId, sample_id: SampleId) -> AnnotationDraft {
    AnnotationDraft {
        id: AnnotationId::new(),
        sample_id,
        dataset_id,
        class_name: "cup".to_owned(),
        class_id: 0,
        bbox_x: 0.1,
        bbox_y: 0.2,
        bbox_width: 0.3,
        bbox_height: 0.4,
        format: "normalized_xywh".to_owned(),
        confidence: None,
        source: "manual".to_owned(),
    }
}

#[tokio::test]
#[ignore = "requires local PostgreSQL; run with PERCEPTIONLAB_DATABASE_URL and --ignored"]
async fn postgres_dataset_version_repository_creates_and_gets_versions() {
    let pool = migrated_pool().await;
    let dataset_repository = PostgresDatasetRepository::new(pool.clone());
    let version_repository = PostgresDatasetVersionRepository::new(pool);
    let dataset = dataset_repository
        .create(dataset_fixture(&format!(
            "version-dataset-{}",
            DatasetId::new()
        )))
        .await
        .expect("dataset is created");
    let version = version_repository
        .create(
            version_fixture(dataset.id),
            DatasetVersionMembers::default(),
        )
        .await
        .expect("version is created");

    assert_eq!(
        version_repository
            .get(version.id)
            .await
            .expect("version lookup works"),
        Some(version)
    );
}

#[tokio::test]
#[ignore = "requires local PostgreSQL; run with PERCEPTIONLAB_DATABASE_URL and --ignored"]
async fn postgres_dataset_version_repository_freezes_member_samples_and_annotations() {
    let pool = migrated_pool().await;
    let dataset = PostgresDatasetRepository::new(pool.clone())
        .create(dataset_fixture(&format!(
            "version-members-{}",
            DatasetId::new()
        )))
        .await
        .expect("dataset is created");
    let samples = PostgresSampleRepository::new(pool.clone());
    let first = samples
        .create(sample_fixture(dataset.id, "sha256:first"))
        .await
        .expect("first sample is created");
    let second = samples
        .create(sample_fixture(dataset.id, "sha256:second"))
        .await
        .expect("second sample is created");
    let annotation = PostgresAnnotationRepository::new(pool.clone())
        .create(annotation_fixture(dataset.id, first.id))
        .await
        .expect("annotation is created");
    let repository = PostgresDatasetVersionRepository::new(pool.clone());

    let version = repository
        .create(
            version_fixture(dataset.id),
            DatasetVersionMembers {
                samples: vec![
                    DatasetVersionSample {
                        sample_id: first.id,
                        split: DatasetSplit::Train,
                    },
                    DatasetVersionSample {
                        sample_id: second.id,
                        split: DatasetSplit::Validation,
                    },
                ],
                annotation_ids: vec![annotation.id],
            },
        )
        .await
        .expect("version is created");
    samples
        .create(sample_fixture(dataset.id, "sha256:late"))
        .await
        .expect("late sample is created");

    let members: Vec<(uuid::Uuid, String)> = sqlx::query_as(
        "SELECT sample_id, split_name FROM dataset_version_samples
         WHERE dataset_version_id = $1 ORDER BY sample_id",
    )
    .bind(version.id.into_uuid())
    .fetch_all(&pool)
    .await
    .expect("version samples are readable");
    assert_eq!(
        members,
        [
            (first.id.into_uuid(), "train".to_owned()),
            (second.id.into_uuid(), "validation".to_owned()),
        ]
    );
    let annotations: Vec<(uuid::Uuid,)> = sqlx::query_as(
        "SELECT annotation_id FROM dataset_version_annotations WHERE dataset_version_id = $1",
    )
    .bind(version.id.into_uuid())
    .fetch_all(&pool)
    .await
    .expect("version annotations are readable");
    assert_eq!(annotations, [(annotation.id.into_uuid(),)]);
}

#[tokio::test]
#[ignore = "requires local PostgreSQL; run with PERCEPTIONLAB_DATABASE_URL and --ignored"]
async fn postgres_dataset_version_repository_rolls_back_when_a_member_is_unknown() {
    let pool = migrated_pool().await;
    let dataset = PostgresDatasetRepository::new(pool.clone())
        .create(dataset_fixture(&format!(
            "version-rollback-{}",
            DatasetId::new()
        )))
        .await
        .expect("dataset is created");
    let repository = PostgresDatasetVersionRepository::new(pool);

    let result = repository
        .create(
            version_fixture(dataset.id),
            DatasetVersionMembers {
                samples: vec![DatasetVersionSample {
                    sample_id: SampleId::new(),
                    split: DatasetSplit::Train,
                }],
                annotation_ids: Vec::new(),
            },
        )
        .await;

    assert!(result.is_err());
    assert_eq!(
        repository
            .list_by_dataset(dataset.id)
            .await
            .expect("versions are listed"),
        []
    );
}

async fn migrated_pool() -> sqlx::PgPool {
    let database_url = std::env::var("PERCEPTIONLAB_DATABASE_URL")
        .expect("PERCEPTIONLAB_DATABASE_URL must point to a test PostgreSQL database");
    let pool = sqlx::postgres::PgPoolOptions::new()
        .max_connections(1)
        .connect(&database_url)
        .await
        .expect("test PostgreSQL is reachable");
    let migrations_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../migrations");
    let migrator = sqlx::migrate::Migrator::new(migrations_root)
        .await
        .expect("migrations are loadable");
    migrator.run(&pool).await.expect("initial schema applies");
    pool
}
