"""Look up industry sponsors in one small batch of public study records."""
import json
import ssl
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen


def fetch_studies(condition):
    parameters = {
        "query.cond": condition,
        "filter.advanced": "AREA[LeadSponsorClass]INDUSTRY",
        "fields": "NCTId,BriefTitle,LeadSponsorName,LeadSponsorClass,Condition",
        "pageSize": 10,
    }
    url = "https://clinicaltrials.gov/api/v2/studies?" + urlencode(parameters)
    context = ssl.create_default_context()
    # Some macOS Python installations have no default certificate bundle.
    if not ssl.get_default_verify_paths().cafile and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    with urlopen(url, timeout=15, context=context) as response:
        data = json.load(response)
        if not isinstance(data, dict):
            raise ValueError("Unexpected ClinicalTrials.gov response")
        studies = data.get("studies") or []
        if not isinstance(studies, list):
            raise ValueError("Expected a list of studies")
        return studies


def show_sponsors(studies, condition):
    seen = set()
    skipped = 0
    for study in studies:
        if not isinstance(study, dict):
            skipped += 1
            continue
        protocol = study.get("protocolSection") or {}
        details = protocol.get("identificationModule") or {}
        sponsor_module = protocol.get("sponsorCollaboratorsModule") or {}
        sponsor = sponsor_module.get("leadSponsor") or {}
        conditions = (protocol.get("conditionsModule") or {}).get("conditions") or []
        name = sponsor.get("name")
        study_id = details.get("nctId")
        if not name or not study_id or not conditions:
            skipped += 1
            continue
        if sponsor.get("class") != "INDUSTRY" or name in seen:
            continue
        if condition.lower() not in ", ".join(conditions).lower():
            continue

        seen.add(name)
        print(f"\nLead sponsor: {name}")
        print("Conditions:", ", ".join(conditions))
        print(f"Study: https://clinicaltrials.gov/study/{study_id}")

    print(f"\nDistinct sponsors in this batch: {len(seen)}")
    if skipped:
        print(f"Incomplete records skipped: {skipped}")


if __name__ == "__main__":
    topic = input("Study condition (Enter for asthma): ").strip() or "asthma"
    try:
        studies = fetch_studies(topic)
    except (URLError, TimeoutError, OSError, ValueError, KeyError):
        print("Could not load study data. Try again later or run main.py for fictional examples.")
    else:
        show_sponsors(studies, topic)
