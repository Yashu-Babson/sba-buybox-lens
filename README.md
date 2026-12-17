# SBA 7(a) Buybox lens

A tool for a small-business searcher drafting an SBA buy-box, to see how recorded SBA 7(a) lending compares across the industries, states, and loan sizes they're considering.

**Live app:** https://sba-buybox-lens.onrender.com · **Full guide:** [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)

## 1. The Plan

<details>
<summary>Expand to read the full plan</summary>

Who will use it: A searcher who wants to buy a small business and is drafting a buy box. They want to see how SBA lending differs across the industries they are considering. The person outside this course who will try it is Diego, an active searcher who is looking for a business to buy.

What they type: One sentence describing their target industry, location, and desired SBA loan amount, for example “HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.”

What they see: First, **01 · Market overview** appears immediately under the exact text wordmark **SBA 7(a) Buybox Lens** and subtitle “Explore SBA lending patterns by industry, state, lender, and loan size.” Its approval-date, multiple-industry/state, and loan-amount filters live in the responsive **Market overview filters** sidebar and affect Part 1 only. **Update overview** applies filters while leaving existing results visible until submission; **Reset filters** restores the national defaults. Four prominent summary cards are followed by **Industries**, **States**, **Loan sizes**, and **Lenders** tabs, with a distinctive active tab and the selected chart visible by default. Each tab shows its rank-by and top-10/20 controls above a horizontal ranking chart; industries and lenders can be ranked by loan count or approved dollars and set to the top 10 or 20. Loan-size bands appear in ascending order, state rankings remain clear, and hover details show exact counts and dollars. Detailed tables and exact summary figures stay in collapsed, descriptive, keyboard-accessible expanders. Empty industry or state selections mean all values. State rankings retain selected industry, date, and loan-amount filters but compare every borrower state. **Understand the data and limitations** contains the methodology; a concise note explains that all recorded statuses are included and the figures describe lending activity, not approval odds.

Part 2, **02 · Explore your financing landscape**, presents three steps: **1 · Describe your business**, **2 · Review your filters**, and **3 · Explore your results**. The description is optional: people can type a sentence and click **Suggest search filters**, or immediately edit the single shared industry, borrower-state, and loan-range form. Examples populate the description without requesting AI. Suggestions run asynchronously and, when ready, replace the shared form’s draft values. A compact **Original AI suggestion** summary stays separate from the editable draft, so any edits made there determine the next search. **Search with these filters** is the only search action for both manual and AI-assisted flows. The model identifier is in collapsed technical details. If the description changes after a proposal arrives, the app identifies the proposal as belonging to the earlier description. Results retain their submitted filter snapshot until the next search and indicate when draft filters need another submission. After the segment lender ranking, **Explore a lender** lets people select any exact source `BankName` with matching loans in the submitted segment and review its profile using that same submitted filter snapshot. The profile summarizes lending activity, compares industry and borrower-state counts, reuses the loan-size bands, and shows loan-status detail. These breakdown charts stay visible while exact values and technical detail remain collapsed. **Compare industries side by side** lets searchers build a shortlist of two to five industries, apply independent shared state and loan-range filters, and compare each industry's aggregates, leading lender, and status breakdown in a visible chart for loan count, total approved dollars, or median approved loan; exact comparison values and technical join checks stay collapsed. **Milestones:** (1) combine manual and AI-assisted search around one shared filter editor, (2) deepen industry exploration with a 2–5 industry shortlist comparison (completed), (3) add submitted-segment lender profiles (completed), and (4) add database-grounded questions (completed, see **03 · Ask about the data** below). Free-question chat is a separate, not-yet-started feature.

After the overview, a searcher can review the AI interpretation of their target sentence as adjustable filters or choose filters manually, then see the matching results: number of loans, typical loan size, most active lenders, recorded loan statuses, with any charge-off share clearly defined by approval year, plus one chart. The segment’s lender ranking is followed by a profile picker for any lender with matching loans, then a separate section compares a shortlist of two to five industries using shared borrower-state and loan-amount filters.

The real data: The SBA 7(a) FOIA file covering FY2020 to the present, published at https://data.sba.gov/dataset/7a-504-foia. My Python script will download and clean the data, keep the columns needed, and load it into a DuckDB database file at db/database.duckdb. I will use the accompanying data dictionary to confirm field definitions and record the downloaded snapshot date.

The tables and how they connect: I will design a loans table and an industries lookup table with one row per NAICS code. The industry codes and descriptions will come from the SBA file’s NAICS fields, after checking them against the data dictionary. A SQL join on NAICS code will connect each loan to its industry description. I will check for duplicate codes, conflicting descriptions, and unmatched records.

The AI step: Through OpenRouter, the model will turn the user’s sentence into proposed industry codes, a state, and a loan amount range. I will select and document the model during implementation. The user can review and adjust the filters before the app passes them into a parameterized SQL query. This helps users search without knowing NAICS codes. The OpenRouter API key will be stored in local environment settings and Render’s environment settings, never committed to GitHub.

Going further: Ask a plain-language question about the data — by industry, location, lender, loan size, or year — and get a database-computed answer with a chart, a supporting table, and the ability to ask contextual follow-ups (see **03 · Ask about the data** below).

