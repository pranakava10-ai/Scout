import csv
import sqlite3
from datetime import date, timedelta
from io import StringIO
from os import getenv
from pathlib import Path

import streamlit as st
from requests import RequestException

from clinical_trials import trial_programs
from competitor_search import find_related_companies, normalize_text, suggest_search_terms
from example_case import ALIDA_AWARD, RNA_PROFILING_ROWS
from nih_api import award_identity, fetch_awards_by_company
import shortlist_db
from shortlist_db import company_record

st.set_page_config(page_title="Scout", page_icon=":material/travel_explore:", layout="wide")
st.html(Path(__file__).with_name("dashboard.css"))

with st.container(key="scout_masthead"):
    st.title("Scout")
    st.caption("Discover NIH-funded biotech companies and build a sourced prospect list")

CITIES = ["San Diego, CA", "Chicago, IL", "Seattle, WA", "Boston, MA", "New York, NY"]
use_local_shortlist = getenv("SCOUT_LOCAL_SHORTLIST") == "1"
session_shortlist = st.session_state.setdefault("saved_prospects", {})


def list_companies():
    if use_local_shortlist:
        return shortlist_db.list_companies()
    rows = sorted(session_shortlist.values(), key=lambda row: row["company"])
    return sorted(rows, key=lambda row: row["award_date"] or "", reverse=True)


def save_company(company, location, award, note):
    if use_local_shortlist:
        shortlist_db.save_company(company, location, award, note)
    else:
        record = company_record(company, location, award, note)
        session_shortlist[record["company_key"]] = record


def remove_company(company):
    if use_local_shortlist:
        shortlist_db.remove_company(company)
    else:
        session_shortlist.pop(normalize_text(company), None)


def comparison_csv(rows):
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        # Spreadsheet apps can interpret these prefixes as formulas.
        writer.writerow({
            key: "'" + value if isinstance(value, str) and value.lstrip().startswith(
                ("=", "+", "-", "@")
            ) else value
            for key, value in row.items()
        })
    return output.getvalue()


def open_example():
    st.session_state["scout_view"] = "Example case"


view = st.radio(
    "Workspace",
    ["Discover", "Shortlist", "Example case"],
    horizontal=True,
    label_visibility="collapsed",
    key="scout_view",
)
if view == "Shortlist":
    with st.container(border=True, key="scout_results"):
        st.subheader("Saved companies")
        if not use_local_shortlist:
            st.caption("Your shortlist lasts for this session. Download a CSV to keep it.")
        try:
            saved_companies = list_companies()
        except sqlite3.Error:
            st.error("Scout couldn't open the local shortlist.")
            st.stop()
        if not saved_companies:
            st.info("Save a company from Discover to start your shortlist.")
            st.stop()

        shortlist_rows = [
            {
                "Company": row["company"],
                "Location": row["location"],
                "Funded project": row["project_title"],
                "Award date": row["award_date"],
                "Award amount (USD)": row["award_amount"],
                "Research note": row["note"],
                "NIH source": row["source"],
            }
            for row in saved_companies
        ]
        st.dataframe(
            shortlist_rows,
            hide_index=True,
            column_order=[
                "Company", "Award date", "Location", "NIH source", "Funded project",
                "Award amount (USD)", "Research note",
            ],
            column_config={"NIH source": st.column_config.LinkColumn("NIH source", display_text="View award")},
        )
        st.download_button(
            "Download shortlist CSV", comparison_csv(shortlist_rows), "scout-shortlist.csv", "text/csv",
            type="primary",
        )
        with st.expander("Remove a saved company"):
            company_to_remove = st.selectbox("Company to remove", [row["company"] for row in saved_companies])
            if st.button("Remove company"):
                try:
                    remove_company(company_to_remove)
                except sqlite3.Error:
                    st.error("Scout couldn't remove this company from the shortlist.")
                else:
                    st.rerun()
    st.stop()

