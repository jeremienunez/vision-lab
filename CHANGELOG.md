# Changelog

All notable changes to this project will be documented in this file.

The format follows Keep a Changelog principles, and versioning should follow SemVer once releases start.

## [Unreleased]

### Added

- Worker-side model exports: `process-export-once` converts queued exports to ONNX in FP32, FP16, or calibrated INT8 and benchmarks the artifact.
- Export `precision` and `benchmark_summary` in the API, the PostgreSQL schema, and the OpenAPI contract.
- Calibration dataset convention with `calibration-build` and `calibration-validate`.
- Mobile benchmark summary contract, merged in the model registry summary per exported variant.
- Dashboard experiment comparison table at `/experiments`.
- `npm run smoke:p0`, which runs upload, versioning, training, export, and inference for real on CPU.
- GitHub Actions workflow running the quality gate, the PostgreSQL tests, and the P0 flow smoke.
- `hyperparameters` and `error_message` in training job responses.

### Changed

- `POST /models/{model_id}/exports` answers `queued` instead of `succeeded`: it used to report an artifact that was never written. Exports recorded that way are marked as failed by the migration.
- `/health` reports the live state of PostgreSQL, the queue, and storage instead of always `not_configured`.
- `POST /models/compare` ranks latency, load time, and size metrics by lowest value.
- The fire demo registers its model without the invented mAP50 it used to carry.
- Local defaults no longer point to a personal filesystem, and the generated database URL uses the port published by Compose.

### Fixed

- Dataset versions now freeze their samples, annotations, and splits. Training used to read the current content of the dataset.
- Two samples with the same filename no longer overwrite each other when a YOLO dataset is materialized.
- A training job whose error has no message is now recorded as failed instead of staying `running`.

## [0.1.0] - 2026-06-15

### Added

