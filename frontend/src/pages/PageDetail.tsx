import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  useApplyWebflow,
  useApproveSuggestion,
  useDismissFlag,
  useDismissSuggestion,
  useEditSuggestion,
  useOptimizeRun,
  usePage,
  useReviewFlag,
  type AeoBlocks,
  type Flag,
  type Page,
  type ResearchPayload,
  type Suggestion,
  type WebflowPush,
} from "../api";
import { Evidence, FlagBadge, SeverityPill, Sparkline, StatusPill } from "../components";

export default function PageDetail() {
  const { id } = useParams();
  const pageId = Number(id);
  const { data, isLoading, error } = usePage(pageId);
  const optimize = useOptimizeRun();

  if (isLoading) return <p>Loading…</p>;
  if (error) return <p className="error">Failed to load: {String(error)}</p>;
  if (!data) return null;

  const { page, metrics, flags, suggestions, events, webflow_pushes } = data;
  const activeSuggestion = suggestions.find(
    (s) => s.status === "proposed" || s.status === "edited" || s.status === "approved",
  );

  return (
    <div className="detail">
      <Link to="/" className="back">
        ← Back to queue
      </Link>
      <h1>{page.title ?? page.path}</h1>
      <a className="muted" href={page.canonical_url} target="_blank" rel="noreferrer">
        {page.canonical_url}
      </a>

      <section className="grid">
        <div className="card">
          <h3>Metadata</h3>
          <dl className="meta">
            <dt>Type</dt>
            <dd>{page.page_type}</dd>
            <dt>Published</dt>
            <dd>{fmt(page.published_at)}</dd>
            <dt>Last updated</dt>
            <dd>{fmt(page.last_updated_at)}</dd>
            <dt>Word count</dt>
            <dd>{page.word_count ?? "—"}</dd>
          </dl>
          <h4>Current title</h4>
          <p className="mono">{page.title ?? "—"}</p>
          <h4>Current meta</h4>
          <p className="mono">{page.meta_description ?? "—"}</p>
        </div>

        <div className="card">
          <h3>Search clicks (90d)</h3>
          <Sparkline points={metrics.gsc_clicks ?? []} color="#2563eb" />
          <h3>GA4 sessions (90d)</h3>
          <Sparkline points={metrics.ga4_sessions ?? []} color="#16a34a" />
        </div>
      </section>

      <section>
        <h2>Flags</h2>
        {flags.map((flag) => (
          <FlagRow key={flag.id} pageId={pageId} flag={flag} />
        ))}
      </section>

      <section>
        <div className="section-head">
          <h2>AI optimization</h2>
          <button className="btn" disabled={optimize.isPending} onClick={() => optimize.mutate([pageId])}>
            {optimize.isPending ? "Researching…" : activeSuggestion ? "Re-optimize" : "Optimize now"}
          </button>
        </div>
        {activeSuggestion ? (
          <SuggestionCard
            pageId={pageId}
            suggestion={activeSuggestion}
            page={page}
            pushes={webflow_pushes}
          />
        ) : (
          <p className="muted">
            No suggestion yet. “Optimize now” runs competitor research (top-10) + AEO generation.
          </p>
        )}
      </section>

      <section>
        <h2>History</h2>
        <ul className="timeline">
          {events.map((e) => (
            <li key={e.id}>
              <span className="mono small">{fmt(e.created_at)}</span> — <b>{e.user_email}</b>{" "}
              {e.action}
              {e.from_status && e.to_status ? ` (${e.from_status} → ${e.to_status})` : ""}
            </li>
          ))}
          {events.length === 0 && <li className="muted">No activity yet.</li>}
        </ul>
      </section>
    </div>
  );
}

function FlagRow({ pageId, flag }: { pageId: number; flag: Flag }) {
  const dismiss = useDismissFlag(pageId);
  const review = useReviewFlag(pageId);
  const [open, setOpen] = useState(false);
  return (
    <div className="card flagrow">
      <div className="flagrow-head">
        <FlagBadge type={flag.flag_type} />
        <SeverityPill severity={flag.severity} />
        <span className="score-chip">priority {flag.score.toFixed(0)}</span>
        <StatusPill status={flag.status} />
        <span className="spacer" />
        <button className="btn small" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide" : "Why?"}
        </button>
        {flag.status !== "in_review" && (
          <button className="btn small" onClick={() => review.mutate({ id: flag.id })}>
            Start review
          </button>
        )}
        <button
          className="btn small danger"
          onClick={() => dismiss.mutate({ id: flag.id, reason: "not worth it" })}
        >
          Dismiss
        </button>
      </div>
      {open && <Evidence data={flag.evidence} />}
    </div>
  );
}