if view == "Example case":
    with st.container(border=True, key="scout_project"):
        st.subheader("Alida Biosciences · RNA modification profiling")
        st.write("**Client question:** When would a research lab run RNA modification profiling itself, and when would it outsource it?")
        st.caption(
            "An NIH award prompted this case. The table compares separately documented "
            "commercial offerings for the lab's decision."
        )
        st.link_button("View the NIH project", ALIDA_AWARD, icon=":material/open_in_new:")
        st.dataframe(
            RNA_PROFILING_ROWS,
            hide_index=True,
            column_order=["Company", "Offering", "Product source", "How the lab gets results", "Documented scope"],
            column_config={
                "Product source": st.column_config.LinkColumn("Evidence", display_text="Product page")
            },
        )
        st.markdown("#### What to investigate")
        st.write(
            "Interview labs that already have sequencing access and labs that outsource. "
            "Compare the total cost per sample, time to results, and which RNA modifications "
            "each lab needs to measure. Use the findings to recommend a customer segment "
            "for a pilot."
        )
        st.markdown("**Scoping question:** What does your target lab measure today, and which part of that workflow would it pay to improve?")
        st.download_button(
            "Download comparison CSV", comparison_csv(RNA_PROFILING_ROWS), "scout-rna-profiling.csv", "text/csv"
        )
    st.stop()


@st.cache_data(ttl=300)
def load_awards(city, state, from_date, to_date):
    return fetch_awards_by_company(city, state, from_date, to_date)


@st.cache_data(ttl=300)
def load_related_companies(company, search_terms):
    return find_related_companies(company, search_terms)


@st.cache_data(ttl=300)
def load_trial_programs(condition, company):
    return trial_programs(condition, company)


with st.container(border=True, key="scout_discovery"):
    st.subheader("Discover companies")
    location_column, period_column = st.columns(2)
    selected_location = location_column.selectbox("City", CITIES)
    periods = {"Last 30 days": 30, "Last 90 days": 90, "Last 180 days": 180}
    award_period = period_column.selectbox(
        "Award date", [*periods, "Custom range", "Any date"], index=2
    )
    today = date.today()
    if award_period == "Custom range":
        dates = st.date_input(
            "Award dates",
            value=(today - timedelta(days=89), today),
            max_value=today,
        )
        if not dates or len(dates) != 2:
            st.info("Select both a start date and an end date.")
            st.stop()
        from_date, to_date = (day.isoformat() for day in dates)
    elif award_period in periods:
        from_date = (today - timedelta(days=periods[award_period] - 1)).isoformat()
        to_date = today.isoformat()
    else:
        from_date = to_date = None

    city, state = selected_location.upper().split(", ")
    try:
        awards_by_company = load_awards(city, state, from_date, to_date)
    except (RequestException, ValueError, KeyError):
        st.error("NIH RePORTER is unavailable. You can still open the Example case.")
        st.stop()
    company_names = list(awards_by_company)
    if not company_names:
        st.info(f"No NIH awards found for {selected_location} in this period. Try a wider date range.")
        st.stop()

    selected_company = st.selectbox(
        "Company", company_names, key=f"company_{selected_location}_{from_date}_{to_date}"
    )
    company_label = "company" if len(company_names) == 1 else "companies"
    st.caption(f"{len(company_names)} {company_label} in the NIH award batch · newest awards first")

company_awards = {award_identity(award): award for award in awards_by_company[selected_company]}
project_column, save_column = st.columns([2, 1], gap="medium")

