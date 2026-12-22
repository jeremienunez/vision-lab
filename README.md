# PerceptionLab

Rust-powered ingestion and training platform for real-time computer vision models.

## What Is It?

PerceptionLab is a Rust + PyTorch ML infrastructure project. It turns raw visual data into trainable, versioned, exportable computer vision models.

Core flow:

```text
Upload data -> build dataset -> launch training -> track metrics -> export model -> run inference
```

## Why This Project?

Most computer vision demos stop at model inference. PerceptionLab focuses on the infrastructure required before and after the model: dataset ingestion, annotation storage, dataset versioning, async training jobs, metrics, model registry, inference API, visual overlays, and ONNX/CoreML export.

The portfolio signal is explicit: this is not a model demo, it is ML infrastructure.

## Architecture

- Rust API service for ingestion, orchestration, dataset/version/model endpoints, and health checks.
- Python/PyTorch worker for training, metrics writing, inference, and export jobs.
- PostgreSQL for datasets, samples, annotations, versions, jobs, metrics, models, exports, and inference runs.
- Object storage or filesystem storage behind an adapter for images, model artifacts, exports, and overlays.
- Queue-backed asynchronous training so HTTP requests never block on ML work.
- Docker Compose local stack for the final MVP demo with Loki/Alloy log collection.

## P0 MVP Surface

- Dataset creation and listing.
- Image upload with validation and metadata storage.
- Bounding-box annotation management.
- Immutable dataset versions: each version freezes its samples, annotations, and split assignment.
- Configurable train/validation/test splits for dataset versions.
- Async training job creation and queueing.
- Training job lifecycle transitions.
- Training metrics persistence and `GET /training-jobs/{job_id}/metrics`.
- Model registry use cases and `GET /models` / `GET /models/{model_id}`.
- Multipart model inference contract at `POST /models/{model_id}/infer`.
- Model comparison, promotion, and export endpoints.
- ONNX exports converted by the Python worker in FP32, FP16, or calibrated INT8, each with a measured size, latency, and mAP50. CoreML conversion is not implemented yet: such a request ends as `failed` with an explicit message.
- Hugging Face dataset ingestion into local `images/`, `labels/`, and `manifest.json`.
- Python worker contracts, fake trainer, and tiny deterministic PyTorch trainer.
- Docker Compose stack for the Rust API, PostgreSQL schema bootstrap, and local Loki observability.

## Project Layout

- `api/crates/` - Rust hexagonal workspace with `perception_domain`, `perception_app`, `perception_infra`, `perception_http`, and `perception_api`.
- `worker/perception_worker/` - typed Python/PyTorch worker with domain, contracts, app, ports, adapters, and entrypoints.
- `web/` - React/Vite operations dashboard for API health, datasets, training jobs, models, single-image inference, live camera inference, and metrics.
- `contracts/` - OpenAPI and JSON schemas for public and cross-component contracts.
- `infra/` - local infrastructure notes, Docker Compose target, and Loki/Alloy config.
- `datasets/seed/` - planned minimal demo dataset.
- `doc/` - product, architecture, QA, sprint, demo, and reference documentation.
- `qa/` - Gherkin features, executable smoke steps, future full-stack step definitions, support utilities, and fixtures.
- `scripts/` - local automation used by hooks and quality gates.
- `.github/workflows/` - CI running the same checks, the PostgreSQL tests, and the P0 flow smoke.
- `tests/` - policy, unit, integration, and contract tests.
- `.githooks/` - versioned Git hooks.

## Quickstart

Prerequisites:

- Node.js 22 or newer.
- Rust toolchain compatible with `api/Cargo.toml`.
- Python 3.12 and `uv`.
- Docker with Compose v2 for the containerized stack.
- GNU Make for one-command local orchestration.

Install dependencies and local config:

```bash
npm install
npm run install:deps
npm run prepare:hooks
```

`npm run prepare:hooks` configures Git to use `.githooks/`.

