const PRECISION_ORDER = ['fp32', 'fp16', 'int8'];
const VARIANT_KEY = /^(onnx|coreml)_(fp32|fp16|int8)\.(.+)$/;
const NOT_MEASURED = 'n/a';

// One row per trained model, followed by one row per exported variant found in its registry summary.
export function buildExperimentRows({ models, trainingJobs }) {
  const jobsById = new Map((trainingJobs ?? []).map((job) => [job.id, job]));

  return (models ?? [])
    .toSorted((left, right) => measured(right, 'mAP50', -1) - measured(left, 'mAP50', -1))
    .flatMap((model) => modelRows(model, jobsById.get(model.training_job_id)));
}

function modelRows(model, trainingJob) {
  const shared = {
    model: model.name ?? model.id,
    version: model.version ?? '',
    datasetVersionId: model.dataset_version_id ?? NOT_MEASURED,
    training: describeTraining(trainingJob),
    status: model.status ?? 'unknown',
  };
  const variants = exportedVariants(model.metrics_summary);
  const baseline = variants.find((variant) => variant.key === 'onnx_fp32');

  return [
    {
      ...shared,
      id: model.id,
      format: 'pt',
      precision: 'fp32',
      method: 'trained',
      map50Label: formatMap50(model.metrics_summary?.mAP50),
      map50DropLabel: NOT_MEASURED,
      sizeLabel: NOT_MEASURED,
      latencyLabel: NOT_MEASURED,
      runtime: NOT_MEASURED,
    },
    ...variants.map((variant) => ({
      ...shared,
      id: `${model.id}-${variant.key}`,
      format: variant.format,
      precision: variant.precision,
      method: variant.fields.compression_method ?? NOT_MEASURED,
      map50Label: formatMap50(variant.fields.mAP50),
      map50DropLabel: formatMap50Drop(variant, baseline),
      sizeLabel: formatQuantity(variant.fields.artifact_size_mb, 'MB'),
      latencyLabel: formatQuantity(variant.fields.warm_latency_p50_ms, 'ms'),
      runtime: variant.fields.export_runtime ?? NOT_MEASURED,
    })),
  ];
}

function exportedVariants(metricsSummary) {
  const variants = new Map();

  for (const [summaryKey, value] of Object.entries(metricsSummary ?? {})) {
    const match = VARIANT_KEY.exec(summaryKey);
    if (!match) continue;

    const [, format, precision, field] = match;
    const key = `${format}_${precision}`;
    const variant = variants.get(key) ?? { key, format, precision, fields: {} };
    variant.fields[field] = value;
    variants.set(key, variant);
  }

  return [...variants.values()].sort(
    (left, right) => right.format.localeCompare(left.format)
      || PRECISION_ORDER.indexOf(left.precision) - PRECISION_ORDER.indexOf(right.precision),
  );
}

function describeTraining(job) {
  if (!job?.hyperparameters) return NOT_MEASURED;

  const { epochs, image_size: imageSize, learning_rate: learningRate } = job.hyperparameters;
  return [
    job.base_model?.split('/').at(-1),
    `${epochs} epochs`,
    `${imageSize} px`,
    `lr ${Number(Number(learningRate).toPrecision(4))}`,
  ].filter(Boolean).join(' / ');
}

function formatMap50Drop(variant, baseline) {
  if (variant === baseline) return 'baseline';

  const value = toNumber(variant.fields.mAP50);
  const baselineValue = toNumber(baseline?.fields.mAP50);
  if (value === null || baselineValue === null) return NOT_MEASURED;

  const points = (value - baselineValue) * 100;
  return `${points > 0 ? '+' : ''}${points.toFixed(1)} pts`;
}

function formatMap50(value) {
  const numeric = toNumber(value);
  return numeric === null ? NOT_MEASURED : numeric.toFixed(3);
}

function formatQuantity(value, unit) {
  const numeric = toNumber(value);
  if (numeric === null) return NOT_MEASURED;

  return `${numeric < 0.1 ? Number(numeric.toPrecision(2)) : numeric.toFixed(1)} ${unit}`;
}

function measured(model, metricName, fallback) {
  return toNumber(model.metrics_summary?.[metricName]) ?? fallback;
}

function toNumber(value) {
  if (value === undefined || value === null || value === '') return null;

  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}
