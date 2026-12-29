def create_company(company_name, headquarters, offices, research_facilities, research_area):
    return {
        "name": company_name,
        "headquarters": headquarters,
        "offices": offices,
        "research_facilities": research_facilities,
        "research_area": research_area,
        "shortlisted": False,
    }


# Fictional companies for practicing location searches.
company1 = create_company(
    "NovaBio", "Boston", ["Chicago", "New York"], ["San Diego", "Seattle"], "Oncology"
)
company2 = create_company("Atlas Therapeutics", "Chicago", [], [], "Immunology")
company3 = create_company("Horizon Biotech", "Boston", ["Seattle"], [], "Neurology")
company4 = create_company("Pioneer Pharma", "San Diego", [], ["Boston"], "Genetics")
company5 = create_company("Vertex Labs", "Chicago", ["New York"], ["Seattle"], "Immunology")

companies = [company1, company2, company3, company4, company5]


def parse_choices(text):
    choices = []
    for item in text.split(","):
        choice = item.strip().lower()
        if choice != "":
            choices.append(choice)
    return choices


def filter_companies(company_list, city, research_area):
    results = []
    cities = parse_choices(city)
    research_areas = parse_choices(research_area)

    for company in company_list:
        locations = (
            [company["headquarters"]]
            + company["offices"]
            + company["research_facilities"]
        )
        city_match = not cities
        for location in locations:
            if location.strip().lower() in cities:
                city_match = True
                break

        research_match = (
            not research_areas
            or company["research_area"].strip().lower() in research_areas
        )

        if city_match and research_match:
            results.append(company)
    return results


def main():
    selected_city = input("Cities (comma-separated, Enter for all): ")
    selected_research_area = input("Research areas (comma-separated, Enter for all): ")

    match = filter_companies(companies, selected_city, selected_research_area)

    if len(match) == 0:
        print("No companies were found")
    else:
        print(f"Companies found: {len(match)}")

    for company in match:
        print(f"Company: {company['name']}")
        print(f"Headquarters: {company['headquarters']}")
        if company["offices"]:
            print("Offices:", ", ".join(company["offices"]))
        if company["research_facilities"]:
            print("Research facilities:", ", ".join(company["research_facilities"]))
        print(f"Research Area: {company['research_area']}")
        print()


if __name__ == "__main__":
    main()
