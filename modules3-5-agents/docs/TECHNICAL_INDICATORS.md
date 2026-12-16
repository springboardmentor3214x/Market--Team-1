# Technical Analysis Agent: formulas, periods and outputs (Module 4)

Code: `backend/app/agents/indicators.py` (pure maths) and `technical.py` (agent). Input is the validated OHLCV data from Module 2.
Standalone endpoint: `POST /agents/technical` with `{query, market, period}`.

| Indicator | Formula | Periods used | Needs |
|---|---|---|---|
| SMA | sum of last N closes / N | 5, 20, 50 | N trading days |
| EMA | EMA_t = a*Close_t + (1-a)*EMA_(t-1), a = 2/(N+1), seeded with the first close | 12, 26 | N days (earlier values hidden) |
| RSI (Wilder) | RSI = 100 - 100/(1+RS), RS = avg gain / avg loss, smoothing alpha = 1/14 | 14 | 15 days |
| MACD | line = EMA12 - EMA26; signal = EMA9(line); histogram = line - signal | 12/26/9 | 34 days |
| Historical volatility | std (sample) of daily log returns ln(C_t/C_(t-1)) x sqrt(252) | full selected period, plus 21-day rolling | 21 days recommended |
| Max drawdown (Risk agent) | min over t of (Close_t / running peak - 1) | full period | 2 days |

## Conditions identified (each explained in plain language)
Price above/below 20- and 50-day SMA, 20-day vs 50-day SMA (with crossover in the last 5 sessions), 12-day vs 26-day EMA,
RSI above 70 / below 30 / between, MACD line vs signal line (with crossover in the last 5 sessions and histogram direction),
and latest volume vs its 20-day average. Overall trend: `upward` if bullish conditions exceed bearish by 2 or more, `downward` for the reverse, otherwise `mixed`;
`insufficient_data` if fewer than 3 indicators can be calculated.

## Insufficient history
An indicator without enough days is not calculated. It appears in `indicator_availability` with the reason, in `data_limitations`, and in the UI.

## Verification
`tests/test_indicators.py` and `tests/test_technical.py` compare against hand calculations (e.g. 100,110,120,130,140 gives a 5-day SMA of 120),
a recursive EMA definition, an independent Wilder RSI loop, a NumPy volatility reference and a known drawdown series.

Indicators describe past prices and are not predictions.
