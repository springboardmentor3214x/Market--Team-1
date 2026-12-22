import React, { useCallback, useEffect, useState } from 'react';
import { api, BASE } from './api.js';
import TechnicalCharts from './Charts.jsx';

const MARKETS = [['NSE', 'India - NSE'], ['BSE', 'India - BSE'], ['US', 'US - NYSE/Nasdaq']];
const PERIODS = ['6mo', '1y', '2y', '5y'];
const fmt = (v, d = 2) => (v === null || v === undefined ? 'n/a' : Number(v).toFixed(d));
const pct = (v) => (v === null || v === undefined ? 'n/a' : `${(v * 100).toFixed(1)}%`);

/* ---------- Auth (registration + login) ---------- */
function AuthPage({ onToken }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError('');
    if (!/^\S+@\S+\.\S+$/.test(email)) return setError('Enter a valid email address.');
    if (mode === 'register' && password.length < 8) return setError('Password must be at least 8 characters.');
    setBusy(true);
    try {
      if (mode === 'register') await api('/auth/register', { method: 'POST', body: { email, password } });
      const { access_token } = await api('/auth/login', { method: 'POST', body: { email, password } });
      onToken(access_token);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <h1>{mode === 'login' ? 'Sign in' : 'Create your account'}</h1>
      <p className="muted">Research stocks with specialised analysis agents.</p>
      <form onSubmit={submit}>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'} required /></label>
        {error && <div className="error" role="alert">{error}</div>}
        <button disabled={busy}>{mode === 'login' ? 'Sign in' : 'Create account'}</button>
      </form>
      <p>
        <button className="ghost" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>
          {mode === 'login' ? 'Need an account? Register' : 'Have an account? Sign in'}
        </button>
      </p>
    </div>
  );
}

/* ---------- Result panels ---------- */
function Technical({ o }) {
  const l = o.latest;
  return (
    <>
      <div className="panel stats">
        <div>Close<b>{fmt(l.close)}</b></div><div>SMA 20<b>{fmt(l.sma_20)}</b></div><div>SMA 50<b>{fmt(l.sma_50)}</b></div>
        <div>RSI 14<b>{fmt(l.rsi_14, 1)}</b></div><div>MACD<b>{fmt(l.macd)}</b></div>
        <div>Volatility<b>{pct(o.volatility.annualised)}</b></div><div>Trend<b>{o.trend}</b></div>
      </div>
      <div className="panel"><h3>What the indicators show</h3><p>{o.explanation}</p>
        <ul className="plain">{o.conditions.map((c) => <li key={c.name}><b>{c.name}:</b> {c.detail}</li>)}</ul>
        {o.notes.map((n) => <p key={n} className="muted">{n}</p>)}
      </div>
      <div className="panel"><TechnicalCharts s={o.series} /></div>
    </>
  );
}

function Fundamental({ o }) {
  const m = o.metrics;
  const rows = [['P/E', fmt(m.pe_ratio, 1)], ['P/B', fmt(m.pb_ratio)], ['ROE', pct(m.roe)], ['Net margin', pct(m.net_margin)],
    ['Debt / equity', fmt(m.debt_to_equity)], ['Revenue growth (YoY)', pct(m.revenue_growth_yoy)], ['Net income growth (YoY)', pct(m.net_income_growth_yoy)]];
  return (
    <>
      <div className="panel"><h3>{o.company || o.ticker} {o.sector && <span className="muted">({o.sector})</span>}</h3><p>{o.explanation}</p></div>
      <div className="panel"><h3>Ratios (calculated in Python)</h3>
        <table><tbody>{rows.map(([k, v]) => <tr key={k}><th>{k}</th><td>{v}</td></tr>)}</tbody></table></div>
      {o.history.length > 0 && <div className="panel"><h3>History</h3><table><thead><tr><th>Period</th><th>Revenue</th><th>Net income</th><th>Margin</th></tr></thead>
        <tbody>{o.history.map((h) => <tr key={h.period}><td>{h.period}</td><td>{fmt(h.revenue, 0)}</td><td>{fmt(h.net_income, 0)}</td><td>{pct(h.net_margin)}</td></tr>)}</tbody></table></div>}
      {(o.data_issues.length > 0 || o.notes.length > 0) && <div className="panel"><h3>Data gaps and notes</h3>
        <ul className="plain">{[...o.data_issues, ...o.notes].map((n) => <li key={n}>{n}</li>)}</ul></div>}
    </>
  );
}

