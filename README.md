# Scout

Scout is a biotech prospect tracker built with Python and Streamlit. It helps a consulting analyst find recent NIH awards, save companies worth following up with, and share a shortlist with links to the underlying records.

## Run locally

From the project folder, create a virtual environment and install the dependencies.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run dashboard.py
```

Open the local URL printed in the terminal. Live searches use public APIs and do not require an AI account or API key.

By default each browser session has its own temporary shortlist. Download the CSV to keep it. For a persistent shortlist on your own computer, launch Scout with `SCOUT_LOCAL_SHORTLIST=1 .venv/bin/python -m streamlit run dashboard.py`.

## Demo in two minutes

1. Open **Discover** and choose a city and an award date range. Scout requests the latest matching NIH awards and groups them by company.
2. Pick a company and award. Read the project summary and source, add a short reason to follow up, and click **Save company**.
3. Open **Shortlist** to review or remove saved companies. Click **Download shortlist CSV** to share the company, funded project, award amount, date, note, and NIH link.
4. For a secondary walkthrough, open **Example case** or expand **Optional research tools** under Discover.

## How it works

| File | Responsibility |
| --- | --- |
| `dashboard.py` | Streamlit controls, project details, shortlist, and CSV downloads |
| `nih_api.py` | NIH RePORTER date filtering, newest-first ordering, and award grouping |
| `shortlist_db.py` | One saved award and note per company in a local SQLite file |
| `clinical_trials.py` | ClinicalTrials.gov search and structured trial filtering |
| `competitor_search.py` | Keyword-based NIH research leads with matching terms shown |
| `example_case.py` | Source-reviewed offerings in the RNA profiling case |

Scout includes the date range in the NIH POST request before NIH applies its 25-record limit. The company list groups that batch of awards. The public demo keeps awards and notes in Streamlit session state, which belongs to one visitor's session. When local persistence is enabled, saved awards and notes are stored in `scout_shortlist.sqlite3`. An award provides public research evidence, and the analyst decides whether to follow up.

## Verification

The date filter was verified against live NIH results in San Diego. Simulated dashboard tests covered date selection, saving, reopening, updating and removing companies, and the export control.

Run the offline regression tests from the project folder:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Résumé example

> Built Scout, a Python and Streamlit dashboard that filters NIH-funded biotech prospects by city and award date and exports source-linked shortlists for consulting outreach.