function SuggestionCard({
  pageId,
  suggestion,
  page,
  pushes,
}: {
  pageId: number;
  suggestion: Suggestion;
  page: Page;
  pushes: WebflowPush[];
}) {
  const approve = useApproveSuggestion(pageId);
  const dismiss = useDismissSuggestion(pageId);
  const edit = useEditSuggestion(pageId);
  const applyWebflow = useApplyWebflow(pageId);
  const [title, setTitle] = useState(suggestion.edited_title ?? suggestion.suggested_title ?? "");
  const [meta, setMeta] = useState(suggestion.edited_meta ?? suggestion.suggested_meta ?? "");

  return (
    <div className="card suggestion">
      <div className="section-head">
        <span>
          Version {suggestion.version} · <StatusPill status={suggestion.status} /> ·{" "}
          <span className="muted small">
            {suggestion.model}
            {suggestion.cost_usd != null ? ` · $${suggestion.cost_usd}` : ""}
          </span>
        </span>
      </div>
      {suggestion.summary && <p className="summary">{suggestion.summary}</p>}

      <div className="diff">
        <div>
          <h4>Title</h4>
          <p className="mono muted">was: {page.title ?? "—"}</p>
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <h4>Meta description</h4>
          <p className="mono muted">was: {page.meta_description ?? "—"}</p>
          <textarea value={meta} onChange={(e) => setMeta(e.target.value)} rows={3} />
        </div>
      </div>

      <h4>Recommendations</h4>
      <ul className="recs">
        {(suggestion.recommendations ?? []).map((r, i) => (
          <li key={i}>
            <span className={`pill pill-${r.priority}`}>{r.priority}</span> <b>{r.type}</b>:{" "}
            {r.detail}
            {r.target_queries && r.target_queries.length > 0 && (
              <span className="muted small"> → {r.target_queries.join(", ")}</span>
            )}
          </li>
        ))}
      </ul>

      {suggestion.aeo && <AeoBlocksView aeo={suggestion.aeo} />}
      {suggestion.research && suggestion.research.length > 0 && (
        <ResearchView research={suggestion.research} />
      )}

      <div className="actions">
        <button className="btn" onClick={() => edit.mutate({ id: suggestion.id, title, meta })}>
          Save edits
        </button>
        <button className="btn primary" onClick={() => approve.mutate({ id: suggestion.id })}>
          Approve
        </button>
        <button className="btn danger" onClick={() => dismiss.mutate({ id: suggestion.id })}>
          Dismiss
        </button>
        <span className="spacer" />
        <button
          className="btn"
          disabled={suggestion.status !== "approved" || applyWebflow.isPending}
          title={suggestion.status !== "approved" ? "Approve first" : "Stage to Webflow"}
          onClick={() => applyWebflow.mutate({ id: suggestion.id })}
        >
          {applyWebflow.isPending ? "Staging…" : "Push to Webflow (staged)"}
        </button>
      </div>

      {pushes.length > 0 && (
        <p className="muted small">
          Webflow:{" "}
          {pushes.map((p) => (
            <span key={p.id}>
              <StatusPill status={p.status === "staged" ? "approved" : "dismissed"} /> {p.status} by{" "}
              {p.pushed_by} ({fmt(p.created_at)}){" "}
            </span>
          ))}
          — staged, not published.
        </p>
      )}
    </div>
  );
}

function AeoBlocksView({ aeo }: { aeo: AeoBlocks }) {
  return (
    <div className="aeo">
      {aeo.key_takeaways.length > 0 && (
        <div>
          <h4>Key takeaways</h4>
          <ul className="recs">
            {aeo.key_takeaways.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </div>
      )}
      {aeo.faqs.length > 0 && (
        <div>
          <h4>FAQs</h4>
          {aeo.faqs.map((f, i) => (
            <p key={i}>
              <b>{f.question}</b>
              <br />
              <span className="muted">{f.answer}</span>
            </p>
          ))}
        </div>
      )}
      {aeo.image_suggestions.length > 0 && (
        <div>
          <h4>Image suggestions</h4>
          <ul className="recs">
            {aeo.image_suggestions.map((img, i) => (
              <li key={i}>
                <b>{img.placement}</b> — alt: <span className="muted">{img.alt_text}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {aeo.data_points.length > 0 && (
        <div>
          <h4>Quality data to add</h4>
          <ul className="recs">
            {aeo.data_points.map((d, i) => (
              <li key={i}>
                {d.claim}
                {d.source_url ? (
                  <a href={d.source_url} target="_blank" rel="noreferrer" className="small">
                    {" "}
                    source
                  </a>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      )}
      {aeo.schema_markup.length > 0 && (
        <div>
          <h4>Schema markup</h4>
          {aeo.schema_markup.map((s) => (
            <span key={s} className="pill pill-low">
              {s}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function ResearchView({ research }: { research: ResearchPayload[] }) {
  return (
    <details className="research">
      <summary>Competitor research ({research.length} keyword{research.length > 1 ? "s" : ""})</summary>
      {research.map((r, i) => (
        <div key={i} className="research-kw">
          <h4>“{r.keyword}” — top results</h4>
          <ol className="small">
            {r.results.slice(0, 5).map((res) => (
              <li key={res.rank}>
                <a href={res.url} target="_blank" rel="noreferrer">
                  {res.title || res.url}
                </a>
              </li>
            ))}
          </ol>
          {r.people_also_ask.length > 0 && (
            <p className="small muted">People also ask: {r.people_also_ask.join(" · ")}</p>
          )}
          {r.common_headings.length > 0 && (
            <p className="small muted">Common headings: {r.common_headings.slice(0, 6).join(" · ")}</p>
          )}
        </div>
      ))}
    </details>
  );
}

function fmt(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString();
}
