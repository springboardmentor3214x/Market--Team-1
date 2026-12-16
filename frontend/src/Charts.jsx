import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-basic-dist-min";
const Plot = createPlotlyComponent(Plotly);

const base = { margin: { l: 48, r: 16, t: 24, b: 32 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
  font: { family: "IBM Plex Sans, sans-serif", size: 12, color: "#17212b" }, legend: { orientation: "h", y: 1.12 } };
const line = (x, y, name, color, extra = {}) => ({ x, y, name, type: "scatter", mode: "lines", line: { color, width: 1.6 }, ...extra });
const cfg = { displayModeBar: false, responsive: true };

export default function Charts({ s, currency }) {
  const x = s.dates;
  return (
    <div className="charts">
      <Plot data={[line(x, s.close, "Close", "#17212b", { line: { color: "#17212b", width: 2 } }), line(x, s.sma20, "SMA 20", "#0f6b6b"),
        line(x, s.sma50, "SMA 50", "#b7791f"), line(x, s.ema12, "EMA 12", "#7a4fa3", { line: { color: "#7a4fa3", width: 1, dash: "dot" } }),
        line(x, s.ema26, "EMA 26", "#c0508a", { line: { color: "#c0508a", width: 1, dash: "dot" } })]}
        layout={{ ...base, height: 320, yaxis: { title: currency } }} config={cfg} useResizeHandler style={{ width: "100%" }} />
      <Plot data={[line(x, s.rsi14, "RSI 14", "#0f6b6b")]}
        layout={{ ...base, height: 160, yaxis: { range: [0, 100] },
          shapes: [30, 70].map((v) => ({ type: "line", x0: x[0], x1: x[x.length - 1], y0: v, y1: v, line: { color: "#b3341f", width: 1, dash: "dot" } })) }}
        config={cfg} useResizeHandler style={{ width: "100%" }} />
      <Plot data={[{ x, y: s.macd_hist, type: "bar", name: "Histogram", marker: { color: "#9db3b0" } },
        line(x, s.macd, "MACD", "#17212b"), line(x, s.macd_signal, "Signal", "#b7791f")]}
        layout={{ ...base, height: 180 }} config={cfg} useResizeHandler style={{ width: "100%" }} />
      <Plot data={[line(x, (s.volatility21 || []).map((v) => (v == null ? null : v * 100)), "21-day volatility (%)", "#b3341f")]}
        layout={{ ...base, height: 160, yaxis: { title: "% a year" } }} config={cfg} useResizeHandler style={{ width: "100%" }} />
    </div>
  );
}
