from datetime import date
from math import isfinite

import requests


def clean_text(value):
    return value.strip() if isinstance(value, str) else ""


def clean_award_date(value):
    try:
        return date.fromisoformat(clean_text(value)[:10]).isoformat()
    except ValueError:
        return None


def clean_award_amount(value):
    if type(value) is int:
        return value
    if isinstance(value, str):
        try:
            value = float(value.replace(",", ""))
        except ValueError:
            return None
    if type(value) is float and isfinite(value):
        return int(value) if value.is_integer() else value
    return None


def award_identity(award):
    """Identify an award independently of its place in the response."""
    if award.get("award_id") is not None:
        return ("award", str(award["award_id"]))
    if award.get("source"):
        return ("source", award["source"])
    return ("details", award["project_name"], award.get("award_date"), award.get("award_amount"))


def fetch_nih_awards(criteria, limit, sort_field=None):
    """Return Scout award records for the supplied NIH filters."""
    url = "https://api.reporter.nih.gov/v2/projects/search"
    payload = {"criteria": criteria, "limit": limit}
    if sort_field:
        payload.update(sort_field=sort_field, sort_order="desc")
    response = requests.post(url, json=payload, timeout=15)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or "results" not in data:
        raise ValueError("Unexpected NIH RePORTER response")
    projects = data["results"]
    if projects is None:
        return []
    if not isinstance(projects, list):
        raise ValueError("Expected a list of NIH awards")

    awards = []
    for project in projects:
        if not isinstance(project, dict):
            continue
        organization = project.get("organization")
        if not isinstance(organization, dict):
            continue
        name = clean_text(organization.get("org_name"))
        title = clean_text(project.get("project_title"))
        source = clean_text(project.get("project_detail_url"))
        if name and title:
            awards.append({
                "award_id": project.get("appl_id"),
                "name": name,
                "award_amount": clean_award_amount(project.get("award_amount")),
                "project_name": title,
                "source": source if source.startswith(("https://", "http://")) else None,
                "award_date": clean_award_date(project.get("award_notice_date")),
                "abstract": clean_text(project.get("abstract_text")) or None,
            })
    return awards


def fetch_awards_by_company(city="SAN DIEGO", state="CA", from_date=None, to_date=None):
    criteria = {
        "org_cities": [city],
        "org_states": [state],
        "activity_codes": ["R43", "R44"],
    }
    if from_date or to_date:
        criteria["award_notice_date"] = {
            "from_date": from_date or "",
            "to_date": to_date or "",
        }
    awards_by_company = {}
    awards = fetch_nih_awards(criteria, limit=25, sort_field="award_notice_date")
    awards.sort(key=lambda award: award["award_date"] or "", reverse=True)
    for award in awards:
        name = award["name"]
        if name not in awards_by_company:
            awards_by_company[name] = []

        awards_by_company[name].append(award)

    return awards_by_company


if __name__ == "__main__":
    awards_by_company = fetch_awards_by_company()
    for name, company_awards in awards_by_company.items():
        print(f"{name}: {len(company_awards)} award(s)")

