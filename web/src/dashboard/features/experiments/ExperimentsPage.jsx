import { useMemo } from 'react';
import { FlaskConical } from 'lucide-react';

import { usePerceptionDataContext } from '../../context/PerceptionDataContext.jsx';
import { Panel } from '../../components/Panel.jsx';
import { DataTable } from '../../components/DataTable.jsx';
import { StateChip } from '../../components/StateChip.jsx';
import { EmptyState } from '../../components/EmptyState.jsx';
import { buildExperimentRows } from './experiment-comparison.js';

const COLUMNS = [
  {
    key: 'model',
    header: 'Model',
    render: (row) => (
      <span className="flex flex-col">
        <strong>{row.model}</strong>
        <small className="text-subtle">{row.training}</small>
      </span>
    ),
  },
  {
    key: 'datasetVersionId',
    header: 'Dataset version',
    render: (row) => <span title={row.datasetVersionId}>{row.datasetVersionId.slice(-12)}</span>,
  },
  { key: 'format', header: 'Artifact', render: (row) => `${row.format} ${row.precision}` },
  { key: 'method', header: 'Method' },
  { key: 'map50Label', header: 'mAP50' },
  { key: 'map50DropLabel', header: 'vs FP32' },
  { key: 'sizeLabel', header: 'Size' },
  { key: 'latencyLabel', header: 'Latency p50' },
  { key: 'runtime', header: 'Runtime' },
  { key: 'status', header: 'Status', render: (row) => <StateChip status={row.status} /> },
];

export function ExperimentsPage() {
  const { payload } = usePerceptionDataContext();
  const rows = useMemo(
    () => buildExperimentRows({ models: payload.models, trainingJobs: payload.trainingJobs }),
    [payload.models, payload.trainingJobs],
  );

  return (
    <Panel
      id="experiments"
      title="Experiment comparison"
      action="latency measured on the worker host, not on a phone"
      icon={FlaskConical}
      wide
    >
      {rows.length === 0 ? (
        <EmptyState icon={FlaskConical} label="No trained model to compare" />
      ) : (
        <DataTable columns={COLUMNS} rows={rows} getRowKey={(row) => row.id} />
      )}
    </Panel>
  );
}
