# Risk Analysis Agent: method (Module 6)

Code: `backend/app/agents/risk.py`. Standalone endpoint: `POST /agents/risk` (runs the other agents first, then Risk).
Inside a full research run it receives the Fundamental, Technical and News outputs directly. All numbers are calculated in Python.

## 1. Historical volatility
Daily return = (Close_t - Close_(t-1)) / Close_(t-1). Daily volatility = sample standard deviation of those returns.
Annualised = daily x sqrt(252). Bands (general rules of thumb): below 20% low, 20-35% moderate, above 35% high.
Note: the Technical agent reports volatility from log returns; the two differ only slightly.

## 2. Maximum drawdown
Maximum drawdown = ((trough - previous peak) / previous peak) x 100, using the running peak of closing prices.
Reported with peak and trough dates and prices, days between them, whether the peak was regained, and the current distance from the peak.
Bands: above -15% mild, -15% to -30% significant, below -30% severe.

## 3. Financial risks (each has evidence from the data)
Debt up more than 10% year over year (high if more than 50%) · debt-to-equity above 1 (high above 2) · revenue decline (high below -10%) ·
net loss, profit down more than 10%, or net margin down more than 2 points · negative operating cash flow, operating cash flow down more than 20%,
negative free cash flow · current ratio below 1 · operating expenses growing at least 5 points faster than revenue.
If the inputs for a check are missing, the check is listed under "could not be confirmed" instead of being skipped silently.

## 4. Sector-related risks
Three kinds, labelled in the output:
* `data`: calculated (e.g. beta from the company profile).
* `reported`: from news items about regulatory or legal matters, with source links (unverified).
* `general`: standard risk themes for the company's sector (regulation, competition, demand, economy, technology). These are NOT evidence about the company, and the agent says so.
No sector data feed is integrated, so sector developments cannot be confirmed.

## 5. Conflicting findings
Compares the three agents' conclusions (technical trend, fundamental view, news sentiment) and lists each disagreement with why it matters,
plus conflicting reports found by the News agent. Disagreements are reported, never merged into one answer.

## 6. Missing or outdated information
Price data older than 5 days or covering under 85% of the expected trading days; cleaning changes; fundamental or technical or news output unavailable;
ratios or indicators that could not be calculated; annual statements older than about 15 months; news older than 14 days or without dates;
uncertain wording; no official announcements; events reported only in news. Nothing is assumed or filled in.

## 7. Scenarios
Positive, negative and uncertain scenarios are written from the actual evidence (current metrics, trend, news, past drawdown) and marked hypothetical.
A separate table gives statistical price ranges from volatility (1 and 2 standard deviations over about 21 days, and a repeat of the worst past fall).

## 8. Overall level
Points: volatility 0-2, drawdown 0-2, financial risks up to 4 (2 per high, 1 per medium), conflicts up to 2, major data gaps up to 2.
Total 0-2 low, 3-5 moderate, 6+ high. The breakdown is shown in the output so the result can be checked.
Agent reliability (high, medium, low, unavailable) is reported for each of the other three agents.

## Testing
`tests/test_risk.py` checks volatility against a NumPy reference, the -20% drawdown example from the assignment, each financial rule, conflicts,
gap detection, scenarios and clean failure. `tests/test_research_flow.py` runs the whole API flow with a stubbed provider and checks the saved result.
Risk analysis describes the past and available evidence. It is not a prediction or investment advice.
