# SBA 7(a) Buybox lens

## The Plan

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

## 2. How to use it

**Live product:** https://sba-buybox-lens.onrender.com — this is for a searcher drafting an SBA buy-box (like Diego, an active searcher), to see how recorded SBA 7(a) lending differs across the industries, states, and loan sizes they're considering. The free Render instance can spin down after 15 minutes without traffic, so the first open after inactivity can take under a minute to load.

**Walkthrough video:** TODO — add the link here when you submit it.

If the live link is down, run it locally:

```text
uv sync
uv run python db/download_data.py
uv run python db/build.py
uv run marimo run app.py
```

Full setup, data sources, and deployment steps are in [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md).

## 3. The person who tried it

TODO for Yashu: have someone (for example Diego, the searcher described in the plan above) try the app before you record your walkthrough video, then record here who they are, what they did with it, and what they asked. No tester feedback is documented yet, so none is claimed here.

## 4. How I know these numbers are right

TODO for Yashu: no Python-versus-SQL recomputation has been run and recorded yet. A simple check you could do: pick one number Part 1 shows for the default, unfiltered Market overview (for example the total loan count or total approved dollars card), then in a small Python script load `db/database.duckdb` read-only with `duckdb`, pull the `loans` table into a polars DataFrame (`.pl()`), and recompute that same number — either with a plain `for` loop that counts rows or sums `GrossApproval`, or with a polars aggregation like `df.height` or `df["GrossApproval"].sum()`. Compare your Python result to the number the app's SQL query shows and record both numbers here, plus the exact loop or polars code you used. Do not mark this done until you've actually run it.

## 5. Your SQL join and your AI step

**The SQL join:** [`market_overview.py`](market_overview.py#L101-L149), function `fetch_industry_rankings`. It joins the `loans` table to the `industries` lookup table with `LEFT JOIN industries USING (NaicsCode)` so every loan picks up its industry's name, and it separately counts rows before and after that join (`before_join` / `after_join`) so a join that silently duplicated or dropped loans would be caught, not displayed as if it were correct.

> TODO for Yashu: explain in your own words, for your video, what this join does and why you check the before/after row counts.

**The AI step:** [`ai_filters.py`](ai_filters.py#L318), function `suggest_filters`. It sends the person's one-sentence business description to the configured OpenRouter model and asks it to return proposed NAICS codes, a state, and a loan-amount range as JSON; every proposed value is then checked against the database (valid NAICS codes, a real state abbreviation, a sane amount range) before the app ever uses it, so nothing the AI invents reaches a query unvalidated.

> TODO for Yashu: explain in your own words, for your video, what this step does and why the validation step matters.

## 6. The verification question

> DRAFT — rewrite this in your own words before you submit.

One piece of AI output I did not accept as-is: when I asked for a broad industry like "manufacturing," the model sometimes returned a NAICS sector prefix (for example `"31"`, or later a range like `"31-33"`) instead of one specific 6-digit code. The first version of my validator only recognized exact 6-digit codes, so it treated that prefix as "not found" and silently fell back to searching *every* industry — not what the search was supposed to do. I knew this was wrong because the applied filters shown to the user said "all industries" even though a specific sector was named. I changed the validator to recognize a NAICS sector prefix (and later, a hyphenated sector range) and expand it to every matching industry code in the database, and to show that as one compact group label (for example "Manufacturing (NAICS 31–33) — 389 included industries") instead of silently widening to "all industries." I verified the fix by checking that every code the group expanded to actually falls under that sector in the `industries` table, and that removing the group only removes its own codes and leaves other selections in place.

Commit: [`e431b38` — fix: resolve broad manufacturing NAICS filters with compact group display](https://github.com/Yashu-Babson/sba-buybox-lens/commit/e431b38b114df301018360bdb8e6923e60fa24cc)

## 7. Going further

**03 · Ask about the data**, below the industry comparison, lets a person ask a plain-language question about recorded SBA 7(a) lending activity — by industry, location, lender, loan size, or year — and get back a database-computed answer: a short explanation, a chart when useful, a collapsed supporting table, and the filters that were actually applied. The AI only proposes a structured interpretation (which predefined query to run, and with which industries, states, amounts, metric, or year type); it never writes SQL and never supplies a final number, and every proposed value is validated the same way the search filters are. It supports simple follow-up questions (for example "What about California?"), asks for clarification instead of guessing when a question is ambiguous, and marks questions outside the database's scope (like loan eligibility) as unsupported. This goes beyond the original plan's search-and-compare workflow by letting someone ask an open-ended question without first building a filter, while still keeping every number grounded in a real, parameterized database query. See [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md#ask-about-the-data) for the full behavior.

## Full project guide

For complete section-by-section behavior, setup instructions, data sources, deployment on Render, OpenRouter configuration, and known limitations, see **[docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)**.
