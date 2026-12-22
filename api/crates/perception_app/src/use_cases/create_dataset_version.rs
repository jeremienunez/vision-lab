use std::collections::BTreeMap;

use perception_domain::{DatasetId, DatasetVersionId};

use crate::{
    AnnotationRepository, DatasetRepository, DatasetSplit, DatasetVersionDraft,
    DatasetVersionMembers, DatasetVersionRepository, DatasetVersionSample, SampleRepository,
    UseCaseError,
};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CreateDatasetVersionCommand {
    pub dataset_id: DatasetId,
    pub version_name: String,
    pub split_config: BTreeMap<String, String>,
    pub created_by: String,
}

pub struct CreateDatasetVersionUseCase<'repository> {
    dataset_repository: &'repository dyn DatasetRepository,
    sample_repository: &'repository dyn SampleRepository,
    annotation_repository: &'repository dyn AnnotationRepository,
    dataset_version_repository: &'repository dyn DatasetVersionRepository,
}

impl<'repository> CreateDatasetVersionUseCase<'repository> {
    pub fn new(
        dataset_repository: &'repository dyn DatasetRepository,
        sample_repository: &'repository dyn SampleRepository,
        annotation_repository: &'repository dyn AnnotationRepository,
        dataset_version_repository: &'repository dyn DatasetVersionRepository,
    ) -> Self {
        Self {
            dataset_repository,
            sample_repository,
            annotation_repository,
            dataset_version_repository,
        }
    }

    pub async fn execute(
        &self,
        command: CreateDatasetVersionCommand,
    ) -> Result<DatasetVersionDraft, UseCaseError> {
        let dataset = self
            .dataset_repository
            .get(command.dataset_id)
            .await?
            .ok_or(UseCaseError::NotFound("dataset not found"))?;

        if command.version_name.trim().is_empty() {
            return Err(UseCaseError::Validation("dataset version name is required"));
        }

        if dataset.classes.is_empty() {
            return Err(UseCaseError::Validation(
                "dataset version requires at least one class",
            ));
        }

        let samples = self
            .sample_repository
            .list_by_dataset(command.dataset_id)
            .await?;

        if samples.is_empty() {
            return Err(UseCaseError::Validation(
                "dataset version requires at least one sample",
            ));
        }

        let split_config = validate_split_config(command.split_config)?;

        let annotations = self
            .annotation_repository
            .list_by_dataset(command.dataset_id)
            .await?;

        let members = DatasetVersionMembers {
            samples: samples
                .iter()
                .zip(assign_splits(samples.len(), &split_config))
                .map(|(sample, split)| DatasetVersionSample {
                    sample_id: sample.id,
                    split,
                })
                .collect(),
            annotation_ids: annotations.iter().map(|annotation| annotation.id).collect(),
        };

        self.dataset_version_repository
            .create(
                DatasetVersionDraft {
                    id: DatasetVersionId::new(),
                    dataset_id: command.dataset_id,
                    version_name: command.version_name.trim().to_owned(),
                    sample_count: samples.len() as u64,
                    annotation_count: annotations.len() as u64,
                    classes_snapshot: dataset.classes,
                    split_config,
                    created_by: command.created_by.trim().to_owned(),
                },
                members,
            )
            .await
    }
}

/// Assigns one split per sample, in sample order.
///
/// Validation and test get their configured share, rounded down, but at least one sample each
/// once there are enough samples. Train takes the remainder and always keeps at least one sample.
fn assign_splits(
    sample_count: usize,
    split_config: &BTreeMap<String, String>,
) -> Vec<DatasetSplit> {
    let held_out_count = |split: DatasetSplit, minimum_samples: usize| {
        let Some(percentage) = split_config
            .get(split.as_str())
            .and_then(|percentage| percentage.parse::<usize>().ok())
        else {
            return 0;
        };
        let count = sample_count * percentage / 100;

        if sample_count >= minimum_samples {
            count.max(1)
        } else {
            0
        }
    };
    let mut validation_count = held_out_count(DatasetSplit::Validation, 2);
    let mut test_count = held_out_count(DatasetSplit::Test, 3);

    while sample_count > 0 && validation_count + test_count >= sample_count {
        if validation_count > test_count {
            validation_count -= 1;
        } else {
            test_count -= 1;
        }
    }

    let train_count = sample_count - validation_count - test_count;

    std::iter::repeat_n(DatasetSplit::Train, train_count)
        .chain(std::iter::repeat_n(
            DatasetSplit::Validation,
            validation_count,
        ))
        .chain(std::iter::repeat_n(DatasetSplit::Test, test_count))
        .collect()
}

fn validate_split_config(
    split_config: BTreeMap<String, String>,
) -> Result<BTreeMap<String, String>, UseCaseError> {
    if split_config.is_empty() {
        return Ok(split_config);
    }

    let mut normalized = BTreeMap::new();
    let mut total = 0_u16;

    for split_name in ["train", "validation", "test"] {
        let percentage = split_config
            .get(split_name)
            .ok_or(UseCaseError::Validation(
                "dataset split requires train validation and test",
            ))?
            .parse::<u16>()
            .map_err(|_| UseCaseError::Validation("dataset split values must be percentages"))?;

        if percentage == 0 || percentage > 100 {
            return Err(UseCaseError::Validation(
                "dataset split values must be between 1 and 100",
            ));
        }

        total += percentage;
        normalized.insert(split_name.to_owned(), percentage.to_string());
    }

    if total != 100 {
        return Err(UseCaseError::Validation("dataset split must sum to 100"));
    }

    Ok(normalized)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn split_config(train: &str, validation: &str, test: &str) -> BTreeMap<String, String> {
        BTreeMap::from([
            ("train".to_owned(), train.to_owned()),
            ("validation".to_owned(), validation.to_owned()),
            ("test".to_owned(), test.to_owned()),
        ])
    }

    fn counts(sample_count: usize, config: &BTreeMap<String, String>) -> (usize, usize, usize) {
        let splits = assign_splits(sample_count, config);
        let count = |split| splits.iter().filter(|assigned| **assigned == split).count();

        assert_eq!(splits.len(), sample_count);
        (
            count(DatasetSplit::Train),
            count(DatasetSplit::Validation),
            count(DatasetSplit::Test),
        )
    }

    #[test]
    fn assigns_every_sample_to_train_without_split_config() {
        assert_eq!(counts(3, &BTreeMap::new()), (3, 0, 0));
    }

    #[test]
    fn follows_configured_percentages() {
        assert_eq!(counts(10, &split_config("70", "20", "10")), (7, 2, 1));
        assert_eq!(counts(24, &split_config("70", "20", "10")), (18, 4, 2));
    }

    #[test]
    fn keeps_train_populated_for_small_or_skewed_datasets() {
        let config = split_config("70", "20", "10");
        assert_eq!(counts(0, &config), (0, 0, 0));
        assert_eq!(counts(1, &config), (1, 0, 0));
        assert_eq!(counts(2, &config), (1, 1, 0));
        assert_eq!(counts(3, &config), (1, 1, 1));
        assert_eq!(counts(10, &split_config("1", "98", "1")), (1, 8, 1));
    }
}
