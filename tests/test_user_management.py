import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


with patch.dict(
    os.environ,
    {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_KEY": "test-key"},
):
    from src.ui import admin_settings


class RerunRequested(BaseException):
    pass


class UserManagementTests(unittest.TestCase):
    def test_unnamed_profile_is_selectable_and_its_name_can_be_saved(self):
        user_id = "00000000-0000-4000-8000-000000000001"
        profile = {
            "id": user_id,
            "full_name": None,
            "email": None,
            "title": "",
            "role": "user",
            "supervisor_id": None,
            "archived_at": None,
        }
        client = MagicMock()
        table = client.table.return_value
        table.select.return_value.order.return_value.execute.return_value = SimpleNamespace(
            data=[profile]
        )
        table.update.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": user_id}], count=1
        )
        streamlit = MagicMock()
        streamlit.session_state = {"user": SimpleNamespace(id="admin-id"), "role": "admin"}
        streamlit.tabs.return_value = [MagicMock() for _ in range(9)]
        streamlit.columns.side_effect = lambda count: [MagicMock() for _ in range(count)]
        streamlit.selectbox.side_effect = lambda label, options, **kwargs: options[0]
        streamlit.text_input.side_effect = lambda label, **kwargs: (
            "Example User" if label == "Full Name" else kwargs.get("value", "")
        )
        streamlit.button.side_effect = lambda label, **kwargs: label == "Save Changes"
        streamlit.rerun.side_effect = RerunRequested()

        with (
            patch.object(admin_settings, "st", streamlit),
            patch.object(admin_settings, "get_admin_client", return_value=client),
            patch.object(admin_settings.time, "sleep"),
            self.assertRaises(RerunRequested),
        ):
            admin_settings.admin_settings_page()

        staff_selector = next(
            call for call in streamlit.selectbox.call_args_list
            if call.args[0] == "Select Staff Member"
        )
        self.assertEqual(staff_selector.kwargs["options"], [user_id])
        self.assertEqual(staff_selector.kwargs["format_func"](user_id), user_id)
        table.update.assert_called_once_with({
            "full_name": "Example User",
            "role": "user",
            "title": "",
            "supervisor_id": None,
        })
        table.update.return_value.eq.assert_called_once_with("id", user_id)


if __name__ == "__main__":
    unittest.main()