- Initial project structure.
- Documentation workspace under `doc/`.
- Reference PDFs moved to `doc/references/`.
- Product, architecture, QA, and sprint specifications.
- BDD sprint validation rules.
- Versioned Git hooks in `.githooks/`.
- Commit message validation for Conventional Commits.
- Dependency Cruiser architecture boundaries.
- Node test suite for local policy scripts.
- QA/BDD feature structure, fixtures, traceability docs, and static BDD validation command.
- Design-pattern convention guard, normative Rust/Python folder structure, contracts folder, architecture ADRs, and review checklist.
- Pre-P0 coverage audit across Product Owning, QA/BDD, and Design Patterns references.
- BDD coverage for ML pipeline consistency and basic API security.
- P0 dependency bootstrap with Cargo workspace, Python worker package, CPU PyTorch/Ultralytics sync, local absolute path generation, and validation commands.
- Rust API healthcheck route with Axum router, JSON dependency status, and executable local server entrypoint.
- Pure Rust domain foundation with typed IDs, normalized bbox validation, image dimensions, training hyperparameters, and lifecycle state machines.
- Application-layer dataset creation use case behind a repository port.
- Initial PostgreSQL schema for datasets, annotations, immutable dataset versions, training jobs, queue rows, metrics, model registry, exports, inference runs, and artifacts.
- Dataset creation and listing HTTP routes backed by the application repository port and a local transient repository adapter.
- Sample upload use case and multipart HTTP route with abstracted sample repository and local file storage adapters.
- Annotation add/list use cases and HTTP routes with dataset class and normalized bbox validation.
- Dataset stats use case and HTTP route reporting sample count, annotation count, and annotations by class.
- Dataset version creation use case and HTTP route capturing immutable dataset snapshot metadata.
- Training job creation use case and HTTP route queuing jobs from immutable dataset versions.
- Training job lifecycle transition use case with persisted status updates and guarded state transitions.
- Queue-backed training orchestration port with transient queue adapter, enqueue-on-create, and lease-next behavior.
- Minimal Python worker processor with strict Pydantic training-job contracts, repository/trainer ports, and a fake training adapter for deterministic orchestration tests.
- Tiny deterministic PyTorch trainer strategy that runs a CPU training loop, writes a local model artifact, and returns training metrics.
- Training metric application use cases, repository port, domain id, and transient repository for persisted epoch metric records.
- Training job metrics HTTP route returning persisted metric records ordered by epoch and step.
- Minimal model registry use cases and transient repository for registering candidate models from succeeded training jobs.
- Model registry HTTP routes for listing registered models and reading model detail.
- Inference application use case, strategy port, and deterministic fake inference engine for local MVP execution.
- Multipart model inference HTTP route with confidence filtering and unsupported media type handling.
- Docker Compose local stack for the Rust API and PostgreSQL schema bootstrap.
- Product-grade README quickstart covering installation, quality gates, direct API run, Docker Compose, and P0 curl examples.
- YOLO annotation export application use case that emits `classes.txt` and per-sample label files with normalized center-based boxes.
- YOLO annotation export HTTP route at `GET /datasets/{dataset_id}/export/yolo`.
- Training job status transition HTTP route for local orchestration and product smoke validation.
- Model registration HTTP route for creating candidate models from succeeded training jobs.
- One-command object-recognition fire smoke via `npm run demo:fire`.
- Custom image input for the fire smoke via `npm run demo:fire -- --image <path>`.
- Real YOLO image and webcam smoke commands through the worker CLI.
- Bounded live webcam YOLO command that keeps the model loaded across frames via `npm run detect:webcam-live`.
- Real YOLO CLI inference adapter selectable by the API with `PERCEPTIONLAB_INFERENCE_ENGINE=yolo_cli`, including product fire smoke coverage through `POST /models/{model_id}/infer`.
- Optional API key middleware enabled by `PERCEPTIONLAB_API_KEY`, with `/health` public and `x-api-key` required for protected routes when configured.
- API key support in the local CLI, seed script, product fire smoke, and inference benchmark.
- Minimal React/Vite operations dashboard for API health, datasets, training jobs, model registry, and latest metrics.
- Training job listing API at `GET /training-jobs` for operations dashboard state.
- SQLx-backed PostgreSQL dataset repository selectable with `PERCEPTIONLAB_REPOSITORY_BACKEND=postgres`.
- SQLx-backed PostgreSQL sample and annotation repositories used by the API in Postgres backend mode.
- SQLx-backed PostgreSQL dataset version repository used by the API in Postgres backend mode.
- SQLx-backed PostgreSQL training job repository and queue used by the API in Postgres backend mode.
- SQLx-backed PostgreSQL training metric and model repositories used by the API in Postgres backend mode, including normalization for numeric worker metric summaries.
- SQLx-backed PostgreSQL model export and inference run repositories used by the API in Postgres backend mode.
- Hugging Face dataset ingestion now emits API-seedable manifests with samples, annotations, and dataset version metadata.
- Worker-side PostgreSQL job repository and `process-once` CLI command for consuming queued training jobs and persisting metrics/model output.
- Makefile launcher for the local operator stack covering PostgreSQL, Loki, Alloy, the Rust API, the dashboard, smoke checks, and one-shot worker processing.
- Local Loki and Grafana Alloy configuration for Docker Compose log collection.
- Executable Cucumber smoke subset with `npm run bdd:smoke` for health, API key auth, dashboard API client behavior, and product fire smoke.
- Single-image dashboard inference lab at `/inference` with model selection, image upload, confidence threshold, detection table, latency, run id, and local overlay preview.

### Changed

- Reframed the project from generic Vision Lab foundation to PerceptionLab, a Rust + PyTorch ML infrastructure platform.
- Aligned product specs, roadmap, sprints, and validation criteria with the Product Owning reference PDF.
- Aligned QA documentation and feature coverage with the QA & BDD reference PDF.
- Aligned architecture documentation and implementation roots with the Design Patterns & Conventions reference PDF.
- Removed the obsolete root `src/` foundation layout so P0 starts from `api/crates/` and `worker/perception_worker/`.
- Extended local quality gates to validate P0 bootstrap files, Rust workspace checks, and worker package tests.
- Excluded internal agent planning docs from Git tracking and future adds before publishing.
- Docker Compose now lets the API apply SQLx migrations, runs the API with the PostgreSQL dataset backend, and exposes Postgres on configurable host port `PERCEPTIONLAB_POSTGRES_PORT`, defaulting to `55432`.
- Rebuilt the web dashboard into react-router routed views (Overview, Datasets, Training, Models, Inference, Camera, Metrics) with hand-rolled Tailwind v4 components on a refined light-SaaS theme; extracted config/data/camera hooks and contexts while reusing the existing API/data layer unchanged.
- Reconciled frontend and QA documentation around the current `web/` implementation root, `/inference`, `/camera`, and the executable BDD smoke subset.
