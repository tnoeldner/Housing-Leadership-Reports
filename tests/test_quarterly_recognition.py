import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


with patch.dict(
    os.environ,
    {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_KEY": "test-key"},
):
    from src import database
    from src.ui import staff_recognition


class QuarterlyRecognitionTests(unittest.TestCase):
    def run_selection(self, scores, recognition_records=None):
        client = MagicMock()
        data = {
            "saved_staff_recognition": recognition_records or [],
            "staff_recognition_scores": scores,
            "reports": [
                {"user_id": "staff-id", "status": "finalized", "week_ending_date": "2026-10-03"}
            ],
            "profiles": [{"id": "staff-id", "full_name": "Example User"}],
            "quarterly_staff_recognition": [],
        }

        def table(name):
            query = MagicMock()
            query.select.return_value = query
            query.order.return_value = query
            query.gte.return_value = query
            query.lte.return_value = query
            query.lt.return_value = query
            query.range.return_value = query
            query.execute.return_value = SimpleNamespace(data=data[name])
            return query

        client.table.side_effect = table
        with (
            patch.object(database, "supabase", client),
            patch.object(database, "get_admin_client", return_value=client),
            patch.object(database, "safe_db_query", return_value=(True, [], None)),
            patch.object(database, "analyze_candidates_for_quarterly_winner", return_value={}),
        ):
            return database.select_quarterly_winners(2, 2027)

    def test_no_weekly_scores_are_not_presented_as_zero_score_candidates(self):
        result = self.run_selection([])
        self.assertTrue(result["success"])
        self.assertEqual(result["ascend_candidates"], [])
        self.assertEqual(result["north_candidates"], [])
        self.assertEqual(result["score_counts"], {"ASCEND": 0, "NORTH": 0})

    def test_saved_scores_rank_even_without_weekly_winner_records(self):
        result = self.run_selection([{
            "staff_member_name": "Example User",
            "category_type": "ASCEND",
            "category_name": "A - Accountability",
            "score": 3,
            "reasoning": "Evidence",
            "week_ending_date": "2026-10-03",
        }])
        self.assertTrue(result["success"])
        self.assertEqual(result["ascend_candidates"][0]["average_weekly_score"], 3)
        self.assertEqual(result["north_candidates"], [])
        self.assertEqual(result["score_counts"], {"ASCEND": 1, "NORTH": 0})

    def test_existing_unrelated_weekly_recognition_does_not_create_zero_score_candidates(self):
        result = self.run_selection([], [{
            "week_ending_date": "2026-09-26",
            "ascend_recognition": {"staff_member": "Example User", "score": 4},
            "north_recognition": None,
        }])
        self.assertTrue(result["success"])
        self.assertEqual(result["ascend_candidates"], [])
        self.assertEqual(result["north_candidates"], [])

    def test_null_scores_are_not_scored(self):
        result = self.run_selection([{
            "staff_member_name": "Example User",
            "category_type": "ASCEND",
            "category_name": "A - Accountability",
            "score": None,
            "week_ending_date": "2026-10-03",
        }])
        self.assertTrue(result["success"])
        self.assertEqual(result["ascend_candidates"], [])
        self.assertEqual(result["score_counts"]["ASCEND"], 0)

    def test_admin_who_is_also_supervisor_loads_all_finalized_reports(self):
        admin = MagicMock()
        admin.table.return_value.select.return_value.eq.return_value.order.return_value.range.return_value.execute.return_value = SimpleNamespace(
            data=[{"week_ending_date": "2026-10-03"}]
        )
        streamlit = MagicMock()
        streamlit.session_state = {
            "user": SimpleNamespace(id="admin-id"),
            "role": "admin",
            "is_supervisor": True,
        }
        streamlit.button.return_value = False
        streamlit.form_submit_button.return_value = False
        regular_client = MagicMock()
        with (
            patch.object(staff_recognition, "st", streamlit),
            patch.object(staff_recognition, "supabase", regular_client),
            patch.object(database, "get_admin_client", return_value=admin),
        ):
            staff_recognition.staff_recognition_page()
        admin.table.return_value.select.return_value.eq.assert_called_once_with("status", "finalized")
        regular_client.rpc.assert_not_called()

    def test_quarter_range_uses_fiscal_year(self):
        start, end = staff_recognition._quarter_bounds(2027, 2)
        self.assertEqual(start.isoformat(), "2026-10-01")
        self.assertEqual(end.isoformat(), "2026-12-31")

    def test_admin_report_fetch_paginates(self):
        admin = MagicMock()
        query = admin.table.return_value.select.return_value.eq.return_value.order.return_value
        query.range.return_value.execute.side_effect = [
            SimpleNamespace(data=[{"id": i} for i in range(1000)]),
            SimpleNamespace(data=[{"id": 1000}]),
        ]
        reports = staff_recognition._load_all_finalized_reports(admin)
        self.assertEqual(len(reports), 1001)
        self.assertEqual(query.range.call_args_list[1].args, (1000, 1999))

    def test_bulk_run_processes_only_selected_quarter_weeks(self):
        reports = [
            {"week_ending_date": "2026-09-26"},
            {"week_ending_date": "2026-10-03"},
            {"week_ending_date": "2026-10-10"},
            {"week_ending_date": "2027-01-02"},
        ]
        streamlit = MagicMock()
        streamlit.session_state = {
            "user": SimpleNamespace(id="admin-id"),
            "role": "admin",
            "is_supervisor": True,
        }
        streamlit.button.return_value = False
        streamlit.form_submit_button.return_value = True
        streamlit.checkbox.return_value = True
        streamlit.number_input.return_value = 2027
        streamlit.selectbox.side_effect = lambda label, options, **kwargs: (
            2 if label == "Fiscal Quarter" else options[0]
        )
        with (
            patch.object(staff_recognition, "st", streamlit),
            patch.object(database, "get_admin_client"),
            patch.object(staff_recognition, "_load_all_finalized_reports", return_value=reports),
            patch.object(staff_recognition, "load_rubrics", return_value={"rubric": "test"}),
            patch.object(staff_recognition, "evaluate_staff_performance", return_value={"all_staff_scores": []}) as evaluate,
            patch.object(staff_recognition, "_save_weekly_results", return_value=(True, "Saved")) as save,
        ):
            staff_recognition.staff_recognition_page()
        self.assertEqual(evaluate.call_count, 2)
        self.assertEqual([call.args[2] for call in save.call_args_list], ["2026-10-03", "2026-10-10"])

    def test_incomplete_ai_results_do_not_replace_scores(self):
        reports = [
            {"team_member": "First", "user_id": "id-1"},
            {"team_member": "Second", "user_id": "id-2"},
        ]
        recognition = {"all_staff_scores": [{"staff_member": "First", "staff_member_id": "id-1"}]}
        with patch.object(staff_recognition, "save_staff_performance_scores") as save:
            success, message = staff_recognition._save_weekly_results(reports, recognition, "2026-10-03", "admin")
        self.assertFalse(success)
        self.assertIn("every staff member", message)
        save.assert_not_called()

    def test_repeated_score_saves_use_transactional_replacement(self):
        client = MagicMock()
        client.rpc.return_value.execute.return_value = SimpleNamespace(data=1)
        scores = [{
            "staff_member": "First",
            "staff_member_id": "00000000-0000-4000-8000-000000000001",
            "ascend_scores": [{"category": "A", "score": 3}],
        }]
        recognition = {"ascend_recognition": {"staff_member": "First"}, "north_recognition": {}}
        with patch.object(database, "get_admin_client", return_value=client):
            first = database.save_staff_performance_scores(scores, "2026-10-03", "admin", recognition)
            second = database.save_staff_performance_scores(scores, "2026-10-03", "admin", recognition)
        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        self.assertEqual(client.rpc.call_count, 2)
        for call in client.rpc.call_args_list:
            self.assertEqual(call.args[0], "replace_weekly_staff_scores")
            self.assertEqual(call.args[1]["p_week_ending_date"], "2026-10-03")
            self.assertEqual(len(call.args[1]["p_scores"]), 1)
            self.assertIn("ascend_recognition", call.args[1]["p_recognition"])
        client.table.assert_not_called()

    def test_replacement_failure_is_reported_without_saving_recognition(self):
        reports = [{"team_member": "First", "user_id": "id-1"}]
        recognition = {"all_staff_scores": [{"staff_member": "First", "staff_member_id": "id-1"}]}
        with patch.object(staff_recognition, "save_staff_performance_scores", return_value={"success": False, "message": "database error"}):
            success, message = staff_recognition._save_weekly_results(reports, recognition, "2026-10-03", "admin")
        self.assertFalse(success)
        self.assertIn("database error", message)


if __name__ == "__main__":
    unittest.main()
