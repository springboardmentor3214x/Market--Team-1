import { useEffect, useState } from "react";
import { api } from "./api";
import Charts from "./Charts.jsx";

const MARKETS = ["NSE", "BSE", "NYSE", "NASDAQ"];
const PERIODS = ["1mo", "3mo", "6mo", "1y", "2y", "5y"];
const TABS = ["overview", "technical", "fundamental", "news", "risk", "workflow"];
const pct = (v) => (v == null ? "n/a" : `${(v * 100).toFixed(1)}%`);
const num = (v, d = 2) => (v == null ? "n/a" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));

export default function Workspace({ token, user, setUser, onLogout }) {
  const [market, setMarket] = useState(user.preferred_market);
  const [period, setPeriod] = useState(user.preferred_period);
  const [query, setQuery] = useState("");
  const [peers, setPeers] = useState("");
  const [matches, setMatches] = useState([]);
  const [watch, setWatch] = useState([]);
  const [history, setHistory] = useState([]);
  const [report, setReport] = useState(null);
  const [tab, setTab] = useState("overview");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const call = (p, o = {}) => api(p, { token, ...o });

  const refresh = () => {
    call("/watchlist").then(setWatch).catch(() => {});
    call("/research").then(setHistory).catch(() => {});
  };
  useEffect(refresh, []);

  async function search() {
    setError(""); setMatches([]);
    try { setMatches(await call(`/stocks/search?q=${encodeURIComponent(query)}&market=${market}`)); }
    catch (e) { setError(e.message); }
  }
  async function research(q = query) {
    if (!q.trim()) return setError("Enter a company name or ticker.");
    setBusy(true); setError(""); setReport(null); setMatches([]);
    try {
      const body = { query: q, market, period, peers: peers.split(",").map((s) => s.trim()).filter(Boolean) };
      setReport(await call("/research", { method: "POST", body })); setTab("overview"); refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function openTask(id) {
    setError("");
    try { const r = await call(`/research/${id}`); setReport(r); setTab("overview"); }
    catch (e) { setError(e.message); }
  }
  async function savePrefs() {
    try { setUser(await call("/users/preferences", { method: "PUT", body: { preferred_market: market, preferred_period: period } })); }
    catch (e) { setError(e.message); }
  }
  async function toggleWatch() {
    const t = report.task.ticker;
    try {
      if (watch.some((w) => w.ticker === t)) await call(`/watchlist/${t}`, { method: "DELETE" });
      else await call("/watchlist", { method: "POST", body: { ticker: t, name: report.profile?.name, market: report.task.market } });
      refresh();
    } catch (e) { setError(e.message); }
  }

  const R = report?.results || {};
  const inWatch = report && watch.some((w) => w.ticker === report.task.ticker);

  return (
    <div className="shell">
      <aside>
        <h2>Stock Research Desk</h2>
        <p className="muted small">{user.email}</p>
        <section>
          <h3>Defaults</h3>
          <div className="row">
            <select value={market} onChange={(e) => setMarket(e.target.value)} aria-label="Market">{MARKETS.map((m) => <option key={m}>{m}</option>)}</select>
            <select value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Analysis period">{PERIODS.map((p) => <option key={p}>{p}</option>)}</select>
          </div>
          <button className="ghost" onClick={savePrefs}>Save as my defaults</button>
        </section>
        <section>
          <h3>Watchlist</h3>
          {watch.length === 0 && <p className="muted small">Nothing saved yet. Open a report and choose “Add to watchlist”.</p>}
          {watch.map((w) => (
            <button key={w.ticker} className="item" onClick={() => { setQuery(w.ticker); if (w.market) setMarket(w.market); research(w.ticker); }}>
              <b>{w.ticker}</b><span>{w.name}</span>
            </button>
          ))}
        </section>
        <section>
          <h3>Past research</h3>
          {history.length === 0 && <p className="muted small">Your reports will appear here.</p>}
          {history.slice(0, 12).map((h) => (
            <button key={h.task_id} className="item" onClick={() => openTask(h.task_id)}>
              <b>{h.ticker}</b><span>{h.period} · {h.status} · {new Date(h.created_at).toLocaleDateString()}</span>
            </button>
          ))}
        </section>
        <button className="ghost" onClick={onLogout}>Log out</button>
      </aside>

      <main>
        <form className="search" onSubmit={(e) => { e.preventDefault(); research(); }}>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Company or ticker, e.g. Infosys, TCS, AAPL" aria-label="Company or ticker" />
          <input value={peers} onChange={(e) => setPeers(e.target.value)} placeholder="Peers (optional): WIPRO.NS, HCLTECH.NS" aria-label="Peer tickers" />
          <button type="button" className="ghost" onClick={search} disabled={!query.trim()}>Find matches</button>
          <button disabled={busy}>{busy ? "Analysing…" : "Run research"}</button>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        {matches.length > 0 && (
          <div className="matches">{matches.map((m) => (
            <button key={m.symbol} className="item" onClick={() => { setQuery(m.symbol); research(m.symbol); }}><b>{m.symbol}</b><span>{m.name} · {m.currency}</span></button>
          ))}</div>
        )}
        {busy && <p className="muted">Collecting prices and statements, then running four agents. This can take 10–30 seconds.</p>}
        {!report && !busy && <p className="empty">Search for a company to see its fundamentals, price indicators, news and risks in one place.</p>}

        {report && (
          <article>
            <header className="head">
              <div>
                <h1>{report.profile?.name || report.task.ticker} <small>{report.task.ticker}</small></h1>
                <p className="muted small">{report.task.market} · {report.task.period} · status: {report.task.status}
                  {report.source && <> · data from {report.source.provider}, retrieved {new Date(report.source.retrieved_at).toLocaleString()}, last trading day {report.source.last_trading_date}</>}</p>
              </div>
              <button className="ghost" onClick={toggleWatch}>{inWatch ? "Remove from watchlist" : "Add to watchlist"}</button>
            </header>
            <nav role="tablist">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>)}</nav>
            {tab === "overview" && <Overview report={report} />}
            {tab === "technical" && <Technical r={R.technical} currency={report.profile?.currency} />}
            {tab === "fundamental" && <Fundamental r={R.fundamental} />}
            {tab === "news" && <News r={R.news} />}
            {tab === "risk" && <Risk r={R.risk} />}
            {tab === "workflow" && <Workflow s={report.supervisor} />}
          </article>
        )}
      </main>
    </div>
  );
}

