import copy

import pytest

from toolcall_slm import mobile_actions as ma
from toolcall_slm import prompt_contract as pc

GOLDEN = {c["id"]: c for c in pc.load_contract()["cases"]}


def _tool(name, desc, props=None, required=None):
    params = {"type": "OBJECT", "properties": props or {}}
    if required:
        params["required"] = required
    return {"function": {"name": name, "description": desc, "parameters": params}}


# First row of google/mobile-actions (train), as published.
RAW_ROW = {
    "metadata": "train",
    "tools": [
        _tool("turn_off_flashlight", "Turns the flashlight off."),
        _tool("open_wifi_settings", "Opens the Wi-Fi settings."),
        _tool(
            "create_calendar_event",
            "Creates a new calendar event.",
            {
                "title": {"type": "STRING", "description": "The title of the event."},
                "datetime": {"type": "STRING", "description": "The date and time of the event in the format YYYY-MM-DDTHH:MM:SS."},
            },
            ["title", "datetime"],
        ),
        _tool(
            "show_map",
            "Shows a location on the map.",
            {"query": {"type": "STRING", "description": "The location to search for. May be the name of a place, a business, or an address."}},
            ["query"],
        ),
        _tool(
            "send_email",
            "Sends an email.",
            {
                "subject": {"type": "STRING", "description": "The subject of the email."},
                "body": {"type": "STRING", "description": "The body of the email."},
                "to": {"type": "STRING", "description": "The email address of the recipient."},
            },
            ["to", "subject"],
        ),
        _tool("turn_on_flashlight", "Turns the flashlight on."),
        _tool(
            "create_contact",
            "Creates a contact in the phone's contact list.",
            {
                "first_name": {"type": "STRING", "description": "The first name of the contact."},
                "last_name": {"type": "STRING", "description": "The last name of the contact."},
                "phone_number": {"type": "STRING", "description": "The phone number of the contact."},
                "email": {"type": "STRING", "description": "The email address of the contact."},
            },
            ["first_name", "last_name"],
        ),
    ],
    "messages": [
        {
            "role": "developer",
            "content": "Current date and time given in YYYY-MM-DDTHH:MM:SS format: 2025-06-04T15:29:23\nDay of week is Wednesday\nYou are a model that can do function calling with the following functions\n",
        },
        {"role": "user", "content": 'Please set a reminder for a "Team Sync Meeting" this Friday, June 6th, 2025, at 2 PM.'},
        {
            "role": "assistant",
            "tool_calls": [{"function": {"name": "create_calendar_event", "arguments": {"datetime": "2025-06-06T14:00:00", "title": "Team Sync Meeting"}}}],
        },
    ],
}


def test_converted_row_uses_contract_prompt_with_date_and_weekday_in_system_message():
    ex = ma.convert_row(RAW_ROW, index=0)
    assert ex["prompt"] == GOLDEN["single_call"]["prompt"]
    assert "2025-06-04T15:29:23\nDay of week is Wednesday" in ex["prompt"]


def test_converted_row_completion_is_the_tool_call_output_then_end_of_turn():
    ex = ma.convert_row(RAW_ROW, index=0)
    assert ex["completion"] == GOLDEN["single_call"]["model_output"] + "<|im_end|>"
    assert ex["tool_calls"] == [
        {"name": "create_calendar_event", "arguments": {"datetime": "2025-06-06T14:00:00", "title": "Team Sync Meeting"}}
    ]


def test_converted_row_keeps_split_and_a_stable_id():
    ex = ma.convert_row(RAW_ROW, index=0)
    assert ex["split"] == "train"
    assert ex["id"] == "mobile_actions-train-00000"


def test_row_whose_tool_schema_differs_from_the_contract_is_rejected():
    row = copy.deepcopy(RAW_ROW)
    row["tools"][2]["function"]["parameters"]["properties"]["title"]["description"] = "Something else."
    with pytest.raises(ValueError, match="create_calendar_event"):
        ma.convert_row(row, index=0)


def test_row_whose_weekday_disagrees_with_its_date_is_rejected():
    row = copy.deepcopy(RAW_ROW)
    row["messages"][0]["content"] = row["messages"][0]["content"].replace("Wednesday", "Thursday")
    with pytest.raises(ValueError, match="Thursday"):
        ma.convert_row(row, index=0)
