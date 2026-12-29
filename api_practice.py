"""Practice reading study sponsors from the public registry."""

import requests


def main():
    url = "https://clinicaltrials.gov/api/v2/studies?query.cond=diabetes&pageSize=10"
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        studies = response.json().get("studies") or []
        if not isinstance(studies, list):
            raise ValueError("Expected a list of studies")
    except (requests.RequestException, ValueError, AttributeError):
        print("Could not load studies. Try again later.")
        return

    print(f"Studies returned: {len(studies)}")
    for study in studies:
        if not isinstance(study, dict):
            continue
        protocol = study.get("protocolSection") or {}
        sponsor_module = protocol.get("sponsorCollaboratorsModule") or {}
        sponsor = sponsor_module.get("leadSponsor") or {}

        print()
        print("Lead Sponsor:", sponsor.get("name", "Not listed"))

        for collaborator in sponsor_module.get("collaborators") or []:
            print("Collaborator:", collaborator.get("name", "Not listed"))


if __name__ == "__main__":
    main()