`npm run install:deps` generates ignored local path config in `.env.local`, fetches Rust
workspace dependencies, and syncs the Python worker with CPU PyTorch and Ultralytics.

Run the full local quality gate:

```bash
npm run quality
cargo test --manifest-path api/Cargo.toml --workspace
cd worker && UV_CACHE_DIR=../.perceptionlab/cache/uv uv run ruff check .
cd worker && UV_CACHE_DIR=../.perceptionlab/cache/uv uv run mypy perception_worker tests
```

The generated `.env.local` holds absolute paths inside the clone:

- `PERCEPTIONLAB_PROJECT_ROOT=<clone>`
- `PERCEPTIONLAB_DATA_ROOT=<clone>/datasets`
- `PERCEPTIONLAB_STORAGE_ROOT=<clone>/.perceptionlab/storage`
- `PERCEPTIONLAB_ARTIFACT_ROOT=<clone>/.perceptionlab/artifacts`
- `PERCEPTIONLAB_CALIBRATION_ROOT=<clone>/.perceptionlab/calibration`

Edit them to move datasets and artifacts to another disk. Nothing loads this file on its own: source it with `set -a; . ./.env.local; set +a`.

Run the Rust API directly:

```bash
PERCEPTIONLAB_API_ADDR=127.0.0.1:8080 cargo run --manifest-path api/Cargo.toml -p perception_api
```

In another terminal:

```bash
curl http://127.0.0.1:8080/health
```

Optional API key protection:

```bash
PERCEPTIONLAB_API_KEY=local-secret \
PERCEPTIONLAB_API_ADDR=127.0.0.1:8080 \
cargo run --manifest-path api/Cargo.toml -p perception_api
```

When `PERCEPTIONLAB_API_KEY` is configured, `/health` remains public and protected API routes require `x-api-key`:

```bash
curl http://127.0.0.1:8080/health
curl -H 'x-api-key: local-secret' http://127.0.0.1:8080/datasets
```

The local CLI, seed script, product fire smoke, and inference benchmark read `PERCEPTIONLAB_API_KEY` automatically. In CI, inject it as a secret environment variable and do not commit it to `.env.local`.

## Prove The Whole Flow

One command runs the product flow for real, on CPU. It leaves a dataset, a job, and a model in the PostgreSQL database it uses, and refuses to start when that database has queued training jobs:

```bash
make infra
make smoke-p0
```

It starts the API, uploads generated images, freezes a dataset version, trains a YOLO nano detector for one epoch, reads its metrics, exports it to ONNX in FP32, FP16, and INT8, and runs inference with the trained weights. The detector starts from random weights, so no download is needed and its accuracy means nothing: the smoke proves the pipeline, not the model. Without Docker, point `PERCEPTIONLAB_DATABASE_URL` at any throwaway UTF-8 PostgreSQL database and run `npm run smoke:p0`.

## Operations Dashboard

Launch the local operator stack with PostgreSQL, Loki, Alloy, the Rust API, and the dashboard:

```bash
make up
```

`make up` keeps the dashboard in the foreground. Stop it with `Ctrl+C`; the Compose services keep running until:

```bash
make down
```

Loki is exposed at `http://127.0.0.1:3100`, and Alloy is exposed at `http://127.0.0.1:12345`. Validate local log collection endpoints with:

```bash
make loki-ready
make loki-query
make logs-loki
```

The Vite dev server proxies `/api` to `http://127.0.0.1:8080` by default. Override the target with `PERCEPTIONLAB_API_BASE_URL=http://127.0.0.1:18080 npm run web:dev`.

If the API runs with `PERCEPTIONLAB_API_KEY`, either enter the key in the dashboard configuration panel or expose it locally with `VITE_PERCEPTIONLAB_API_KEY=<redacted> npm run web:dev`.

The dashboard includes a single-image inference lab at `/inference`. Select a registered model, choose a JPG/PNG/WebP image, set the confidence threshold, and run the existing `POST /models/{model_id}/infer` contract from the browser. Results show the run id, latency, detections, and a local overlay on the selected image.

