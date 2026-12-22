BEGIN;

ALTER TABLE model_exports
  ADD COLUMN precision text NOT NULL DEFAULT 'fp32',
  ADD COLUMN benchmark_summary jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN locked_by text,
  ADD CONSTRAINT export_precision_check CHECK (precision IN ('fp32', 'fp16', 'int8')),
  ADD CONSTRAINT export_benchmark_summary_json_check CHECK (
    jsonb_typeof(benchmark_summary) = 'object'
  );

-- Until now the API recorded exports as succeeded without converting anything.
UPDATE model_exports
SET status = 'failed',
    error_message = 'recorded before the worker converted exports; request this export again'
WHERE status = 'succeeded';

CREATE INDEX model_exports_queue_idx ON model_exports(status, created_at);

COMMIT;
