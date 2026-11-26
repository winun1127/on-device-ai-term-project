from toolcall_eval.scoring import score_output

CALENDAR = {"name": "create_calendar_event", "arguments": {"title": "Team sync", "datetime": "2025-06-05T15:00:00"}}
EMAIL = {"name": "send_email", "arguments": {"to": "bob@example.com", "subject": "Hi", "body": "See you"}}


def tool_call(name, arguments_json):
    return '<tool_call>\n{"name": "' + name + '", "arguments": ' + arguments_json + "}\n</tool_call>"


def test_exact_output_is_correct():
    output = tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    assert score_output(output, [CALENDAR]).correct


def test_wrong_function_name_is_wrong():
    output = tool_call("send_email", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    assert not score_output(output, [CALENDAR]).correct


def test_unknown_function_name_is_wrong():
    output = tool_call("create_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    score = score_output(output, [CALENDAR])
    assert not score.correct
    assert score.error.startswith("parse")


def test_wrong_argument_value_is_wrong():
    output = tool_call("create_calendar_event", '{"title": "Team meeting", "datetime": "2025-06-05T15:00:00"}')
    assert not score_output(output, [CALENDAR]).correct


def test_missing_or_extra_argument_is_wrong():
    missing = tool_call("create_calendar_event", '{"title": "Team sync"}')
    extra = tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00", "x": "1"}')
    assert not score_output(missing, [CALENDAR]).correct
    assert not score_output(extra, [CALENDAR]).correct


def test_missing_call_is_wrong():
    output = tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    assert not score_output(output, [CALENDAR, EMAIL]).correct


def test_extra_call_is_wrong():
    output = (
        tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
        + "\n"
        + tool_call("send_email", '{"to": "bob@example.com", "subject": "Hi", "body": "See you"}')
    )
    assert not score_output(output, [CALENDAR]).correct


def test_invalid_json_is_wrong():
    output = '<tool_call>\n{"name": "create_calendar_event", "arguments": {"title": "Team sync",}}\n</tool_call>'
    score = score_output(output, [CALENDAR])
    assert not score.correct
    assert score.error.startswith("parse")


def test_plain_text_when_a_call_is_expected_is_wrong():
    assert not score_output("Sure, I scheduled it.", [CALENDAR]).correct


def test_call_order_is_ignored():
    output = (
        tool_call("send_email", '{"to": "bob@example.com", "subject": "Hi", "body": "See you"}')
        + "\n"
        + tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    )
    assert score_output(output, [CALENDAR, EMAIL]).correct


def test_duplicate_calls_count():
    once = tool_call("turn_on_flashlight", "{}")
    gold_twice = [{"name": "turn_on_flashlight", "arguments": {}}] * 2
    assert not score_output(once, gold_twice).correct


def test_argument_key_order_is_ignored():
    output = tool_call("create_calendar_event", '{"datetime": "2025-06-05T15:00:00", "title": "Team sync"}')
    assert score_output(output, [CALENDAR]).correct


def test_string_whitespace_is_stripped_on_both_sides():
    output = tool_call("create_calendar_event", '{"title": "  Team sync\\n", "datetime": "2025-06-05T15:00:00 "}')
    gold = [{"name": "create_calendar_event", "arguments": {"title": "Team sync ", "datetime": "2025-06-05T15:00:00"}}]
    assert score_output(output, gold).correct


def test_inner_whitespace_and_case_are_not_normalised():
    inner = tool_call("create_calendar_event", '{"title": "Team  sync", "datetime": "2025-06-05T15:00:00"}')
    case = tool_call("create_calendar_event", '{"title": "team sync", "datetime": "2025-06-05T15:00:00"}')
    assert not score_output(inner, [CALENDAR]).correct
    assert not score_output(case, [CALENDAR]).correct


def test_dates_are_compared_as_gold_text():
    output = tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05 15:00"}')
    assert not score_output(output, [CALENDAR]).correct


def test_nested_strings_are_stripped():
    gold = [{"name": "sendMessage", "arguments": {"endpointValue": "1", "messageBody": "hi", "imageUris": ["a.png"]}}]
    output = tool_call("sendMessage", '{"messageBody": "hi ", "endpointValue": "1", "imageUris": [" a.png"]}')
    assert score_output(output, gold).correct


def test_text_answer_expected_and_given_is_correct():
    assert score_output("I sent the message to Alice.", []).correct


def test_text_answer_expected_but_call_made_is_wrong():
    output = tool_call("create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}')
    assert not score_output(output, []).correct


def test_leading_think_block_is_ignored():
    output = "<think>\n\n</think>\n\n" + tool_call(
        "create_calendar_event", '{"title": "Team sync", "datetime": "2025-06-05T15:00:00"}'
    )
    assert score_output(output, [CALENDAR]).correct
