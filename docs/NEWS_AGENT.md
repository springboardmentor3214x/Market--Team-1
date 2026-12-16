# News and Sentiment Analysis Agent: method (Module 5)

Code: `services/news_sources.py` (collection) and `agents/news.py` (analysis). Standalone endpoint: `POST /agents/news`.

## Sources
| Source | Kind | Markets |
|---|---|---|
| Yahoo Finance news | news reports and wire press releases | all |
| NewsAPI.org (optional, `NEWS_API_KEY`) | news reports | all |
| SEC EDGAR | official filings (8-K, 10-Q, 10-K, 6-K, 20-F) | NYSE, Nasdaq |
| NSE / BSE announcements | official | not integrated (no open API); the agent says so and links the exchange page |

Each item is labelled `official_announcement`, `press_release` (company-issued via a wire service) or `news_report`.
Check each provider's terms before using it beyond a student project.

## Pipeline
1. **Relevance:** keep only items that mention the company name (legal suffixes removed) or its ticker as a whole word. Official filings are always kept.
2. **Duplicates:** same URL or 80% title-word overlap. The official or earliest version is kept and the other publishers are listed as "also reported by".
   Items with different figures are never merged, since that is a conflict.
3. **Events:** earnings, acquisition, partnership, regulatory, product, leadership, dividend, detected from keywords (filings use their item codes).
4. **Sentiment and summary:**
   * With `ANTHROPIC_API_KEY`: an LLM reads headline and provider text in context, returns sentiment and a 2-sentence summary using only that text.
   * Without it: rule-based scoring with negation handling ("not strong"), phrases ("beats estimates", "cuts guidance") and double weight on headlines.
   * Filings are marked neutral because only their metadata is read. Headline-only items get no summary.
5. **Verification:** `official`, `company_press_release`, `reported`, or `unverified_language` (reportedly, sources said, expected to, may...).
6. **Conflicts:** two items on the same event type with similar wording and either different figures (amounts, percentages) or opposite sentiment. Both source links are kept.
7. **"Why it may matter"** text is a fixed interpretation per event type and is labelled as not coming from the source.

No prediction or investment advice is produced. If nothing relevant is found, the agent returns `unavailable` and invents nothing.