The dashboard camera lab at `/camera` requests camera access explicitly, supports manual frame inference, and can run a bounded interval loop while keeping only one inference request in flight.

The dashboard experiment table at `/experiments` compares every registered model with its exported variants: training setup, precision, compression method, mAP50 and its change against the FP32 export, artifact size, and latency on the worker host.

Next portfolio work is job-level training logs, CoreML conversion, and a benchmark on a real phone.

Run only the dashboard when the API is already available:

```bash
npm run web:dev
```

Run the containerized API stack directly:

```bash
docker compose up api
curl http://127.0.0.1:8080/health
docker compose down
```

The Compose stack starts PostgreSQL, Loki, Alloy, and the API with `PERCEPTIONLAB_REPOSITORY_BACKEND=postgres` for datasets, samples, annotations, dataset versions, training jobs, the training job queue, training metrics, models, model exports, and inference runs. The API applies `api/migrations/` at startup through SQLx. The Postgres host port defaults to `55432` to avoid local `5432` conflicts; override with `PERCEPTIONLAB_POSTGRES_PORT=5432` if needed. Override `PERCEPTIONLAB_API_PORT`, `PERCEPTIONLAB_LOKI_PORT`, or `PERCEPTIONLAB_ALLOY_PORT` if local ports are already used.

Run the API directly against a local PostgreSQL database:

```bash
PERCEPTIONLAB_REPOSITORY_BACKEND=postgres \
PERCEPTIONLAB_DATABASE_URL=postgres://perceptionlab:perceptionlab@127.0.0.1:55432/perceptionlab \
PERCEPTIONLAB_MIGRATIONS_ROOT="$PWD/api/migrations" \
PERCEPTIONLAB_API_ADDR=127.0.0.1:8080 \
cargo run --manifest-path api/Cargo.toml -p perception_api
```

## Object Recognition Fire Smoke

Run the full local smoke that proves the product inference path can execute an object-detection response on the seed image:

```bash
npm run demo:fire
```

The default smoke uses the deterministic local inference adapter: its detections are fixed demo boxes, not predictions, so the product path stays fast and reproducible in CI.

Use a captured phone or webcam image instead of the bundled seed image:

```bash
npm run demo:fire -- --image /absolute/path/to/capture.jpg
```

Run the same product path with the real YOLO worker behind `POST /models/{model_id}/infer`:

```bash
PERCEPTIONLAB_INFERENCE_ENGINE=yolo_cli \
npm run demo:fire -- --image /absolute/path/to/capture.jpg --confidence-threshold 0.25
```

The command starts a transient API, seeds `datasets/seed`, creates a succeeded demo training job, registers a model, runs inference on the selected image, generates an overlay, and prints a JSON summary with detected classes and the overlay artifact URI. Supported custom image formats are `.jpg`, `.jpeg`, `.png`, and `.webp`. In real YOLO mode the registered model artifact defaults to `.perceptionlab/models/yolo11n.pt`; override it with `PERCEPTIONLAB_FIRE_MODEL_ARTIFACT_URI=file:///absolute/path/to/model.pt`. Override the port with `PERCEPTIONLAB_API_ADDR=127.0.0.1:18080` if `8080` is already used.

## Real YOLO Smoke

Run a real local YOLO prediction on an existing image:

```bash
npm run detect:image -- image.png --model-path .perceptionlab/models/yolo11n.pt --run-name manual
```

Capture one webcam frame and run the same detector:

```bash
npm run detect:webcam -- --device-index 0 --model-path .perceptionlab/models/yolo11n.pt
```

Run a bounded live webcam loop while keeping YOLO loaded in memory:

```bash
npm run detect:webcam-live -- --device-index 0 --model-path .perceptionlab/models/yolo11n.pt --frame-limit 10 --confidence-threshold 0.10
```

