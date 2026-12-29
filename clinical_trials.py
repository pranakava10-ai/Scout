"""Find trial programs for a researcher-confirmed condition."""

import re

import requests

from competitor_search import normalize_text


def trial_programs(condition, selected_company):
    """Return one matching experimental program per industry sponsor."""
    requested = normalize_text(condition)
    if not requested:
        return []

    response = requests.get(
        "https://clinicaltrials.gov/api/v2/studies",
        params={
            "query.cond": condition,
            "filter.advanced": "AREA[LeadSponsorClass]INDUSTRY AND AREA[StudyType]INTERVENTIONAL",
            "pageSize": 50,
        },
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Unexpected ClinicalTrials.gov response")
    studies = data.get("studies") or []
    if not isinstance(studies, list):
        raise ValueError("Expected a list of clinical studies")

    sponsors_seen = {normalize_text(selected_company)}
    rows = []
    for study in studies:
        if not isinstance(study, dict):
            continue
        protocol = study.get("protocolSection") or {}
        identification = protocol.get("identificationModule") or {}
        sponsor_module = protocol.get("sponsorCollaboratorsModule") or {}
        sponsor = sponsor_module.get("leadSponsor") or {}
        sponsor_name = sponsor.get("name")
        study_id = identification.get("nctId")
        if (
            not isinstance(sponsor_name, str)
            or not sponsor_name.strip()
            or sponsor.get("class") != "INDUSTRY"
            or not isinstance(study_id, str)
            or not re.fullmatch(r"NCT[0-9]{8}", study_id)
        ):
            continue
        sponsor_key = normalize_text(sponsor_name)
        if sponsor_key in sponsors_seen:
            continue

        design = protocol.get("designModule") or {}
        status = (protocol.get("statusModule") or {}).get("overallStatus") or ""
        if design.get("studyType") != "INTERVENTIONAL" or status in {"WITHDRAWN", "TERMINATED", "SUSPENDED"}:
            continue

        conditions = (protocol.get("conditionsModule") or {}).get("conditions") or []
        matching_conditions = [
            label for label in conditions
            if isinstance(label, str) and f" {requested} " in f" {normalize_text(label)} "
        ]
        if not matching_conditions:
            continue

        arms = protocol.get("armsInterventionsModule") or {}
        experimental_groups = [
            arm for arm in (arms.get("armGroups") or []) if arm.get("type") == "EXPERIMENTAL"
        ]
        experimental_labels = {arm.get("label") for arm in experimental_groups if arm.get("label")}
        listed_interventions = {
            normalize_text(name)
            for arm in experimental_groups
            for name in (arm.get("interventionNames") or [])
        }
        treatments = []
        for intervention in arms.get("interventions") or []:
            name = intervention.get("name")
            kind = intervention.get("type")
            if (
                name
                and kind in {"DRUG", "BIOLOGICAL"}
                and (
                    experimental_labels.intersection(intervention.get("armGroupLabels") or [])
                    or normalize_text(name) in listed_interventions
                    or normalize_text(f"{kind}: {name}") in listed_interventions
                )
                and "placebo" not in normalize_text(name).split()
                and name not in treatments
            ):
                treatments.append(name)
        if not treatments:
            continue

        phases = design.get("phases") or []
        rows.append({
            "Lead sponsor": sponsor_name,
            "Treatment in experimental arm": ", ".join(treatments),
            "Condition in registry": ", ".join(matching_conditions),
            "Phase": ", ".join(
                phase.replace("EARLY_", "Early ").replace("PHASE", "Phase ") for phase in phases
            ) or "Unavailable",
            "Study status": status.replace("_", " ").capitalize() or "Unavailable",
            "Trial source": f"https://clinicaltrials.gov/study/{study_id}",
        })
        sponsors_seen.add(sponsor_key)
        if len(rows) == 6:
            break
    return rows
