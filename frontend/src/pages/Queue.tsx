import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useFlags, type QueueFilters } from "../api";
import { FlagBadge, ScoreBar, SeverityPill, StatusPill } from "../components";

const FLAG_TYPES = [
  "",
  "traffic_decay",
  "ranking_decay",
  "cadence_30",
  "cadence_60",
  "cadence_90",
  "cadence_180",
];

export default function Queue() {
  const navigate = useNavigate();
  const [filters, setFilters] = useState<QueueFilters>({ sort: "score" });
  const { data, isLoading, error } = useFlags(filters);

  return (
    <div>
      <div className="page-head">
        <h1>Review queue</h1>
        <p className="muted">
          Existing pages flagged for optimization, highest priority first. Click a row to review.
        </p>
      </div>

      <div className="filters">
        <label>
          Flag type
          <select
            value={filters.flag_type ?? ""}
            onChange={(e) => setFilters((f) => ({ ...f, flag_type: e.target.value || undefined }))}
          >
            {FLAG_TYPES.map((t) => (
              <option key={t} value={t}>
                {t || "All"}
              </option>
            ))}
          </select>
        </label>
        <label>
          Min score
          <input
            type="number"
            min={0}
            max={100}
            value={filters.min_score ?? ""}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                min_score: e.target.value ? Number(e.target.value) : undefined,
              }))
            }
          />
        </label>
        <label>
          Sort
          <select
            value={filters.sort}
            onChange={(e) => setFilters((f) => ({ ...f, sort: e.target.value }))}
          >
            <option value="score">Priority score</option>
            <option value="recent">Most recent</option>
          </select>
        </label>
      </div>

      {isLoading && <p>Loading…</p>}
      {error && <p className="error">Failed to load: {String(error)}</p>}

      {data && (
        <table className="queue">
          <thead>
            <tr>
              <th>Page</th>
              <th>Flag</th>
              <th>Severity</th>
              <th>Priority</th>
              <th>Status</th>
              <th>Suggestion</th>
            </tr>
          </thead>
          <tbody>
            {data.map((item) => (
              <tr key={item.id} onClick={() => navigate(`/pages/${item.page_id}`)}>
                <td>
                  <div className="page-title">{item.title ?? item.path}</div>
                  <div className="muted small">{item.path}</div>
                </td>
                <td>
                  <FlagBadge type={item.flag_type} />
                </td>
                <td>
                  <SeverityPill severity={item.severity} />
                </td>
                <td>
                  <ScoreBar score={item.score} />
                </td>
                <td>
                  <StatusPill status={item.status} />
                </td>
                <td>
                  {item.latest_suggestion_status ? (
                    <StatusPill status={item.latest_suggestion_status} />
                  ) : (
                    <span className="muted small">none</span>
                  )}
                </td>
              </tr>
            ))}
            {data.length === 0 && (
              <tr>
                <td colSpan={6} className="muted center">
                  No flags match these filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </div>
  );
}
