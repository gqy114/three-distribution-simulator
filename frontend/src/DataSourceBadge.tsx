import { DATA_SOURCE_DESCRIPTIONS, DATA_SOURCE_LABELS } from "./domain/dataCapabilities";
import type { DataSource } from "./domain/dataCapabilities";

export function DataSourceBadge({ source }: { source: DataSource }) {
  return (
    <span className="source-badge" data-source={source} role="status" aria-live="polite"
      title={DATA_SOURCE_DESCRIPTIONS[source]}>
      <i aria-hidden="true" />{DATA_SOURCE_LABELS[source]}
    </span>
  );
}
