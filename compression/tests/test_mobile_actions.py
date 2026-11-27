import copy
from datetime import datetime

import pytest

from toolcall_slm import mobile_actions as ma
from toolcall_slm import prompt_contract as pc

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


# RAW_ROW's tools as the prompt lists them: in the row's order and property order,
# JSON Schema types in lower case.
ROW_TOOLS = [
    {"type": "function", "function": {"name": "turn_off_flashlight", "description": "Turns the flashlight off.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "open_wifi_settings", "description": "Opens the Wi-Fi settings.", "parameters": {"type": "object", "properties": {}}}},
    {
        "type": "function",
        "function": {
            "name": "create_calendar_event",
            "description": "Creates a new calendar event.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "The title of the event."},
                    "datetime": {"type": "string", "description": "The date and time of the event in the format YYYY-MM-DDTHH:MM:SS."},
                },
                "required": ["title", "datetime"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "show_map",
            "description": "Shows a location on the map.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "The location to search for. May be the name of a place, a business, or an address."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Sends an email.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string", "description": "The subject of the email."},
                    "body": {"type": "string", "description": "The body of the email."},
                    "to": {"type": "string", "description": "The email address of the recipient."},
                },
                "required": ["to", "subject"],
            },
        },
    },
    {"type": "function", "function": {"name": "turn_on_flashlight", "description": "Turns the flashlight on.", "parameters": {"type": "object", "properties": {}}}},
    {
        "type": "function",
        "function": {
            "name": "create_contact",
            "description": "Creates a contact in the phone's contact list.",
            "parameters": {
                "type": "object",
                "properties": {
                    "first_name": {"type": "string", "description": "The first name of the contact."},
                    "last_name": {"type": "string", "description": "The last name of the contact."},
                    "phone_number": {"type": "string", "description": "The phone number of the contact."},
                    "email": {"type": "string", "description": "The email address of the contact."},
                },
                "required": ["first_name", "last_name"],
            },
        },
    },
]


def test_converted_row_prompt_lists_the_rows_own_tools_not_the_contract():
    ex = ma.convert_row(RAW_ROW, index=0)
    assert ex["tools"] == ROW_TOOLS
    assert ex["prompt"] == pc.render_prompt(ex["messages"], now=datetime(2025, 6, 4, 15, 29, 23), tools=ROW_TOOLS)
    assert "2025-06-04T15:29:23\nDay of week is Wednesday" in ex["prompt"]
    assert '"name": "list_tasks"' not in ex["prompt"]


def test_converted_row_completion_follows_the_rows_property_order_and_parses_with_its_tools():
    row = copy.deepcopy(RAW_ROW)
    row["messages"][2]["tool_calls"] = [
        {"function": {"name": "send_email", "arguments": {"to": "a@b.c", "subject": "Hi", "body": "Yo"}}},
        {"function": {"name": "turn_on_flashlight", "arguments": {}}},
    ]
    ex = ma.convert_row(row, index=0)
    assert ex["completion"] == (
        '<tool_call>\n{"name": "send_email", "arguments": {"subject": "Hi", "body": "Yo", "to": "a@b.c"}}\n</tool_call>\n'
        '<tool_call>\n{"name": "turn_on_flashlight", "arguments": {}}\n</tool_call><|im_end|>'
    )
    assert pc.parse_tool_calls(ex["completion"].removesuffix(pc.END_OF_TURN), tools=ex["tools"]) == ex["tool_calls"]


def test_converted_row_keeps_split_and_a_stable_id():
    ex = ma.convert_row(RAW_ROW, index=0)
    assert ex["split"] == "train"
    assert ex["id"] == "mobile_actions-train-00000"


def test_row_whose_weekday_disagrees_with_its_date_is_rejected():
    row = copy.deepcopy(RAW_ROW)
    row["messages"][0]["content"] = row["messages"][0]["content"].replace("Wednesday", "Thursday")
    with pytest.raises(ValueError, match="Thursday"):
        ma.convert_row(row, index=0)
