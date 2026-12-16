import { useEffect, useState } from "react";
import { api } from "./api";
import Charts from "./Charts.jsx";

const MARKETS = ["NSE", "BSE", "NYSE", "NASDAQ"];
const PERIODS = ["1mo", "3mo", "6mo", "1y", "2y", "5y"];
const TABS = ["overview", "technical", "fundamental", "news", "risk"];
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
    try { const r = await call(`/research/${id}`); setReport({ ...r, profile: null }); setTab("overview"); }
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

function Risk({ r }) {
  if (!r || r.status === "failed") return <Failed r={r} name="risk" />;
  const L = ({ t, items }) => items?.length ? <><h3>{t}</h3><ul>{items.map((x, i) => <li key={i}>{x}</li>)}</ul></> : null;
  return (<div><Summary r={r} />
    <div className="grid"><div className="card"><h3>Volatility (annualised)</h3><p className="big">{pct(r.volatility_annualised)}</p></div>
      <div className="card"><h3>Max drawdown</h3><p className="big">{pct(r.max_drawdown.max_drawdown)}</p><p className="small muted">{r.max_drawdown.peak_date} → {r.max_drawdown.trough_date}</p></div>
      <div className="card"><h3>Risk level</h3><p className="big">{r.risk_level}</p></div></div>
    <L t="Conflicting findings" items={r.conflicting_findings} /><L t="Financial risks" items={r.financial_risks} /><L t="Sector risks" items={r.sector_risks} />
    <L t="Missing or outdated information" items={r.missing_or_outdated} />
    <h3>Illustrative scenarios (statistical, not forecasts)</h3>
    <table><thead><tr><th>Scenario</th><th>Price level</th><th>Note</th></tr></thead><tbody>{r.scenarios.map((s) => (
      <tr key={s.name}><td>{s.name}</td><td>{s.high ? `${num(s.low)} to ${num(s.high)}` : num(s.low)}</td><td>{s.note}</td></tr>))}</tbody></table>
    <L t="Uncertainty and limitations" items={r.uncertainty} /></div>);
}