const Failed = ({ r, name }) => (!r ? <p className="muted">The {name} agent was not run.</p>
  : r.status === "failed" ? <p className="error">The {name} analysis is unavailable: {r.error || r.summary}</p> : null);
const Limits = ({ r }) => r?.data_limitations?.length ? (
  <details><summary>Data limitations ({r.data_limitations.length})</summary><ul>{r.data_limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></details>) : null;
const Summary = ({ r }) => <p className="summary">{r.summary}<span className="tag">{r.explanation_source === "llm" ? "AI-written explanation of calculated values" : "template explanation"}</span></p>;

function Overview({ report }) {
  const R = report.results, p = report.profile;
  return (
    <div>
      {p?.description && <p className="desc">{p.description.slice(0, 480)}{p.description.length > 480 ? "…" : ""}</p>}
      {p && <p className="muted small">{[p.sector, p.industry, p.currency, p.country].filter(Boolean).join(" · ")}</p>}
      <div className="grid">
        {["fundamental", "technical", "news", "risk"].map((k) => (
          <div className="card" key={k}><h3>{k}</h3>
            {R[k] ? <><p className="status">{R[k].status}</p>
              <p>{k === "technical" ? `Trend: ${R[k].trend}` : k === "fundamental" ? `View: ${R[k].view}` : k === "news" ? `Sentiment: ${R[k].net_sentiment}` : `Risk: ${R[k].risk_level}`}</p></> : <p className="muted">not run</p>}
          </div>))}
      </div>
      {report.validation && <details open><summary>Data quality checks</summary>
        <p className="small">{report.validation.rows_received} rows received, {report.validation.rows_after_validation} usable.</p>
        {report.validation.issues.length ? <ul>{report.validation.issues.map((i, k) => <li key={k}>{i}</li>)}</ul> : <p className="small">No missing values, duplicate dates or inconsistent prices found.</p>}</details>}
      {report.sources?.length > 0 && <details><summary>Sources ({report.sources.length})</summary><ul className="src">{report.sources.map((s, i) => (
        <li key={i}><a href={s.url} target="_blank" rel="noreferrer">{s.title}</a><span className="muted small"> {s.published_at ? `published ${new Date(s.published_at).toLocaleDateString()}, ` : ""}retrieved {new Date(s.retrieved_at).toLocaleString()}</span></li>))}</ul></details>}
    </div>
  );
}

function Technical({ r, currency }) {
  if (!r || r.status === "failed") return <><Failed r={r} name="technical" />{r?.data_limitations && <Limits r={r} />}</>;
  const off = Object.entries(r.indicator_availability || {}).filter(([, v]) => !v.available);
  const v = r.volatility || {};
  return (<div><Summary r={r} />
    <p className="muted small">Period analysed: {r.period_used?.start} to {r.period_used?.end} ({r.period_used?.trading_days} trading days) · overall picture: <b>{r.trend.replace("_", " ")}</b></p>
    {off.length > 0 && <p className="warn">Not enough history for: {off.map(([k, x]) => `${k.toUpperCase()} (needs ${x.required_trading_days} days, have ${x.have})`).join("; ")}. Choose a longer period to include them.</p>}
    <Charts s={r.series} currency={currency} />
    <h3>What the indicators show</h3>
    <ul className="conds">{r.signals.map((s) => <li key={s.name}><b>{s.name}</b> <span className={`pill ${s.direction === "bullish" ? "positive" : s.direction === "bearish" ? "negative" : ""}`}>{s.direction}</span><p className="small">{s.detail}</p></li>)}</ul>
    <h3>Historical volatility</h3>
    <p className="small">{pct(v.annualised)} annualised over {v.from} to {v.to} ({v.return_observations} daily returns); the latest 21-day figure is {pct(v.latest_21d_annualised)}. Method: {v.method}.</p>
    <p className="muted small">Settings used: SMA {r.parameters?.sma?.join("/")}, EMA {r.parameters?.ema?.join("/")}, RSI {r.parameters?.rsi}, MACD {r.parameters?.macd?.join("/")}. {r.disclaimer}</p><Limits r={r} /></div>);
}

function Fundamental({ r }) {
  if (!r || r.status === "failed") return <Failed r={r} name="fundamental" />;
  const m = r.metrics;
  const rows = [["Revenue growth (YoY)", pct(m.revenue_growth_yoy)], ["Net margin", pct(m.net_margin)], ["Operating margin", pct(m.operating_margin)],
    ["Debt / equity", num(m.debt_to_equity)], ["Current ratio", num(m.current_ratio)], ["ROE", pct(m.roe)], ["P/E", num(m.pe)], ["P/B", num(m.pb)], ["EPS", num(m.eps)]];
  return (<div><Summary r={r} />
    <div className="grid">{rows.map(([k, v]) => <div className="card" key={k}><h3>{k}</h3><p className="big">{v}</p></div>)}</div>
    <h3>Historical comparison</h3>
    <table><thead><tr><th>Period</th><th>Revenue</th><th>Net income</th><th>Net margin</th><th>Revenue growth</th></tr></thead><tbody>
      {r.history.map((h) => <tr key={h.period}><td>{h.period}</td><td>{num(h.revenue, 0)}</td><td>{num(h.net_income, 0)}</td><td>{pct(h.net_margin)}</td><td>{pct(h.revenue_growth)}</td></tr>)}</tbody></table>
    {r.peer_comparison.length > 0 && <><h3>Peers (provider ratios)</h3><table><thead><tr><th>Ticker</th><th>P/E</th><th>P/B</th><th>ROE</th><th>Debt/equity</th></tr></thead><tbody>
      {r.peer_comparison.map((p) => <tr key={p.symbol}><td>{p.symbol}</td><td>{num(p.pe)}</td><td>{num(p.pb)}</td><td>{pct(p.roe)}</td><td>{num(p.debt_to_equity)}</td></tr>)}</tbody></table></>}
    {Object.keys(r.reference_check).length > 0 && <p className="muted small">Cross-check with provider ratios: {Object.entries(r.reference_check).map(([k, v]) => `${k.toUpperCase()} ${v.calculated} vs ${v.provider} (${v.difference_pct}% apart)`).join("; ")}</p>}
    <Limits r={r} /></div>);
}

const KIND = { official_announcement: "Official filing", press_release: "Company press release", news_report: "News report" };
function News({ r }) {
  if (!r || r.status === "failed") return <><Failed r={r} name="news" />{r?.data_limitations && <Limits r={r} />}</>;
  return (<div><Summary r={r} />
    <p className="muted small">{r.company_name} ({r.symbol}) · {r.processing?.analysed} items analysed · {r.processing?.duplicates_removed} duplicates and {r.processing?.irrelevant_removed} unrelated articles removed</p>
    <p className="small"><b>Official announcements:</b> {r.official_announcements?.status}</p>
    {r.important_events?.length > 0 && <><h3>Important events</h3><table><thead><tr><th>Event</th><th>Items</th><th>Confirmation</th></tr></thead><tbody>
      {r.important_events.map((e) => <tr key={e.event}><td style={{ textTransform: "capitalize" }}>{e.event}</td><td>{e.count}</td><td>{e.confirmation}</td></tr>)}</tbody></table></>}
    {r.conflicting_reports.length > 0 && <><h3>Conflicting reports</h3>{r.conflicting_reports.map((c, i) => (
      <div key={i} className="warn"><p>{c.summary}</p>{c.sources.map((s) => <p key={s.url} className="small"><a href={s.url} target="_blank" rel="noreferrer">{s.publisher || "source"}: {s.title}</a></p>)}</div>))}</>}
    {r.uncertain_information.length > 0 && <><h3>Uncertain information</h3><ul>{r.uncertain_information.map((u, i) => <li key={i} className="small">{u}</li>)}</ul></>}
    <h3>Articles and announcements</h3>
    <ul className="news">{r.items.map((n) => (<li key={n.url}>
      <a href={n.url} target="_blank" rel="noreferrer">{n.title}</a>
      <span className={`pill ${n.sentiment}`}>{n.sentiment}</span><span className={`pill kind ${n.source_kind}`}>{KIND[n.source_kind]}</span>
      <p className="muted small">{n.publisher} · {n.published_at ? new Date(n.published_at).toLocaleDateString() : "date unavailable"}{n.events.length ? ` · ${n.events.join(", ")}` : ""}
        {n.verification === "unverified_language" && " · unconfirmed wording"}{n.also_reported_by.length ? ` · also reported by ${n.also_reported_by.join(", ")}` : ""}</p>
      {n.summary ? <p className="small">{n.summary}</p> : <p className="small muted">Only the headline was available, so no summary is given.</p>}
      <p className="small muted">Sentiment ({n.sentiment_method}): {n.sentiment_reason}</p>
      {n.significance && <p className="small interp"><b>Why it may matter (interpretation, not from the source):</b> {n.significance}</p>}</li>))}</ul>
    {r.providers?.length > 0 && <p className="muted small">Sources queried: {r.providers.map((p) => `${p.name} (${p.status}${p.count ? `, ${p.count}` : ""})`).join("; ")}</p>}
    <p className="muted small">{r.disclaimer}</p><Limits r={r} /></div>);
}

const SEV = { high: "negative", medium: "amber", low: "", unrated: "" };
const LEVEL = { data: "from financial data", reported: "from news (unverified)", general: "general sector consideration" };

function RiskCard({ i }) {
  return (<li className="riskitem">
    <b>{i.title}</b> <span className={`pill ${SEV[i.severity]}`}>{i.severity === "unrated" ? "not rated" : i.severity}</span>
    <span className="pill kind">{LEVEL[i.evidence_level]}</span>
    <p className="small">{i.explanation}</p>
    {i.evidence.length > 0 && <p className="small muted">Evidence: {i.evidence.join(" ")}</p>}
    {i.sources.map((u) => <p key={u} className="small"><a href={u} target="_blank" rel="noreferrer">source</a></p>)}
  </li>);
}

function Risk({ r }) {
  if (!r || r.status === "failed") return <><Failed r={r} name="risk" />{r?.data_limitations && <Limits r={r} />}</>;
  const v = r.volatility, d = r.max_drawdown;
  return (<div><Summary r={r} />
    <div className="grid">
      <div className="card"><h3>Overall risk</h3><p className="big">{r.risk_level}</p></div>
      <div className="card"><h3>Volatility (annualised)</h3><p className="big">{pct(v.annualised)}</p><p className="small muted">{v.level}</p></div>
      <div className="card"><h3>Maximum drawdown</h3><p className="big">{num(d.max_drawdown_pct, 1)}%</p><p className="small muted">{d.peak_date} → {d.trough_date}</p></div>
    </div>
    <details open><summary>How the overall level was scored</summary><table><tbody>{r.score_breakdown.map((b) => <tr key={b.factor}><td>{b.factor}</td><td>{b.points}</td><td>{b.detail}</td></tr>)}</tbody></table></details>
    <h3>Historical volatility</h3><p className="small">{v.interpretation}</p>
    <p className="muted small">{v.method}. Bands: {v.bands}. Best day {v.best_day?.date} ({pct(v.best_day?.return)}), worst day {v.worst_day?.date} ({pct(v.worst_day?.return)}).</p>
    <h3>Maximum drawdown</h3><p className="small">{d.interpretation}</p><p className="muted small">Formula: {d.formula}.</p>
    <h3>Financial risks</h3>
    {r.financial_risks.length ? <ul className="riskitems">{r.financial_risks.map((i, k) => <RiskCard key={k} i={i} />)}</ul> : <p className="small">No financial risks were identified from the available data.</p>}
    <h3>Sector-related risks</h3><ul className="riskitems">{r.sector_risks.map((i, k) => <RiskCard key={k} i={i} />)}</ul>
    {r.unconfirmed_checks.length > 0 && <details><summary>Risks that could not be confirmed ({r.unconfirmed_checks.length})</summary><ul>{r.unconfirmed_checks.map((u, k) => <li key={k} className="small">{u}</li>)}</ul></details>}
    <h3>Conflicting findings across agents</h3>
    {r.conflicting_findings.length ? r.conflicting_findings.map((c, k) => (<div key={k} className="warn"><p><b>{c.agents.join(" vs ")}:</b> {c.finding}</p><p className="small">Why it matters: {c.why_it_matters}</p>
      {c.sources.map((s) => <p key={s.url} className="small"><a href={s.url} target="_blank" rel="noreferrer">{s.publisher || "source"}: {s.title}</a></p>)}</div>)) : <p className="small">No disagreements were found between the agents. Agreement does not remove risk.</p>}
    <h3>Missing or outdated information</h3>
    {r.missing_or_outdated.length ? <table><thead><tr><th>Area</th><th>Issue</th><th>Impact</th></tr></thead><tbody>{r.missing_or_outdated.map((g, k) => <tr key={k}><td>{g.area}</td><td>{g.issue}</td><td>{g.impact}</td></tr>)}</tbody></table> : <p className="small">No gaps were found.</p>}
    <h3>How reliable are the other agents' findings?</h3>
    <table><tbody>{Object.entries(r.agent_reliability).map(([k, x]) => <tr key={k}><td style={{ textTransform: "capitalize" }}>{k}</td><td><b>{x.level}</b></td><td className="small">{x.notes.join(" ")}</td></tr>)}</tbody></table>
    <h3>Alternative scenarios (hypothetical, not forecasts)</h3>
    <div className="grid wide">{r.scenarios.map((s) => (<div key={s.type} className="card"><h3>{s.name}</h3><p className="small">{s.description}</p>
      <p className="small"><b>Evidence now:</b></p><ul className="small">{s.supporting_evidence.map((e, k) => <li key={k}>{e}</li>)}</ul>
      <p className="small"><b>Would weaken it:</b> {s.would_weaken.join("; ")}</p></div>))}</div>
    <table><thead><tr><th>Statistical price range</th><th>Level</th><th>Note</th></tr></thead><tbody>{r.price_range_scenarios.map((s) => (
      <tr key={s.name}><td>{s.name}</td><td>{s.high ? `${num(s.low)} to ${num(s.high)}` : num(s.low)}</td><td className="small">{s.note}</td></tr>))}</tbody></table>
    <h3>Uncertainty and limitations</h3><ul>{r.uncertainty.map((u, k) => <li key={k} className="small">{u}</li>)}</ul>
    <p className="muted small">{r.disclaimer}</p></div>);
}

const STATE_NOTE = { ok: "completed", partial: "completed with limitations", unavailable: "no usable result", invalid: "rejected by validation", error: "failed", pending: "not run", retry: "retrying" };

function Workflow({ s }) {
  if (!s) return <p className="muted">No supervisor record is stored for this report.</p>;
  return (<div>
    <p className="summary">The Supervisor Agent ({s.framework}) planned this run, assigned each analysis to its specialist agent, checked every result, and retried temporary failures up to {s.max_retries} time(s). Overall status: <b>{s.status}</b>, in {s.duration_s}s.</p>
    <h3>Plan</h3>
    <p className="small">{s.plan.join(" → ")}</p>
    {s.plan_notes.map((n, i) => <p key={i} className="small muted">{n}</p>)}
    <h3>What each agent did</h3>
    <table><thead><tr><th>Agent</th><th>Result</th><th>Attempts</th><th>Time</th><th>Problems</th></tr></thead><tbody>
      {s.agent_runs.map((r) => (<tr key={r.agent}><td style={{ textTransform: "capitalize" }}>{r.agent}{r.added_by_dependency ? " (added automatically)" : ""}</td>
        <td className={r.state === "ok" || r.state === "partial" ? "bullish" : "bearish"}>{STATE_NOTE[r.state] || r.state}</td>
        <td>{r.attempts} of {r.max_attempts}</td><td>{r.duration_s}s</td>
        <td className="small">{[...r.errors, ...r.validation_issues].join(" ") || "none"}</td></tr>))}</tbody></table>
    {s.failure && <p className="error">{s.failure.message}</p>}
    {s.warnings.length > 0 && <><h3>Warnings kept for the report</h3>{s.warnings.map((w, i) => <p key={i} className="warn small">{w}</p>)}</>}
    {s.conflicts.length > 0 && <><h3>Conflicting findings preserved</h3><ul>{s.conflicts.map((c, i) => <li key={i} className="small">{c.finding} <span className="muted">(found by {c.detected_by})</span></li>)}</ul></>}
    <details><summary>Step-by-step trace ({s.trace.length} steps)</summary>
      <ol className="trace">{s.trace.map((e, i) => <li key={i} className="small"><span className="muted">{new Date(e.t).toLocaleTimeString()}</span> <b>{e.node}</b>: {e.message}</li>)}</ol></details>
    <p className="muted small">The validated results are handed to Module 8 (report generation) through <code>/research/{"{id}"}/report-input</code>. Unavailable analyses are left out; nothing is filled in.</p>
  </div>);
}