with project_column, st.container(border=True, key="scout_project"):
    st.subheader("NIH project")
    if len(company_awards) == 1:
        selected_award_id = next(iter(company_awards))
        selected_award = company_awards[selected_award_id]
        st.markdown("#### " + selected_award["project_name"])
    else:
        # Use stable award IDs even when the order of NIH's results changes.
        ids = list(company_awards)
        titles = [company_awards[award_id]["project_name"] for award_id in ids]
        if len(set(titles)) != len(titles):
            titles = [f"{index} · {title}" for index, title in enumerate(titles, start=1)]
        project_labels = dict(zip(ids, titles))
        selected_award_id = st.selectbox(
            "Funded project",
            ids,
            key=f"project_{selected_location}_{selected_company}_{from_date}_{to_date}",
            format_func=project_labels.__getitem__,
        )
        selected_award = company_awards[selected_award_id]

    award_amount = selected_award["award_amount"]
    award_date = selected_award.get("award_date")
    amount_column, date_column = st.columns(2)
    amount_column.metric(
        "Award amount", f"${award_amount:,}" if award_amount is not None else "Unavailable"
    )
    date_column.metric("Award date", award_date.split("T", 1)[0] if award_date else "Unavailable")

    abstract = selected_award.get("abstract")
    source_url = selected_award.get("source")
    if abstract:
        with st.expander("Read the NIH project summary"):
            st.write(abstract)
    else:
        st.caption("NIH summary unavailable")

    if source_url:
        st.link_button("View NIH award", source_url, icon=":material/open_in_new:", type="tertiary")
    if source_url == ALIDA_AWARD:
        st.button("Open the RNA profiling case", on_click=open_example)

project_title = selected_award["project_name"]
search_target = (selected_company, selected_award_id)
project_key = f"{selected_location}_{selected_company}_{selected_award_id}"

with save_column, st.container(border=True, key="scout_search"):
    st.subheader("Add to shortlist")
    st.write("Save the selected award with a note about why this company is worth a closer look.")
    try:
        saved = next(
            (row for row in list_companies() if row["company_key"] == normalize_text(selected_company)),
            None,
        )
    except sqlite3.Error:
        st.error("Scout couldn't open the local shortlist.")
    else:
        with st.form(key=f"save_{project_key}"):
            note = st.text_area(
                "Research note (optional)",
                value=saved["note"] if saved else "",
                placeholder="What would you want to learn before reaching out?",
                max_chars=800,
            )
            save_clicked = st.form_submit_button(
                "Update saved company" if saved else "Save company", type="primary", width="stretch",
            )
        if save_clicked:
            try:
                save_company(selected_company, selected_location, selected_award, note)
            except sqlite3.Error:
                st.error("Scout couldn't save this company. Try again.")
            else:
                st.success("Saved. Open Shortlist to review or export it.")

with st.expander("Optional research tools"):
    method = st.radio(
        "Evidence source", ["Clinical trial programs", "Related NIH research"], key=f"method_{project_key}"
    )
    if method == "Clinical trial programs":
        st.caption("Search by disease or condition. The search uses the condition you choose.")
        condition_option = st.selectbox(
            "Trial condition",
            ["Breast cancer", "Non-small cell lung cancer", "Enter another condition"],
            index=None,
            placeholder="Choose a condition",
            key=f"trial_condition_{project_key}",
        )
        with st.form(key=f"trials_{project_key}"):
            if condition_option == "Enter another condition":
                condition = st.text_input(
                    "Disease or condition name",
                    placeholder="e.g. pancreatic cancer",
                    max_chars=120,
                )
            else:
                condition = condition_option or ""
            run_trials = st.form_submit_button(
                "Find trial programs",
                type="primary",
                width="stretch",
                icon=":material/search:",
                disabled=condition_option is None,
            )
    else:
        search_terms = st.text_input(
            "Search terms",
            value=suggest_search_terms(project_title),
            key=f"terms_{project_key}",
            placeholder="e.g. flow cytometry, RNA detection",
            help="Separate terms or phrases with commas. Scout searches NIH awards across cities.",
            max_chars=180,
        )
        run_search = st.button(
            "Find related companies", type="primary", width="stretch", icon=":material/search:"
        )