How I will check it: I will check selected results against direct SQL queries, confirm that the industry join does not duplicate loan records, and test searches that return no results or contain unclear inputs. Diego will try the app, and I will record his feedback and the changes I make.

How people will access it: A public marimo app deployed on Render, with setup instructions, data sources, limitations, and the live app link in the repository’s README.

</details>

## 2. How to use it

Open the live app above. The free Render instance can spin down after 15 minutes without traffic, so the first open after inactivity can take under a minute to load.

**Walkthrough video:** TODO.

If the live link is down, run it locally:

```text
uv sync
uv run python db/download_data.py
uv run python db/build.py
uv run marimo run app.py
```

Full setup, data sources, and deployment steps are in [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md).

## 3. The person who tried it

A searcher outside this course tried the live app to explore SBA lending for manufacturing in Massachusetts.

- **Market overview:** He asked why the data stopped at September 30, 2026. He also expected to filter by Manufacturing as a whole, but the sidebar offered specific industries rather than a sector-wide option.
- **Financing search:** He described a clean-tech or distribution manufacturing business seeking $200,000–$4 million. The AI suggested Manufacturing and Wholesale Trade. He understood why the results were broad, but wanted more guidance. In the Eastern Bank profile, he wanted plain-English explanations beside the loan-status breakdown.
- **Ask about the data:** He asked which lenders made the most manufacturing loans in Massachusetts, then asked about the top three lenders’ preferences and requirements. The app answered the ranking question and explained that the dataset does not contain lenders’ underwriting preferences or requirements.

After the test, I updated the Market Overview to explain that the app uses a fixed SBA data snapshot and excludes approvals after September 30, 2026.

## 4. How I know these numbers are right

I checked the Market overview’s loan count by reading the approval date and approved amount for each loan from the local DuckDB database. In Python, I counted records with approval dates from October 1, 2019 through September 30, 2026 and approved amounts from $1,000 through $5,000,000. I used all industries, borrower states, and recorded loan statuses, matching the app’s default view. Python counted 403,644 loans, the same as the live app.

## 5. Your SQL join and your AI step

**The SQL join:** [`market_overview.py`](market_overview.py#L101-L149), `fetch_industry_rankings`. Joins `loans` to the `industries` lookup with `LEFT JOIN industries USING (NaicsCode)`, and separately counts rows before and after the join so a duplicated or dropped loan would be caught, not shown as correct.

My loan data contains NAICS industry codes. I join it to an industry lookup table so users can see industry names instead of just codes. I use a LEFT JOIN to keep loan records even when a matching description is missing. I compare the number of rows before and after the join because adding descriptions should not change how many loans are counted.

**The AI step:** [`ai_filters.py`](ai_filters.py#L318), `suggest_filters`. Sends the business description to the configured OpenRouter model, which proposes NAICS codes, a state, and a loan-amount range as JSON; every proposed value is validated against the database before use.

The AI helps users describe a business without knowing its NAICS code. It turns their description into suggested industry codes, a state, and a loan amount range. The app checks those suggestions before using them, and the user can review and edit them. This matters because an incorrect industry code could produce results for the wrong business.

## 6. The verification question

When I tested a manufacturing search, I noticed that the app showed “all industries,” although I had requested a specific sector. I did not accept that result. The investigation showed that the AI could return a broad manufacturing code, while the app expected an exact six-digit industry code. I asked the coding agent to fix this so a broad manufacturing selection would include the matching industries instead of falling back to all industries. After the fix, I checked that the app displayed manufacturing as a group with 389 included industries.

Commit: [`e431b38` — fix: resolve broad manufacturing NAICS filters with compact group display](https://github.com/Yashu-Babson/sba-buybox-lens/commit/e431b38b114df301018360bdb8e6923e60fa24cc)

While testing “What about California?” after the nationwide industry ranking, I noticed that the written answer ranked restaurants first, but the chart showed gas stations first. I asked the coding agent to investigate instead of accepting its earlier verification. It found that two different NAICS codes shared the same gas-station description, causing their values to stack into one bar. I asked it to keep each industry code separate and include the codes in the labels. After the fix, I compared the chart with the supporting table: restaurants were approximately $1.431 billion, hotels $1.341 billion, and gas stations under code 457110 $1.091 billion. The chart and written answer then agreed.

commit: [[`a1d1f81` — fix: keep industry ranking charts consistent with answers.](https://github.com/Yashu-Babson/sba-buybox-lens/commit/a1d1f8179a11934c265c08722cb958e74089db47)

## 7. Going further

**03 · Ask about the data**, below the industry comparison, lets a person ask a plain-language question about recorded lending — by industry, location, lender, loan size, or year — and get a database-computed answer with an explanation, a chart when useful, and the applied filters. The AI only proposes a structured interpretation (which predefined query to run, and with what industries, states, amounts, metric, or year); it never writes SQL or supplies a number itself, and every value is validated like the search filters. It supports simple follow-ups (e.g. "What about California?"), asks for clarification instead of guessing, and marks out-of-scope questions (like eligibility) as unsupported. This goes beyond the plan's search-and-compare workflow by letting someone ask an open-ended question without building a filter first. See [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md#ask-about-the-data) for full behavior.
