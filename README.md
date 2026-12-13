# SBA 7(a) Buybox lens

## The Plan

Who will use it: A searcher who wants to buy a small business and is drafting a buy box. They want to see how SBA lending differs across the industries they are considering. The person outside this course who will try it is Diego, an active searcher who is looking for a business to buy.

What they type: One sentence describing their target industry, location, and desired SBA loan amount, for example “HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.”

What they see: First, **01 · Market overview** appears immediately under the exact text wordmark **SBA 7(a) Buybox Lens** and subtitle “Explore SBA lending patterns by industry, state, lender, and loan size.” Its approval-date, multiple-industry/state, and loan-amount filters live in the responsive **Market overview filters** sidebar and affect Part 1 only. **Update overview** applies filters while leaving existing results visible until submission; **Reset filters** restores the national defaults. Four prominent summary cards are followed by **Industries**, **States**, **Loan sizes**, and **Lenders** tabs, with a distinctive active tab and the selected chart visible by default. Each tab shows its rank-by and top-10/20 controls above a horizontal ranking chart; industries and lenders can be ranked by loan count or approved dollars and set to the top 10 or 20. Loan-size bands appear in ascending order, state rankings remain clear, and hover details show exact counts and dollars. Detailed tables and exact summary figures stay in collapsed, descriptive, keyboard-accessible expanders. Empty industry or state selections mean all values. State rankings retain selected industry, date, and loan-amount filters but compare every borrower state. **Understand the data and limitations** contains the methodology; a concise note explains that all recorded statuses are included and the figures describe lending activity, not approval odds.

Part 2, **02 · Explore your financing landscape**, presents three steps: **1 · Describe your business**, **2 · Review your filters**, and **3 · Explore your results**. The description is optional: people can type a sentence and click **Suggest search filters**, or immediately edit the single shared industry, borrower-state, and loan-range form. Examples populate the description without requesting AI. Suggestions run asynchronously and, when ready, replace the shared form’s draft values. A compact **Original AI suggestion** summary stays separate from the editable draft, so any edits made there determine the next search. **Search with these filters** is the only search action for both manual and AI-assisted flows. The model identifier is in collapsed technical details. If the description changes after a proposal arrives, the app identifies the proposal as belonging to the earlier description. Results retain their submitted filter snapshot until the next search and indicate when draft filters need another submission. After the segment lender ranking, **Explore a lender** lets people select any exact source `BankName` with matching loans in the submitted segment and review its profile using that same submitted filter snapshot. The profile summarizes lending activity, compares industry and borrower-state counts, reuses the loan-size bands, and shows loan-status detail. These breakdown charts stay visible while exact values and technical detail remain collapsed. **Compare industries side by side** lets searchers build a shortlist of two to five industries, apply independent shared state and loan-range filters, and compare each industry's aggregates, leading lender, and status breakdown in a visible chart for loan count, total approved dollars, or median approved loan; exact comparison values and technical join checks stay collapsed. **Milestones:** (1) combine manual and AI-assisted search around one shared filter editor, (2) deepen industry exploration with a 2–5 industry shortlist comparison (completed), (3) add submitted-segment lender profiles (this step), and (4) add database-grounded questions. Free-question chat is not part of this milestone.

After the overview, a searcher can review the AI interpretation of their target sentence as adjustable filters or choose filters manually, then see the matching results: number of loans, typical loan size, most active lenders, recorded loan statuses, with any charge-off share clearly defined by approval year, plus one chart. The segment’s lender ranking is followed by a profile picker for any lender with matching loans, then a separate section compares a shortlist of two to five industries using shared borrower-state and loan-amount filters.

The real data: The SBA 7(a) FOIA file covering FY2020 to the present, published at https://data.sba.gov/dataset/7a-504-foia. My Python script will download and clean the data, keep the columns needed, and load it into a DuckDB database file at db/database.duckdb. I will use the accompanying data dictionary to confirm field definitions and record the downloaded snapshot date.

The tables and how they connect: I will design a loans table and an industries lookup table with one row per NAICS code. The industry codes and descriptions will come from the SBA file’s NAICS fields, after checking them against the data dictionary. A SQL join on NAICS code will connect each loan to its industry description. I will check for duplicate codes, conflicting descriptions, and unmatched records.

The AI step: Through OpenRouter, the model will turn the user’s sentence into proposed industry codes, a state, and a loan amount range. I will select and document the model during implementation. The user can review and adjust the filters before the app passes them into a parameterized SQL query. This helps users search without knowing NAICS codes. The OpenRouter API key will be stored in local environment settings and Render’s environment settings, never committed to GitHub.