if method == "Clinical trial programs":
    if run_trials:
        st.session_state.pop("trial_result", None)
        if not normalize_text(condition):
            st.warning("Enter the condition you want to compare.")
        else:
            try:
                with st.spinner("Searching ClinicalTrials.gov…"):
                    trial_rows = load_trial_programs(condition.strip(), selected_company)
            except (RequestException, KeyError, ValueError):
                st.error("ClinicalTrials.gov is unavailable. Try again or open the Example case.")
            else:
                st.session_state["trial_result"] = (search_target, condition.strip(), trial_rows)

    trial_result = st.session_state.get("trial_result")
    if (
        trial_result
        and trial_result[0] == search_target
        and normalize_text(trial_result[1]) == normalize_text(condition)
    ):
        _, searched_condition, trial_rows = trial_result
        if trial_rows:
            with st.container(border=True, key="scout_results"):
                st.subheader("Clinical trial comparison")
                st.caption(
                    f"Industry-sponsored programs with {searched_condition} in their recorded "
                    "condition. Check eligibility criteria and intended use to assess overlap."
                )
                st.dataframe(
                    trial_rows,
                    hide_index=True,
                    column_config={"Trial source": st.column_config.LinkColumn(
                        "Trial source", display_text="View registry record"
                    )},
                )
                st.download_button(
                    "Download comparison CSV", comparison_csv(trial_rows), "scout-trial-comparison.csv", "text/csv"
                )
        else:
            st.info(
                f"No matching industry trial programs for \"{searched_condition}\" in this batch. "
                "Try a specific disease name or choose one of the examples."
            )
    st.stop()

if run_search:
    st.session_state.pop("competitor_result", None)
    if not normalize_text(search_terms):
        st.warning("Enter at least one search term.")
    else:
        try:
            with st.spinner("Searching NIH project titles and summaries…"):
                candidates = load_related_companies(selected_company, search_terms.strip())
        except (RequestException, KeyError, ValueError):
            st.error("Scout couldn't retrieve related NIH projects. Try again in a moment.")
        else:
            st.session_state["competitor_result"] = (search_target, search_terms, candidates)

result = st.session_state.get("competitor_result")
if result and result[0] == search_target:
    _, submitted_terms, candidates = result
    if candidates:
        with st.container(border=True, key="scout_results"):
            st.subheader("Related companies")
            st.caption(
                f"NIH matches for {submitted_terms}. "
                "Use product or pipeline evidence to verify commercial overlap."
            )
            rows = [
                {
                    "Company": candidate["name"],
                    "NIH project": candidate["project_name"],
                    "Matched terms": ", ".join(candidate["matched_terms"]),
                    "NIH source": candidate["source"],
                }
                for candidate in candidates
            ]
            source_column = st.column_config.LinkColumn("NIH source", display_text="View award")
            st.dataframe(rows, hide_index=True, column_config={"NIH source": source_column})
            shortlisted = st.multiselect(
                "Shortlist companies to verify",
                [row["Company"] for row in rows],
                key=f"shortlist_{project_key}_{submitted_terms}",
            )
            if shortlisted:
                st.caption("Add a public product or pipeline link for each shortlisted company.")
                evidence = st.session_state.setdefault("research_evidence", {})
                shortlist_rows = []
                for row in rows:
                    if row["Company"] in shortlisted:
                        evidence_key = (search_target, row["Company"])
                        shortlist_rows.append({**row, "Product or pipeline link": evidence.get(evidence_key, "")})
                edited_rows = st.data_editor(
                    shortlist_rows,
                    hide_index=True,
                    disabled=list(rows[0]),
                    key=f"evidence_{project_key}_{submitted_terms}_{shortlisted}",
                    column_config={
                        "NIH source": source_column,
                        "Product or pipeline link": st.column_config.LinkColumn(
                            validate=r"^https?://[^\s]+$"
                        ),
                    },
                )
                for row in edited_rows:
                    evidence[(search_target, row["Company"])] = row["Product or pipeline link"] or ""
    else:
        st.info("No related NIH-funded companies matched. Try a shorter term or a broader topic.")
