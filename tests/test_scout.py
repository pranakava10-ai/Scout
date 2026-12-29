import importlib
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from clinical_trials import trial_programs
from competitor_search import find_related_companies
from nih_api import fetch_awards_by_company, fetch_nih_awards
from shortlist_db import list_companies, save_company


DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard.py"


def award(award_id, title="Sample project"):
    return {
        "award_id": award_id,
        "project_name": title,
        "award_amount": 1250,
        "award_date": "2026-08-20",
        "source": f"https://reporter.nih.gov/project-details/{award_id}",
        "abstract": "A sample summary.",
    }


class DataTests(unittest.TestCase):
    @patch("nih_api.requests.post")
    def test_nih_date_filter_and_missing_fields(self, post):
        post.return_value.json.return_value = {"results": None}
        self.assertEqual(fetch_nih_awards({}, 25), [])
        post.return_value.json.return_value = {"results": [
            None,
            {"organization": {"org_name": " Example Company "}, "project_title": "Award",
             "appl_id": 1, "award_amount": "1,250", "award_notice_date": "2026-08-20T00:00:00"},
            {"organization": {"org_name": "Example Company"}, "project_title": "Missing date",
             "award_amount": "not reported", "award_notice_date": "unknown"},
        ]}
        awards = fetch_awards_by_company("SAN DIEGO", "CA", "2026-07-01", "2026-09-01")["Example Company"]
        self.assertEqual(awards[0]["award_amount"], 1250)
        self.assertEqual(awards[0]["award_date"], "2026-08-20")
        self.assertIsNone(awards[1]["award_date"])
        self.assertIsNone(awards[1]["award_amount"])
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["criteria"]["award_notice_date"], {
            "from_date": "2026-07-01", "to_date": "2026-09-01",
        })
        self.assertEqual(payload["sort_order"], "desc")

    @patch("competitor_search.fetch_nih_awards")
    def test_repeated_normalized_terms_do_not_boost_rank(self, fetch):
        fetch.return_value = [{"name": "Candidate", **award(1, "RNA profiling")}]
        rows = find_related_companies("Focal company", "RNA-profiling, RNA profiling")
        self.assertEqual(rows[0]["matched_terms"], ["rna-profiling"])

    @patch("clinical_trials.requests.get")
    def test_reads_experimental_treatments_from_arm_names(self, get):
        get.return_value.json.return_value = {"studies": [{"protocolSection": {
            "identificationModule": {"nctId": "NCT00000001"},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Example", "class": "INDUSTRY"}},
            "designModule": {"studyType": "INTERVENTIONAL", "phases": None},
            "conditionsModule": {"conditions": ["Breast Cancer"]},
            "armsInterventionsModule": {
                "armGroups": [{"type": "EXPERIMENTAL", "label": "Arm A", "interventionNames": ["Drug: A"]}],
                "interventions": [{"name": "A", "type": "DRUG", "armGroupLabels": None},
                                  {"name": "B", "type": "DRUG", "armGroupLabels": ["Control"]}],
            },
        }}]}
        rows = trial_programs("Breast cancer", "Selected company")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Treatment in experimental arm"], "A")
        self.assertEqual(rows[0]["Phase"], "Unavailable")

    @patch("builtins.input", side_effect=AssertionError("Imported script prompted for input"))
    @patch("requests.get", side_effect=AssertionError("Imported script made a network request"))
    def test_practice_scripts_can_be_imported_without_running(self, request, prompt):
        for name in ("main", "api_practice", "sponsor_search"):
            importlib.import_module(name)
        request.assert_not_called()
        prompt.assert_not_called()


class DashboardTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.enterContext(patch.dict(os.environ, {"SCOUT_LOCAL_SHORTLIST": "0"}))
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("shortlist_db.DATABASE_PATH", Path(directory) / "shortlist.sqlite3"))
        self.awards = [award(1), award(2)]
        self.enterContext(patch(
            "nih_api.fetch_awards_by_company", side_effect=lambda *args: {"Example Company": list(self.awards)}
        ))

    def test_award_selection_survives_reordering(self):
        app = AppTest.from_file(DASHBOARD).run()
        next(w for w in app.selectbox if w.label == "Funded project").select_index(1).run()
        self.awards.reverse()
        st.cache_data.clear()
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(app.get("link_button")[0].proto.url.endswith("/2"))

    def test_clinical_results_stay_with_their_condition(self):
        with patch("clinical_trials.trial_programs", return_value=[
            {"Lead sponsor": "Trial sponsor", "Trial source": "https://clinicaltrials.gov/study/NCT00000001"}
        ]):
            app = AppTest.from_file(DASHBOARD).run()
            next(w for w in app.selectbox if w.label == "Trial condition").select("Breast cancer").run()
            next(w for w in app.button if w.label == "Find trial programs").click().run()
            self.assertTrue(app.dataframe)
            next(w for w in app.selectbox if w.label == "Trial condition").select("Non-small cell lung cancer").run()
            self.assertFalse(app.dataframe)

    @patch.dict(os.environ, {"SCOUT_LOCAL_SHORTLIST": "1"})
    def test_shortlist_is_persistent_and_has_an_export(self):
        app = AppTest.from_file(DASHBOARD).run()
        app.text_area[0].set_value("Check the target market.")
        next(w for w in app.button if w.label == "Save company").click().run()
        self.assertEqual(list_companies()[0]["note"], "Check the target market.")
        save_company("EXAMPLE COMPANY", "San Diego, CA", award(2, "Updated award"), "New note")
        other_session = AppTest.from_file(DASHBOARD)
        other_session.session_state["scout_view"] = "Shortlist"
        other_session.run()
        self.assertFalse(other_session.exception)
        self.assertEqual(other_session.dataframe[0].value["Funded project"].tolist(), ["Updated award"])
        self.assertEqual(other_session.get("download_button")[0].proto.label, "Download shortlist CSV")

    def test_demo_shortlist_is_isolated_by_session(self):
        visitor = AppTest.from_file(DASHBOARD).run()
        visitor.text_area[0].set_value("My private note")
        next(w for w in visitor.button if w.label == "Save company").click().run()
        visitor.radio[0].set_value("Shortlist").run()
        self.assertFalse(visitor.exception)
        self.assertEqual(visitor.dataframe[0].value["Research note"].tolist(), ["My private note"])
        self.assertEqual(visitor.get("download_button")[0].proto.label, "Download shortlist CSV")

        other_visitor = AppTest.from_file(DASHBOARD)
        other_visitor.session_state["scout_view"] = "Shortlist"
        other_visitor.run()
        self.assertFalse(other_visitor.exception)
        self.assertFalse(other_visitor.dataframe)

        next(w for w in visitor.button if w.label == "Remove company").click().run()
        self.assertFalse(visitor.exception)
        self.assertFalse(visitor.dataframe)

    def test_research_evidence_survives_another_selection(self):
        candidates = [
            {"name": name, **award(index), "matched_terms": ["sample"]}
            for index, name in enumerate(["Lab A", "Lab B"], start=3)
        ]
        with patch("competitor_search.find_related_companies", return_value=candidates):
            app = AppTest.from_file(DASHBOARD).run()
            app.radio[1].set_value("Related NIH research").run()
            next(w for w in app.button if w.label == "Find related companies").click().run()
            app.multiselect[0].select("Lab A").run()
            editor_key = "evidence_" + app.multiselect[0].key.removeprefix("shortlist_") + "_['Lab A']"
            app.session_state[editor_key] = {
                "edited_rows": {0: {"Product or pipeline link": "https://example.org/product"}},
                "added_rows": [],
                "deleted_rows": [],
            }
            app.run()
            app.multiselect[0].select("Lab B").run()
            self.assertFalse(app.exception)
            self.assertEqual(
                app.dataframe[1].value.iloc[0]["Product or pipeline link"],
                "https://example.org/product",
            )


if __name__ == "__main__":
    unittest.main()