Going further: Compare two to five industries side by side using the same borrower-state and loan-amount filters.

How I will check it: I will check selected results against direct SQL queries, confirm that the industry join does not duplicate loan records, and test searches that return no results or contain unclear inputs. Diego will try the app, and I will record his feedback and the changes I make.

How people will access it: A public marimo app deployed on Render, with setup instructions, data sources, limitations, and the live app link in the repository’s README.

## How to use it

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run python db/download_data.py` to download the SBA source files into `db/data/` (not committed).
4. `uv run python db/build.py` to build `db/database.duckdb` from those files (not committed).
5. `uv run marimo run app.py` to run the app, or `uv run marimo edit app.py` to edit it.

The app opens with **01 · Market overview** before **02 · Explore your financing landscape**. By default the overview uses every available approval date, industry, borrower state, and loan amount. Empty industry or state selections mean all values. Use **Market overview filters** and click **Update overview** to apply filters; these controls affect Part 1 only. Current results remain in place while you edit. **Reset filters** restores the national defaults. The selected minimum and maximum amounts are entered in thousands of dollars. Switch among Industries, States, Loan sizes, and Lenders; rankings default to the top 10 and detailed tables are expandable. After a successful industry or state selection, the selector's search text clears while selected items remain.

The overview shows loan count, total approved dollars, median approved loan amount, and distinct lender count; industry, state, and lender rankings; and loan-size bands with non-overlapping boundaries. Each ranking can be sorted by loan count or total approved dollars and limited to the top 10 or top 20. State rankings intentionally compare all borrower states, ignoring the selected borrower-state filter while retaining the selected industries, dates, and loan range.

The source snapshot is dated 2026-09-30. Loan and dollar totals include every recorded status: `P I F` (paid in full), `CANCLD` (cancelled), `CHGOFF` (charged off), `COMMIT` (committed/undisbursed), and `EXEMPT` (outcome not yet public). These figures describe recorded lending activity, not approval odds, lender preference, or industry attractiveness. State totals also reflect market size. A lender is counted by the exact source `BankName` value; distinct names for the same institution are counted separately.

To search, either describe a business and click **Suggest search filters**, or skip AI and select industries, borrower states, and loan amounts in the shared editor. Industry selectors match official industry names, NAICS codes, and the searchable `HVAC` alias for NAICS 238220; selections retain the official industry and code. Dropdown searches are local and do not call AI. The editor works before any AI request. While OpenRouter responds, a loading message is shown; when suggestions arrive, they replace the draft values in that same editor. The compact **Original AI suggestion** summary shows the model’s proposal separately; changing the shared editor changes the draft, not that original summary. Review or edit the shared values, then use the single **Search with these filters** button. Suggested amounts remain in dollars internally and are converted to thousands of dollars for the amount inputs. A proposal is tied to the description used to generate it; editing that description marks the proposal as belonging to the previous description. Results continue to show the last submitted filters until another search runs; draft edits do not silently rerun the search. Example buttons only fill the description and do not call the AI, and each is worded so a single, specific database industry resolves from it.

When a description names a broad sector rather than one specific industry (for example "manufacturing"), the AI suggestion is matched against every industry in the database whose NAICS code falls in that sector, not left empty and not silently narrowed to "all industries." The editor, the applied search filters, and the lender profile all then show one compact label such as "Manufacturing (NAICS 31–33) — 389 included industries" instead of listing every matched industry name; the full set of matched codes is still used in the search, and a collapsed "View/edit included industries" (or "View included industries") expander lists them individually. Removing the compact group removes only its codes and leaves any other, independently selected industries in place.

After searching, use **Explore a lender** below the segment’s lender ranking to select any lender with matching loans, not just a lender in the top 10. Names are exact source `BankName` values, so similarly named lenders remain separate. The profile uses the submitted search filters even while you edit a new draft, and a new search clears the prior lender selection. Its share is the lender’s matching-loan count divided by every matching loan in the submitted segment, including loans without a recorded lender name. The profile includes loan count, total and median approved dollars, industry and borrower-state breakdowns, the shared loan-size bands, and recorded status counts. Small samples are flagged, missing borrower states and statuses are identified, and the figures describe activity rather than approval odds or lender preference.

## Deploy on Render

This repository includes a Render Blueprint in `render.yaml`. To create the public app:

1. Push the project to the `main` branch on GitHub.
2. In Render, choose **New → Blueprint**, connect `Yashu-Babson/sba-buybox-lens`, and follow the prompts to apply `render.yaml`.
3. When prompted, enter `OPENROUTER_API_KEY` privately in Render. If it is not prompted during setup, open the service's **Environment** page and add the key there. Never put the real key in `render.yaml`, GitHub, or this README.
4. Choose the free web service and let the first deployment finish. Render's build command uses `uv sync --locked` to install exactly the dependencies in `uv.lock`, downloads the SBA CSV and data dictionary, then builds `db/database.duckdb` before starting the app.
5. Open the public `onrender.com` URL shown on the service page.

The start command binds marimo to `0.0.0.0` and Render's `PORT`. The health check uses marimo's `/health` endpoint. The app limits DuckDB to 256 MB and one thread, leaving memory for Python and the web server on Render's 512 MB free instance; search results remain aggregated in SQL rather than loading the full loans table into the page.

Render's free service can spin down after 15 minutes without traffic, so the first request after inactivity may take a while. Free services have an ephemeral filesystem and no persistent disks. The source files and DuckDB database are excluded from Git and recreated by the build command for each deployment; they are not a persistent user-uploaded database.

This setup follows the [Render Blueprint specification](https://render.com/docs/blueprint-spec), [Render Python version guidance](https://render.com/docs/python-version), [Render uv guidance](https://render.com/docs/uv-version), [Render free service limits](https://render.com/docs/free#free-web-services), and [marimo deployment guidance](https://docs.marimo.io/guides/deploying/).

## OpenRouter setup

The AI filter suggestions use the `deepseek/deepseek-v4.1-flash-1017` model through OpenRouter. To use them locally, copy `.env.example` to a new `.env` file in the repository root and replace the placeholder with your key:

```text
OPENROUTER_API_KEY=your_real_key_here
```

Enter the real key only in `.env`, which Git ignores; do not put it in `.env.example` or commit it. The app loads `.env` automatically. On Render, add `OPENROUTER_API_KEY` under the service's environment settings instead of uploading a `.env` file. Manual filters still work if the key is missing or OpenRouter is unavailable.

An upper-bound phrase such as “no higher than $1M” is treated as an inclusive maximum; when no lower bound is stated, the editor uses the dataset-supported minimum. One live OpenRouter check on 2026-12-12 verified the landscaping-in-Massachusetts, up-to-$1-million case; broader live testing remains pending. Automated request tests use mocked responses.

## Compare industries

The comparison starts with no industries selected. Search one selector by industry description, NAICS code, or the `HVAC` alias for NAICS 238220 and add a shortlist of two to five industries. The selected list shows the official industry and code with an individual **Remove** control for every item; removing an industry makes it available to add again. Duplicate selections are prevented. Choose shared borrower states (or leave the list empty for all states), enter minimum and maximum approved-loan amounts in thousands of dollars (for example, `2000` means `$2,000,000`), then click **Compare industries**. Draft edits do not replace submitted results until you compare again.

The comparison table shows each selected industry's name and NAICS code, matching loan count, total approved dollars, median approved loan, distinct lender count, and leading lender by loan count. Leading-lender ties are resolved by alphabetical `BankName`. A horizontal chart can compare loan count, total approved dollars, or median loan size. Every selected industry stays visible when there are no matches; those rows show zero loans and unavailable dollar, median, and lender values. Expand an industry's loan-status breakdown for its recorded status counts.

All recorded statuses are included in the comparison metrics, including cancelled, charged-off, committed, exempt, and paid-in-full loans. Status details also include missing statuses when present. These figures describe lending activity, not approval odds. The lookup join is checked per industry; the before-join and after-join row counts must match or the app reports an error.

## Data sources

- SBA 7(a) FOIA data, FY2020-Present: https://data.sba.gov/sites/default/files/uploaded_resources/FOIA_7a_FY2020_Present_asof_260930.csv (dataset page: https://data.sba.gov/dataset/7a-504-foia). Downloaded 2026-12-11. The file's own `AsOfDate` column shows the snapshot was recorded 2026-09-30.
- SBA 7(a)/504 FOIA data dictionary: https://data.sba.gov/sites/default/files/uploaded_resources/7a_504_foia_data_dictionary.xlsx. Downloaded 2026-12-11.
- Both files are fetched by `db/download_data.py` (`uv run python db/download_data.py`) into `db/data/`, which is not committed because the raw CSV is too large for the repo.
