# SBA 7(a) Buybox lens

## The Plan

Who will use it: A searcher who wants to buy a small business and is drafting a buy box. They want to see how SBA lending differs across the industries they are considering. The person outside this course who will try it is Diego, an active searcher who is looking for a business to buy.

What they type: One sentence describing their target industry, location, and desired SBA loan amount, for example “HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.”

What they see: The app's interpretation of their sentence, as filters they can adjust, and then the results: number of loans, typical loan size, most active lenders, recorded loan statuses, with any charge-off share clearly defined by approval year, plus one chart.

The real data: The SBA 7(a) FOIA file covering FY2020 to the present, published at https://data.sba.gov/dataset/7a-504-foia. My Python script will download and clean the data, keep the columns needed, and load it into a DuckDB database file at db/database.duckdb. I will use the accompanying data dictionary to confirm field definitions and record the downloaded snapshot date.

The tables and how they connect: I will design a loans table and an industries lookup table with one row per NAICS code. The industry codes and descriptions will come from the SBA file’s NAICS fields, after checking them against the data dictionary. A SQL join on NAICS code will connect each loan to its industry description. I will check for duplicate codes, conflicting descriptions, and unmatched records.

The AI step: Through OpenRouter, the model will turn the user’s sentence into proposed industry codes, a state, and a loan amount range. I will select and document the model during implementation. The user can review and adjust the filters before the app passes them into a parameterized SQL query. This helps users search without knowing NAICS codes. The OpenRouter API key will be stored in local environment settings and Render’s environment settings, never committed to GitHub.

Going further: Compare two industries side by side using the same state and loan amount filters.

How I will check it: I will check selected results against direct SQL queries, confirm that the industry join does not duplicate loan records, and test searches that return no results or contain unclear inputs. Diego will try the app, and I will record his feedback and the changes I make.

How people will access it: A public marimo app deployed on Render, with setup instructions, data sources, limitations, and the live app link in the repository’s README.

## How to use it

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run marimo run <your-notebook>.py`, with the path to your notebook in place of `<your-notebook>.py`, angle brackets included.