function News({ o }) {
  const cls = { positive: 'pos', negative: 'neg', neutral: 'neu' };
  return (
    <>
      <div className="panel"><p>{o.explanation}</p>{o.conflicts.map((c) => <p key={c} className="neg">{c}</p>)}
        {o.notes.map((n) => <p key={n} className="muted">{n}</p>)}</div>
      {o.articles.map((a) => (
        <div className="panel" key={a.url}>
          <span className={`pill ${cls[a.sentiment]}`}>{a.sentiment}</span>{' '}
          {a.is_stale && <span className="pill">older than 30 days</span>}{' '}
          {a.uncertain && <span className="pill">unconfirmed wording</span>}{' '}
          <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
          <div className="muted">{a.publisher || 'Unknown publisher'} - {a.published_at ? new Date(a.published_at).toLocaleDateString() : 'date unavailable'}
            {a.events.length > 0 && ` - ${a.events.join(', ')}`}</div>
          {a.event_summary && <p>{a.event_summary}</p>}
        </div>
      ))}
    </>
  );
}

function Risk({ o }) {
  const m = o.metrics;
  const list = (title, items) => items && items.length > 0 && <div className="panel"><h3>{title}</h3><ul className="plain">{items.map((i) => <li key={i}>{i}</li>)}</ul></div>;
  return (
    <>
      <div className="panel stats"><div>Overall risk level<b>{o.overall_risk_level}</b></div><div>Annualised volatility<b>{pct(m.annualised_volatility)}</b></div>
        <div>Max drawdown<b>{pct(m.max_drawdown)}</b></div><div>Peak<b>{m.drawdown_peak_date || 'n/a'}</b></div><div>Trough<b>{m.drawdown_trough_date || 'n/a'}</b></div></div>
      <div className="panel"><p>{o.explanation}</p><p>{o.volatility_assessment}</p><p>{o.drawdown_assessment}</p></div>
      {list('Conflicting findings', o.conflicts)}{list('Financial risks', o.financial_risks)}{list('Sector risks', o.sector_risks)}
      {list('Missing information', o.missing_information)}{list('Outdated or incomplete data', o.data_quality)}
      {list('Known', o.known)}{list('Uncertain (cannot be confirmed)', o.uncertain)}
      {list('Hypothetical scenarios', o.scenarios)}{list('Limitations', o.limitations)}
    </>
  );
}

function Overview({ task }) {
  return (
    <>
      <div className="panel"><h3>Analysis status</h3>
        <table><tbody>{Object.entries(task.agent_status || {}).map(([k, v]) => (
          <tr key={k}><th>{k}</th><td>{v}{task.errors?.[k] ? <span className="muted"> - {task.errors[k]}</span> : null}</td></tr>))}</tbody></table></div>
      {(task.warnings || []).length > 0 && <div className="panel"><h3>Warnings</h3><ul className="plain">{task.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
      <div className="panel"><h3>Differing signals between analyses</h3>
        {(task.conflicts || []).length === 0 ? <p>None identified among the completed analyses.</p> : (
          <ul className="plain">{task.conflicts.map((c, i) => (
            <li key={i}><b>{c.agents.join(' vs ')}:</b> {Object.entries(c).filter(([k]) => k.endsWith('_finding')).map(([, v]) => v).join('; ')}. <span className="muted">Why it matters: {c.why_it_matters}</span></li>))}</ul>)}
      </div>
    </>
  );
}

function Report({ task, call, token }) {
  const [rep, setRep] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    setRep(null); setErr('');
    if (['pending', 'running'].includes(task.status)) return;
    call(`/api/research/${task.task_id}/report`).then(setRep).catch((e) => setErr(e.message));
  }, [task.task_id, task.status, call]);

  async function download(format) {
    const res = await fetch(`${BASE}/api/research/${task.task_id}/report/download?format=${format}`, { headers: { Authorization: `Bearer ${token}` } });
    if (!res.ok) return setErr('Download failed.');
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url; a.download = `${task.ticker}_research_report.${format}`; a.click();
    URL.revokeObjectURL(url);
  }
  return (
    <div className="panel">
      <div className="bar"><button onClick={() => download('pdf')} disabled={!rep}>Download PDF</button>
        <button className="ghost" onClick={() => download('md')} disabled={!rep}>Download Markdown</button></div>
      {err && <div className="error" role="alert">{err}</div>}
      {!rep && !err && <p className="muted">Loading report...</p>}
      {rep && <><p><b>{rep.title}</b></p><p>{rep.summary}</p><pre className="report">{rep.markdown}</pre></>}
    </div>
  );
}