These commands write artifacts under `.perceptionlab/` and print JSON with detection counts, class names, confidences, and annotated image paths.

For live dashboard inference with the real detector, keep PostgreSQL/Loki/Alloy in Docker
and run the API on the host so it can shell through the Python worker environment:

```bash
make api-real
```

Process one queued YOLO fine-tuning job and register the produced `best.pt` model. The worker reads the uploaded images from the storage root, so upload them through `make api-real`: the API in Docker Compose keeps its files in a container volume that the host worker cannot read.

```bash
make worker-yolo-once
```

Use `model_family: "yolo_finetune"` and `base_model: ".perceptionlab/models/yolo11n.pt"`
when creating the training job. The worker materializes the dataset version into YOLO
format, runs Ultralytics training, writes metrics, and creates a candidate model.

For the current phone-vs-remote failure mode, build a mixed dataset with these target
classes:

```text
phone,remote,person,laptop,mouse,keyboard
```

Recommended sources are Open Images V7 subsets for `Mobile phone`, `Remote control`,
`Person`, `Laptop`, `Mouse`, and `Keyboard`; Roboflow Mobile phone detection;
Roboflow E-collect; Roboflow Classroom Cell Phone Detection; plus local webcam captures
from the deployment room. Export or convert each source to an Ultralytics YOLO directory
with `data.yaml`, `images/<split>`, and `labels/<split>`, then ingest it:

```bash
cd worker
PERCEPTIONLAB_DATA_ROOT=/path/to/perceptionlab-data/datasets \
UV_CACHE_DIR=../.perceptionlab/cache/uv \
uv run perception-worker ingest-yolo \
  /path/to/perceptionlab-data/raw/phone-remote-yolo \
  --target-name phone-remote-mix \
  --classes phone,remote,person,laptop,mouse,keyboard \
  --split train
```

Push the generated manifest into the running API, then process the queued fine-tune job:

```bash
PERCEPTIONLAB_SEED_DATASET_ROOT=/path/to/perceptionlab-data/datasets/phone-remote-mix make seed
make worker-yolo-once
```

## Download A Real Detection Dataset

Download a bounded CPPE-5 object-detection subset from Hugging Face into the configured data disk:

```bash
set -a
. ./.env.local
set +a
export HF_HOME=/path/to/perceptionlab-data/cache/huggingface
export HF_HUB_CACHE=$HF_HOME/hub
export HF_DATASETS_CACHE=$HF_HOME/datasets

cd worker
UV_CACHE_DIR=../.perceptionlab/cache/uv uv run perception-worker ingest-hf \
  rishitdagli/cppe-5 \
  --target-name cppe5-mvp-40 \
  --classes Coverall,Face_Shield,Gloves,Goggles,Mask \
  --split train \
  --max-samples 40
```

Push the downloaded manifest into a running API:

```bash
PERCEPTIONLAB_API_BASE_URL=http://127.0.0.1:8080 \
PERCEPTIONLAB_SEED_DATASET_ROOT=/path/to/perceptionlab-data/datasets/cppe5-mvp-40 \
node scripts/seed-demo-dataset.mjs
```

Consume one queued training job from PostgreSQL with the worker:

```bash
make worker-once
```

Or run it manually:

```bash
cd worker
PERCEPTIONLAB_DATABASE_URL=postgres://perceptionlab:perceptionlab@127.0.0.1:55432/perceptionlab \
PERCEPTIONLAB_ARTIFACT_ROOT=/path/to/perceptionlab-data/artifacts \
UV_CACHE_DIR=../.perceptionlab/cache/uv uv run perception-worker process-once \
  --repository-backend postgres \
  --trainer tiny_torch
```

## API Smoke Flow

Create a dataset:

```bash
curl -sS -X POST http://127.0.0.1:8080/datasets \
  -H 'content-type: application/json' \
  -d '{
    "name": "desk-objects-v1",
    "description": "Desk object detection demo",
    "task_type": "object_detection",
    "classes": ["cup", "book"]
  }'
```

