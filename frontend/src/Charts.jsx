import React from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-basic-dist-min';

const factory = createPlotlyComponent.default || createPlotlyComponent;
const Plot = factory(Plotly);

const base = {
  margin: { l: 48, r: 16, t: 28, b: 32 },
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: 'rgba(0,0,0,0)',
  font: { family: 'Public Sans, system-ui, sans-serif', size: 12, color: '#1B2430' },
  legend: { orientation: 'h', y: 1.15 },
  xaxis: { gridcolor: '#E3E7E1' },
  yaxis: { gridcolor: '#E3E7E1' },
  height: 280,
};
const line = (x, y, name, color, extra = {}) => ({ x, y, name, type: 'scatter', mode: 'lines', line: { color, width: 1.6 }, ...extra });

function Chart({ data, layout, title }) {
  return <Plot data={data} layout={{ ...base, title: { text: title, x: 0.01, font: { size: 14 } }, ...layout }}
               config={{ displayModeBar: false, responsive: true }} style={{ width: '100%' }} useResizeHandler />;
}

export default function TechnicalCharts({ s }) {
  const d = s.dates;
  return (
    <div className="charts">
      <Chart title="Closing price with moving averages" layout={{ height: 340 }} data={[
        line(d, s.close, 'Close', '#1B2430', { line: { color: '#1B2430', width: 2 } }),
        line(d, s.sma_20, 'SMA 20', '#0F6E7A'), line(d, s.sma_50, 'SMA 50', '#B7791F'),
        line(d, s.ema_12, 'EMA 12', '#2E7D4F', { line: { color: '#2E7D4F', width: 1.2, dash: 'dot' } }),
        line(d, s.ema_26, 'EMA 26', '#B3402E', { line: { color: '#B3402E', width: 1.2, dash: 'dot' } }),
      ]} />
      <Chart title="RSI (14)" layout={{ yaxis: { range: [0, 100], gridcolor: '#E3E7E1' }, shapes: [30, 70].map((y) => ({
        type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: { color: '#9AA39A', dash: 'dash', width: 1 } })) }}
        data={[line(d, s.rsi_14, 'RSI 14', '#0F6E7A')]} />
      <Chart title="MACD" data={[
        { x: d, y: s.macd_hist, name: 'Histogram', type: 'bar', marker: { color: '#B9C2B8' } },
        line(d, s.macd, 'MACD', '#0F6E7A'), line(d, s.macd_signal, 'Signal', '#B7791F'),
      ]} />
      <Chart title="30-day annualised volatility" layout={{ yaxis: { tickformat: '.0%', gridcolor: '#E3E7E1' } }}
             data={[line(d, s.volatility_30d, 'Volatility', '#B3402E')]} />
    </div>
  );
}
