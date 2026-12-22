import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import { buildExperimentRows } from '../../web/src/dashboard/features/experiments/experiment-comparison.js';

const TRAINING_JOBS = [
  {
    id: 'job_01',
    base_model: 'yolo11n.pt',
    hyperparameters: { epochs: 20, batch_size: 4, image_size: 640, learning_rate: 0.01 },
  },
];

const QUANTIZED_MODEL = {
  id: 'mdl_01',
  name: 'desk-yolo',
  version: 'v1',
  training_job_id: 'job_01',
  dataset_version_id: 'dsv_01',
  model_family: 'yolo_finetune',
  artifact_uri: 'file:///artifacts/best.pt',
  status: 'candidate',
  metrics_summary: {
    mAP50: '0.71',
    'onnx_int8.compression_method': 'ptq_static',
    'onnx_int8.export_runtime': 'onnxruntime-1.32.0-cpu',
    'onnx_int8.artifact_size_mb': '3.1',
    'onnx_int8.warm_latency_p50_ms': '18.25',
    'onnx_int8.mAP50': '0.67',
    'onnx_fp32.compression_method': 'none',
    'onnx_fp32.export_runtime': 'onnxruntime-1.32.0-cpu',
    'onnx_fp32.artifact_size_mb': '10.4',
    'onnx_fp32.warm_latency_p50_ms': '31',
    'onnx_fp32.mAP50': '0.7',
  },
};

describe('experiment comparison table', () => {
  it('lists the trained artifact followed by its exported variants', () => {
    const rows = buildExperimentRows({ models: [QUANTIZED_MODEL], trainingJobs: TRAINING_JOBS });

    assert.deepEqual(
      rows.map((row) => [row.id, row.format, row.precision, row.method]),
      [
        ['mdl_01', 'pt', 'fp32', 'trained'],
        ['mdl_01-onnx_fp32', 'onnx', 'fp32', 'none'],
        ['mdl_01-onnx_int8', 'onnx', 'int8', 'ptq_static'],
      ],
    );
    assert.equal(rows[0].training, 'yolo11n.pt / 20 epochs / 640 px / lr 0.01');
    assert.equal(rows[2].sizeLabel, '3.1 MB');
    assert.equal(rows[2].latencyLabel, '18.3 ms');
    assert.equal(rows[2].runtime, 'onnxruntime-1.32.0-cpu');
  });

  it('measures the accuracy drop against the FP32 export only', () => {
    const rows = buildExperimentRows({ models: [QUANTIZED_MODEL], trainingJobs: TRAINING_JOBS });

    assert.equal(rows[0].map50DropLabel, 'n/a');
    assert.equal(rows[1].map50DropLabel, 'baseline');
    assert.equal(rows[2].map50DropLabel, '-3.0 pts');
  });

  it('shows n/a instead of inventing values that were not measured', () => {
    const [row] = buildExperimentRows({
      models: [{ id: 'mdl_02', name: 'tiny', version: 'v1', status: 'candidate', metrics_summary: {} }],
      trainingJobs: [],
    });

    assert.equal(row.map50Label, 'n/a');
    assert.equal(row.sizeLabel, 'n/a');
    assert.equal(row.latencyLabel, 'n/a');
    assert.equal(row.training, 'n/a');
  });

  it('ranks models by trained mAP50 and keeps variants next to their model', () => {
    const rows = buildExperimentRows({
      models: [
        { id: 'unscored', metrics_summary: { train_loss: '0.4' } },
        { id: 'weak', metrics_summary: { mAP50: '0.2' } },
        QUANTIZED_MODEL,
      ],
      trainingJobs: TRAINING_JOBS,
    });

    assert.deepEqual(
      rows.map((row) => row.id),
      ['mdl_01', 'mdl_01-onnx_fp32', 'mdl_01-onnx_int8', 'weak', 'unscored'],
    );
  });

  it('accepts missing payloads', () => {
    assert.deepEqual(buildExperimentRows({}), []);
  });
});