Upload a sample after replacing `<dataset_id>`:

```bash
curl -sS -X POST http://127.0.0.1:8080/datasets/<dataset_id>/samples \
  -F 'width=640' \
  -F 'height=480' \
  -F 'file=@<image.jpg>;type=image/jpeg'
```

Create a dataset version after at least one sample and annotation exist:

```bash
curl -sS -X POST http://127.0.0.1:8080/datasets/<dataset_id>/versions \
  -H 'content-type: application/json' \
  -d '{
    "version_name": "v1",
    "split_config": { "train": "70", "validation": "20", "test": "10" },
    "created_by": "local-user"
  }'
```

Create a queued training job after replacing `<dataset_version_id>`:

```bash
curl -sS -X POST http://127.0.0.1:8080/training-jobs \
  -H 'content-type: application/json' \
  -d '{
    "dataset_version_id": "<dataset_version_id>",
    "model_family": "tiny_torch",
    "base_model": null,
    "hyperparameters": {
      "epochs": 2,
      "batch_size": 1,
      "image_size": 64,
      "learning_rate": 0.01
    }
  }'
```

Process one queued job with the Python worker:

```bash
cd worker
PERCEPTIONLAB_DATABASE_URL=postgres://perceptionlab:perceptionlab@127.0.0.1:55432/perceptionlab \
PERCEPTIONLAB_ARTIFACT_ROOT=/path/to/perceptionlab-data/artifacts \
UV_CACHE_DIR=../.perceptionlab/cache/uv uv run perception-worker process-once \
  --repository-backend postgres \
  --trainer tiny_torch
```

Transition a local demo job before registering a model:

```bash
curl -sS -X PATCH http://127.0.0.1:8080/training-jobs/<job_id>/status \
  -H 'content-type: application/json' \
  -d '{"next_status": "running", "error_message": null}'
curl -sS -X PATCH http://127.0.0.1:8080/training-jobs/<job_id>/status \
  -H 'content-type: application/json' \
  -d '{"next_status": "succeeded", "error_message": null}'
```

Model registry and inference routes are wired for registered models:

```bash
curl -sS -X POST http://127.0.0.1:8080/models \
  -H 'content-type: application/json' \
  -d '{
    "training_job_id": "<job_id>",
    "name": "desk-objects-demo",
    "version": "v1",
    "artifact_uri": "file:///tmp/perceptionlab/demo-model.pt",
    "metrics_summary": { "mAP50": "0.91", "classes": "cup,book" }
  }'
curl -sS http://127.0.0.1:8080/models
curl -sS -X POST http://127.0.0.1:8080/models/<model_id>/exports \
  -H 'content-type: application/json' \
  -d '{"format": "onnx"}'
make worker-export-once
curl -sS -X POST http://127.0.0.1:8080/models/compare \
  -H 'content-type: application/json' \
  -d '{
    "model_ids": ["<baseline_model_id>", "<challenger_model_id>"],
    "metric_name": "mAP50"
  }'
curl -sS -X POST http://127.0.0.1:8080/models/<model_id>/promote
curl -sS -X POST http://127.0.0.1:8080/models/<model_id>/infer \
  -F 'confidence_threshold=0.25' \
  -F 'image=@<image.jpg>;type=image/jpeg'
```

## Model Exports And Mobile Compression

`POST /models/{model_id}/exports` queues an export and answers with status `queued`. The Python worker converts the artifact, benchmarks it, and moves the export to `succeeded` or `failed` with a readable error:

```bash
curl -sS -X POST http://127.0.0.1:8080/models/<model_id>/exports \
  -H 'content-type: application/json' \
  -d '{"format": "onnx", "precision": "fp16"}'
make worker-export-once
curl -sS http://127.0.0.1:8080/models/<model_id>/exports
```