const PANELS = { technical: Technical, fundamental: Fundamental, news: News, risk: Risk };
const TABS = ['overview', 'technical', 'fundamental', 'news', 'risk', 'report'];

/* ---------- Workspace ---------- */
function Workspace({ token, onLogout }) {
  const call = useCallback((path, opts = {}) => api(path, { ...opts, token }).catch((e) => {
    if (e.status === 401) onLogout();
    throw e;
  }), [token, onLogout]);

  const [prefs, setPrefs] = useState({ preferred_market: 'NSE', preferred_period: '1y' });
  const [ticker, setTicker] = useState('');
  const [market, setMarket] = useState('NSE');
  const [period, setPeriod] = useState('1y');
  const [suggestions, setSuggestions] = useState([]);
  const [watchlist, setWatchlist] = useState([]);
  const [history, setHistory] = useState([]);
  const [task, setTask] = useState(null);
  const [tab, setTab] = useState('overview');
  const [progress, setProgress] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    const [w, h] = await Promise.all([call('/watchlist'), call('/research/history')]);
    setWatchlist(w); setHistory(h);
  }, [call]);

  useEffect(() => {
    call('/preferences').then((p) => { setPrefs(p); setMarket(p.preferred_market); setPeriod(p.preferred_period); }).catch(() => {});
    refresh().catch(() => {});
  }, [call, refresh]);

  useEffect(() => {
    if (ticker.trim().length < 2) return setSuggestions([]);
    const t = setTimeout(() => call(`/market/search?q=${encodeURIComponent(ticker)}&market=${market}`).then(setSuggestions).catch(() => setSuggestions([])), 300);
    return () => clearTimeout(t);
  }, [ticker, market, call]);

  async function savePrefs(next) {
    setPrefs(next);
    await call('/preferences', { method: 'PUT', body: next }).catch((e) => setError(e.message));
  }

  async function run(t = ticker, m = market, p = period) {
    if (!t.trim()) return setError('Enter a company name or ticker symbol.');
    setBusy(true); setError(''); setTask(null); setProgress(null);
    try {
      const name = suggestions.find((s) => s.ticker === t.trim().toUpperCase())?.name || t.trim();
      const { task_id } = await call('/api/research', { method: 'POST', body: { company_name: name, ticker: t.trim(), market: m, period: p } });
      let st;
      for (let i = 0; i < 200; i += 1) {   // poll every 1.5 s, up to 5 minutes
        st = await call(`/api/research/${task_id}/status`);
        setProgress(st);
        if (!['pending', 'running'].includes(st.status)) break;
        await new Promise((r) => setTimeout(r, 1500));
      }
      if (['pending', 'running'].includes(st.status)) throw new Error('Research is taking longer than expected. Open it from the history list later.');
      setTask(await call(`/api/research/${task_id}`)); setTab('overview'); await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); setProgress(null); }
  }

  async function openTask(id) {
    setError('');
    try { const data = await call(`/api/research/${id}`); setTask(data); setTicker(data.ticker); setMarket(data.market); setPeriod(data.period); setTab('overview'); }
    catch (e) { setError(e.message); }
  }

  async function addWatch() {
    try { await call('/watchlist', { method: 'POST', body: { ticker, market } }); await refresh(); }
    catch (e) { setError(e.message); }
  }

  return (
    <div className="shell">
      <aside className="rail">
        <h2>Stock research</h2>
        <h3>Defaults</h3>
        <select aria-label="Preferred market" value={prefs.preferred_market} onChange={(e) => savePrefs({ ...prefs, preferred_market: e.target.value })}>
          {MARKETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <select aria-label="Preferred analysis period" value={prefs.preferred_period} onChange={(e) => savePrefs({ ...prefs, preferred_period: e.target.value })}>
          {PERIODS.map((p) => <option key={p}>{p}</option>)}</select>
        <h3>Watchlist</h3>
        {watchlist.length === 0 && <p className="muted">No saved stocks yet. Run a search, then save it.</p>}
        <ul>{watchlist.map((s) => (
          <li key={s.saved_stock_id}>
            <button onClick={() => { setTicker(s.ticker); setMarket(s.market); run(s.ticker, s.market, period); }}>{s.ticker} <span className="muted">{s.market}</span></button>
            <button className="x" aria-label={`Remove ${s.ticker}`} onClick={() => call(`/watchlist/${s.saved_stock_id}`, { method: 'DELETE' }).then(refresh)}>x</button>
          </li>))}</ul>
        <h3>Research history</h3>
        {history.length === 0 && <p className="muted">Your past research will appear here.</p>}
        <ul>{history.slice(0, 15).map((h) => (
          <li key={h.task_id}><button onClick={() => openTask(h.task_id)}>{h.ticker} <span className="muted">{new Date(h.created_at).toLocaleDateString()} - {h.status}</span></button></li>))}</ul>
        <p><button className="ghost" style={{ color: '#fff', borderColor: '#3A475A' }} onClick={onLogout}>Sign out</button></p>
      </aside>

      <main>
        <form className="bar" onSubmit={(e) => { e.preventDefault(); run(); }}>
          <select aria-label="Market" value={market} onChange={(e) => setMarket(e.target.value)}>{MARKETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <input list="tickers" value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="Company name or ticker, e.g. INFY" aria-label="Company or ticker" />
          <datalist id="tickers">{suggestions.map((s) => <option key={s.symbol} value={s.ticker}>{s.name}</option>)}</datalist>
          <select aria-label="Period" value={period} onChange={(e) => setPeriod(e.target.value)}>{PERIODS.map((p) => <option key={p}>{p}</option>)}</select>
          <button disabled={busy}>{busy ? 'Researching...' : 'Run research'}</button>
          <button type="button" className="ghost" onClick={addWatch} disabled={!ticker.trim()}>Save to watchlist</button>
        </form>
        {error && <div className="error" role="alert">{error}</div>}

        {busy && progress && (
          <div className="panel" aria-live="polite"><h3>Research in progress</h3>
            <table><tbody>{progress.agents.map((a) => <tr key={a.agent}><th>{a.agent}</th><td>{a.status}{a.error ? <span className="muted"> - {a.error}</span> : null}</td></tr>)}</tbody></table></div>)}
        {!task && !busy && <div className="panel"><h2>Start with a stock</h2><p>Search by name or ticker, pick the market and period, then run research. A supervisor runs four analyses, retries temporary failures, and reports anything unavailable instead of filling it in.</p></div>}
        {task && (
          <>
            <h2>{task.ticker} <span className="muted">{task.market} - {task.period} - {task.status}</span></h2>
            <div className="tabs" role="tablist">{TABS.map((k) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{k[0].toUpperCase() + k.slice(1)}{task.results[k]?.status && !['completed'].includes(task.results[k].status) ? ` (${task.results[k].status})` : ''}</button>))}</div>
            {tab === 'overview' && <Overview task={task} />}
            {tab === 'report' && <Report task={task} call={call} token={token} />}
            {PANELS[tab] && !task.results[tab] && <p className="muted">This analysis was not run for this task.</p>}
            {PANELS[tab] && task.results[tab] && task.results[tab].status !== 'completed' && <div className="panel"><p className="error">This analysis is {task.results[tab].status}{task.results[tab].error ? `: ${task.results[tab].error}` : ''}. No values were generated in its place.</p></div>}
            {PANELS[tab] && task.results[tab]?.status === 'completed' && (() => { const P = PANELS[tab]; return <P o={task.results[tab].output} />; })()}
          </>
        )}
      </main>
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('token'));
  // NOTE: localStorage is simple but readable by any script on the page; httpOnly cookies are safer for production.
  const set = (t) => { t ? localStorage.setItem('token', t) : localStorage.removeItem('token'); setToken(t); };
  const logout = useCallback(() => { localStorage.removeItem('token'); setToken(null); }, []);
  return token ? <Workspace token={token} onLogout={logout} /> : <AuthPage onToken={set} />;
}
