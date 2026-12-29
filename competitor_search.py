"""Find source-backed research matches without a model or a paid API."""

import re

from nih_api import fetch_nih_awards


GENERAL_WORDS = set(
    "about after also and are based can development detection diseases does effects evaluation "
    "first for from into method model multiplexed novel platform project research "
    "study system than test the their these this therapeutic through toward treatment using which "
    "with work assay".split()
)


def suggest_search_terms(title):
    """Suggest up to four editable terms from the NIH project title."""
    suggestions = []
    for word in re.findall(r"[^\W_]+(?:-[^\W_]+)*", title):
        normalized = word.casefold()
        if len(word) > 2 and normalized not in GENERAL_WORDS and normalized not in suggestions:
            suggestions.append(normalized)
        if len(suggestions) == 4:
            break
    return ", ".join(suggestions)


def normalize_text(text):
    """Ignore punctuation and capitalization when comparing words or names."""
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def matching_terms(text, terms):
    padded_text = f" {normalize_text(text)} "
    return [term for term in terms if f" {normalize_text(term)} " in padded_text]


def find_related_companies(company, search_text):
    """Find a sourced award per company, ordered by how many terms it matches."""
    terms = []
    seen_terms = set()
    for item in search_text.split(","):
        term = item.replace('"', "").strip()
        normalized = normalize_text(term)
        if normalized and normalized not in seen_terms:
            terms.append(term.casefold())
            seen_terms.add(normalized)
    if not terms:
        return []

    criteria = {
        "activity_codes": ["R43", "R44"],
        "use_relevance": True,
        "advanced_text_search": {
            "operator": "or",
            "search_field": "projecttitle,abstracttext",
            "search_text": " ".join(f'"{term}"' for term in terms),
        },
    }
    awards = fetch_nih_awards(criteria, limit=50)

    selected_name = normalize_text(company)
    candidates = []
    for award in awards:
        name = normalize_text(award["name"])
        if name == selected_name or not award["source"]:
            continue

        title_matches = matching_terms(award["project_name"], terms)
        abstract_matches = matching_terms(award["abstract"] or "", terms)
        matches = [term for term in terms if term in title_matches or term in abstract_matches]
        if matches:
            score = (len(matches), len(title_matches))
            candidates.append((score, name, {**award, "matched_terms": matches}))

    # Sort first so each company keeps its best matching award.
    candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    companies = []
    seen = set()
    for _, name, award in candidates:
        if name not in seen:
            seen.add(name)
            companies.append(award)
        if len(companies) == 6:
            break
    return companies