| Precision | Method | Needs |
| --- | --- | --- |
| `fp32` (default) | plain ONNX graph | nothing |
| `fp16` | FP16 weights and compute, FP32 inputs and outputs | nothing |
| `int8` | static post-training quantization of the weighted layers | a YOLO model and a calibration dataset |

INT8 needs representative frames. Build them from the dataset version the model was trained on, then check them:

```bash
make calibration-build VERSION=<dataset_version_id>
cd worker && UV_CACHE_DIR=../.perceptionlab/cache/uv uv run --extra ml perception-worker \
  calibration-validate ../.perceptionlab/calibration/<dataset_version_id> --min-frames 100
```

A calibration dataset lives in `.perceptionlab/calibration/<dataset_version_id>/` as `calibration.json` plus `images/`. It holds train and validation frames only. Validation fails on missing, altered, unreadable, or test-split frames, and warns below 100 frames or when a class is missing.

Each succeeded export carries a benchmark summary, described by [contracts/mobile_benchmark_summary.schema.json](contracts/mobile_benchmark_summary.schema.json). The same values are merged in the model `metrics_summary` under `<format>_<precision>.<field>`, for example `onnx_int8.artifact_size_mb`, so `POST /models/compare` can rank models on them. Latencies are measured with ONNX Runtime on the worker host CPU, not on a phone. mAP50 is measured on the validation split and left out when the version has none.

An `artifact_uri` that points to no file ends as a failed export, so export a model registered by the worker. Exports, like training jobs, need the PostgreSQL backend: with the transient backend they stay `queued`. Exporting a YOLO model also reads the images of its dataset version, so the worker needs access to the API storage root.

## Simple CLI

The local CLI wraps the most common smoke-check calls:

```bash
npm run cli -- health
npm run cli -- datasets
npm run cli -- models
npm run cli -- create-dataset --name desk-objects-v1 --classes cup,book --description "Desk demo"
npm run cli -- openapi
```

Use `--base-url` before the command to target another API:

```bash
npm run cli -- --base-url http://127.0.0.1:8080 health
```

## Hugging Face Dataset Ingestion

Keep the Hugging Face token in local environment only:

```bash
HF_TOKEN=<redacted>
PERCEPTIONLAB_DATA_ROOT=/path/to/perceptionlab-data/datasets
```

Materialize a small external dataset slice through the worker:

```bash
cd worker
UV_CACHE_DIR=../.perceptionlab/cache/uv uv run perception-worker ingest-hf owner/desk-objects \
  --target-name desk-objects-hf \
  --classes cup,book \
  --split train \
  --max-samples 10
```

The command writes `images/`, `labels/`, and `manifest.json` under `PERCEPTIONLAB_DATA_ROOT/<target-name>`.

## Seed Demo Dataset

The demo seed lives in `datasets/seed/` and contains one generated PNG sample, matching YOLO labels, and a manifest for `desk-objects-v1`.

Validate the seed assets:

```bash
npm run validate:seed
```

With the API running, seed the local transient API:

```bash
sh scripts/seed_demo_dataset.sh
```

## Benchmarks

Inference latency benchmark harness:

```bash
npm run benchmark:inference -- --model-id <model_id> --iterations 10
```

Benchmark notes live in [doc/benchmarks/inference-latency.md](doc/benchmarks/inference-latency.md).

## Product References

- [Product spec](doc/specs/product-spec.md)
- [Architecture spec](doc/specs/architecture-spec.md)
- [API spec](doc/specs/api-spec.md)
- [Domain model](doc/specs/domain-model.md)
- [Product modules](doc/specs/modules.md)
- [Requirements](doc/specs/requirements.md)
- [Roadmap](doc/specs/roadmap.md)
- [Demo spec](doc/specs/demo-spec.md)
- [QA BDD](doc/quality/qa-bdd.md)
- [Acceptance matrix](doc/quality/acceptance-matrix.md)
- [Design patterns](doc/architecture/design-patterns.md)
- [Architecture review checklist](doc/architecture/review-checklist.md)
