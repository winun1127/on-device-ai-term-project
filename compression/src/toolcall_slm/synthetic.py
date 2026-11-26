"""Template-based synthetic ChatApp examples in the prompt contract format.

A scenario is one user instruction and the conversation the agent has about
it. Each model turn of a scenario becomes one row, like a Mobile Actions row:
{id, split, now, messages, prompt, completion, tool_calls} plus `scenario`,
`kind` and `step`. `messages` is the history before the model turn and
`tool_calls` the ground truth for that turn ([] for a plain text answer).

The flow follows the upstream ChatApp and agent:
- searchContacts returns a list of ContactSearchResult objects; its tool turn
  is that list as JSON. sendMessage returns "Message sent to: <name>."
- makeCall and the Mobile Actions demo functions return a PendingIntent, which
  ends the agent turn, so no model turn follows them.
- Calls that don't need the search result are made together with the final
  dependent call, so a PendingIntent never cuts the flow short.
"""

import json
import random
from datetime import datetime, timedelta

from toolcall_slm import prompt_contract as pc

# Upstream ChatApp RecipientsRepository (android/appfunctions 8340c0c).
UPSTREAM_RECIPIENTS = [
    ("1", "Alice Smith", "alice@example.com"),
    ("2", "Bob Johnson", "bob@example.com"),
    ("3", "Charlie Brown", "charlie@example.com"),
    ("4", "David Wilson", "david@example.com"),
    ("5", "Eve Davis", "eve@example.com"),
    ("6", "Frank Miller", "frank@example.com"),
]
UPSTREAM_GROUPS = [("g1", "Work Friends"), ("g2", "Family")]

FIRST_NAMES = [
    "Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Grace", "Henry", "Isabel", "Jack",
    "Karen", "Liam", "Mia", "Noah", "Olivia", "Paul", "Quinn", "Rachel", "Sam", "Tina",
    "Umar", "Victor", "Wendy", "Xavier", "Yuna", "Zoe", "Minjun", "Seoyeon", "Jiho", "Hana",
    "Daniel", "Emma", "Lucas", "Sofia", "Mateo", "Chloe", "Ethan", "Nora", "Ryan", "Leah",
]
LAST_NAMES = [
    "Smith", "Johnson", "Brown", "Wilson", "Davis", "Miller", "Kim", "Lee", "Park", "Choi",
    "Garcia", "Martinez", "Nguyen", "Chen", "Patel", "Taylor", "Anderson", "Thomas", "Moore", "Clark",
    "Lopez", "Walker", "Young", "Hall", "Wright", "Scott", "Green", "Baker", "Adams", "Nelson",
]
GROUP_NAMES = [
    "Book Club", "Soccer Team", "Project Alpha", "Roommates", "Study Group", "Hiking Crew",
    "Design Team", "Weekend Plans", "Lab Mates", "Neighbors", "Running Club", "Band Practice",
]
TIMES = [  # (spoken, hour, minute)
    ("9 AM", 9, 0), ("10:30 AM", 10, 30), ("noon", 12, 0), ("1 PM", 13, 0), ("2:30 PM", 14, 30),
    ("3 PM", 15, 0), ("4:15 PM", 16, 15), ("6 PM", 18, 0), ("7:30 PM", 19, 30), ("8 PM", 20, 0),
]
# First-person statements: usable both quoted and after "that".
STATEMENTS = [
    "I'm running late", "I'll be there in 10 minutes", "I'm on my way", "I just landed",
    "I left my keys at your place", "I'll call you after the meeting", "I'm stuck in traffic",
    "I finished the report", "I'll bring the snacks", "I can't make it today",
    "the meeting moved to {time}", "dinner is at {time}", "I'll pick you up at {time}",
    "the package arrived", "I sent you the slides", "I'll be home by {time}",
]
# Questions and other bodies: only quoted or after a colon.
QUESTIONS = [
    "Are you free for lunch?", "Can you call me back?", "Did you get my email?",
    "Want to grab coffee at {time}?", "Where should we meet?", "How did the interview go?",
    "Happy birthday!", "Thanks for your help today!", "Good luck on your exam!",
    "Can we push our call to {time}?",
]
QUOTED_SEND_TEMPLATES = [
    'Text {who} "{body}"',
    'Send a message to {who} saying "{body}"',
    'Send {who} a message on ChatApp: {body}',
    'Message {who}: {body}',
    'On ChatApp, tell {who} "{body}"',
    'Can you send "{body}" to {who}?',
    'Please text {who} on ChatApp saying "{body}"',
]
THAT_SEND_TEMPLATES = [
    "Tell {who} that {body}",
    "Let {who} know that {body}",
    "Text {who} on ChatApp that {body}",
    "Message {who} that {body}",
]
SENT_ANSWERS = [
    "I sent your message to {name}.",
    "Done. Your message was sent to {name}.",
    "Message sent to {name}.",
]


def _who(rng: random.Random, contact: dict) -> str:
    """How the user names the contact in the instruction; also the search query."""
    if contact["contactType"] == "GROUP":
        return contact["contactDisplayName"]
    return rng.choice([contact["first"], contact["contactDisplayName"]])


def _pick_individual(rng: random.Random) -> dict:
    if rng.random() < 0.3:
        id_, name, email = rng.choice(UPSTREAM_RECIPIENTS)
    else:
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        name = f"{first} {last}"
        id_ = str(rng.randint(8, 999))
        email = rng.choice([f"{first}.{last}", f"{first}{last[0]}", f"{first[0]}{last}"]).lower() + "@example.com"
    return {
        "first": name.split()[0],
        "last": name.split()[1],
        "contactDisplayName": name,
        "contactType": "INDIVIDUAL",
        "endpointValue": id_,
        "endpointDisplayName": email,
    }


def _pick_group(rng: random.Random) -> dict:
    if rng.random() < 0.3:
        id_, name = rng.choice(UPSTREAM_GROUPS)
    else:
        name, id_ = rng.choice(GROUP_NAMES), f"g{rng.randint(3, 99)}"
    return {"contactDisplayName": name, "contactType": "GROUP", "endpointValue": id_, "endpointDisplayName": name}


def _search_result(contact: dict) -> str:
    keys = ("contactDisplayName", "contactType", "endpointValue", "endpointDisplayName")
    return pc.to_json([{k: contact[k] for k in keys}])


def _fill_time(rng: random.Random, text: str) -> str:
    return text.replace("{time}", rng.choice(TIMES)[0]) if "{time}" in text else text


def _message(rng: random.Random, who: str, clause: bool = False) -> tuple[str, str]:
    """(instruction, messageBody) for sending a message to `who`.

    `clause`: the instruction will be joined with another one, so skip
    templates phrased as a question.
    """
    if rng.random() < 0.5:
        body = _fill_time(rng, rng.choice(STATEMENTS))
        return rng.choice(THAT_SEND_TEMPLATES).format(who=who, body=body), body
    body = _fill_time(rng, rng.choice(STATEMENTS + QUESTIONS))
    if body[0].islower():
        body = body[0].upper() + body[1:]
    templates = [t for t in QUOTED_SEND_TEMPLATES if not (clause and t.startswith("Can "))]
    return rng.choice(templates).format(who=who, body=body), body


def _search_call(query: str, contact: dict) -> dict:
    return {"name": "searchContacts", "arguments": {"query": query, "contactType": contact["contactType"]}}


CALL_TEMPLATES = [
    "Call {who}", "Call {who} on ChatApp", "Start a voice call with {who}", "Give {who} a call",
    "Phone {who} using ChatApp", "Can you call {who} for me?", "Ring {who} on ChatApp",
]
SEARCH_TEMPLATES = [
    "Find {who} in my ChatApp contacts", "Search ChatApp for {who}", "Look up {who} on ChatApp",
    "Is {who} in my ChatApp contacts?",
]
EVENT_TITLES = [
    "Team Sync", "Dentist Appointment", "Project Review", "Lunch with Mom", "Yoga Class",
    "Budget Meeting", "Movie Night", "Car Service", "Study Session", "Birthday Party",
]
EVENT_TEMPLATES = [
    'Schedule "{title}" {day} at {time}',
    "Put {title} on my calendar {day} at {time}",
    "Create a calendar event called {title} {day} at {time}",
    "Add {title} to my calendar {day} at {time}",
]
PLACES = [
    "Blue Bottle Coffee", "Gangnam Station", "Central Park", "Seoul Forest", "Union Station",
    "Golden Gate Park", "Lotte World Tower", "Shake Shack", "City Hall", "Hongdae",
    "Starbucks Reserve Roastery", "Times Square", "Namsan Tower", "Bukchon Hanok Village",
]
MAP_TEMPLATES = ["Show {place} on the map", "Find {place} on the map", "Pull up {place} in maps"]
EMAIL_SUBJECTS = [
    "Quarterly report", "Trip itinerary", "Meeting notes", "Invoice", "Party invitation",
    "Project update", "Interview schedule", "Lunch plans",
]
EMAIL_BODIES = [
    "Please see the attached file.", "Let me know what you think.", "Can we talk about this tomorrow?",
    "Thanks for your help!", "Here are the details we discussed.",
]
SAVE_TEMPLATES = [
    "Save {who} from ChatApp to my phone contacts",
    "Add {who} from ChatApp as a new contact",
    "Look up {who} in ChatApp and create a contact for them",
]
FLASHLIGHT = [("turn on the flashlight", "turn_on_flashlight"), ("turn off the flashlight", "turn_off_flashlight")]
MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _lower_first(text: str) -> str:
    return text[0].lower() + text[1:]


def _event(rng: random.Random, now: datetime) -> tuple[str, dict]:
    """(instruction part, create_calendar_event call) with a date relative to `now`."""
    offset = rng.choice([0, 1, 1, 2, rng.randint(3, 60)])
    day = {0: "today", 1: "tomorrow", 2: "the day after tomorrow"}.get(offset)
    date = (now + timedelta(days=offset)).date()
    if day is None:
        day = f"on {MONTHS[date.month - 1]} {date.day}"
    spoken, hour, minute = rng.choice(TIMES)
    title = rng.choice(EVENT_TITLES)
    when = datetime(date.year, date.month, date.day, hour, minute)
    text = rng.choice(EVENT_TEMPLATES).format(title=title, day=day, time=spoken)
    return text, {"name": "create_calendar_event", "arguments": {"title": title, "datetime": when.strftime("%Y-%m-%dT%H:%M:%S")}}


def _send_message(rng: random.Random, now: datetime, group: bool) -> tuple[str, list]:
    contact = _pick_group(rng) if group else _pick_individual(rng)
    who = _who(rng, contact)
    instruction, body = _message(rng, f"the {who} group" if group else who)
    send = {"name": "sendMessage", "arguments": {"endpointValue": contact["endpointValue"], "messageBody": body}}
    name = contact["contactDisplayName"]
    return instruction, [
        ([_search_call(who, contact)], _search_result(contact)),
        ([send], pc.to_json(f"Message sent to: {name}.")),
        (rng.choice(SENT_ANSWERS).format(name=name), None),
    ]


def _make_call(rng: random.Random, now: datetime) -> tuple[str, list]:
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    call = {"name": "makeCall", "arguments": {"endpointValue": contact["endpointValue"]}}
    return rng.choice(CALL_TEMPLATES).format(who=who), [
        ([_search_call(who, contact)], _search_result(contact)),
        ([call], None),  # PendingIntent: the agent turn ends here.
    ]


def _search_contact(rng: random.Random, now: datetime) -> tuple[str, list]:
    if rng.random() < 0.3:
        contact = _pick_group(rng)
        who = contact["contactDisplayName"]
        instruction = rng.choice(SEARCH_TEMPLATES).format(who=f"the {who} group")
        answer = f"I found the group {who} on ChatApp."
    else:
        contact = _pick_individual(rng)
        who = _who(rng, contact)
        instruction = rng.choice(SEARCH_TEMPLATES).format(who=who)
        answer = f"I found {contact['contactDisplayName']} ({contact['endpointDisplayName']}) on ChatApp."
    return instruction, [
        ([_search_call(who, contact)], _search_result(contact)),
        (answer, None),
    ]


def _cross_email(rng: random.Random, now: datetime) -> tuple[str, list]:
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    subject = rng.choice(EMAIL_SUBJECTS)
    args = {"to": contact["endpointDisplayName"], "subject": subject}
    if rng.random() < 0.5:
        instruction = f'Find {who} in ChatApp and email them about "{subject}"'
    else:
        args["body"] = rng.choice(EMAIL_BODIES)
        instruction = f'Look up {who} on ChatApp and send them an email with the subject "{subject}" saying "{args["body"]}"'
    return instruction, [
        ([_search_call(who, contact)], _search_result(contact)),
        ([{"name": "send_email", "arguments": args}], None),
    ]


def _cross_save_contact(rng: random.Random, now: datetime) -> tuple[str, list]:
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    args = {"first_name": contact["first"], "last_name": contact["last"], "email": contact["endpointDisplayName"]}
    return rng.choice(SAVE_TEMPLATES).format(who=who), [
        ([_search_call(who, contact)], _search_result(contact)),
        ([{"name": "create_contact", "arguments": args}], None),
    ]


def _message_with(rng: random.Random, other_text: str, other_call: dict) -> tuple[str, list]:
    """Send a message plus one call that doesn't need the search result.

    The independent call goes with sendMessage in the second turn: if it ran
    first and returned a PendingIntent, the agent turn would end before the
    message is sent.
    """
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    message, body = _message(rng, who, clause=True)
    if rng.random() < 0.5:
        instruction = f"{other_text} and {_lower_first(message)}"
    else:
        instruction = f"{message}, and {_lower_first(other_text)}"
    send = {"name": "sendMessage", "arguments": {"endpointValue": contact["endpointValue"], "messageBody": body}}
    return instruction, [
        ([_search_call(who, contact)], _search_result(contact)),
        ([send, other_call], None),
    ]


def _cross_message_calendar(rng: random.Random, now: datetime) -> tuple[str, list]:
    return _message_with(rng, *_event(rng, now))


def _cross_message_map(rng: random.Random, now: datetime) -> tuple[str, list]:
    place = rng.choice(PLACES)
    text = rng.choice(MAP_TEMPLATES).format(place=place)
    return _message_with(rng, text, {"name": "show_map", "arguments": {"query": place}})


def _cross_call_flashlight(rng: random.Random, now: datetime) -> tuple[str, list]:
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    light_text, light_fn = rng.choice(FLASHLIGHT)
    call_text = rng.choice(CALL_TEMPLATES).format(who=who).removesuffix(" for me?")
    if rng.random() < 0.5:
        instruction = f"{light_text[0].upper()}{light_text[1:]} and {_lower_first(call_text)}"
    else:
        instruction = f"{call_text} and {light_text}"
    calls = [
        {"name": "makeCall", "arguments": {"endpointValue": contact["endpointValue"]}},
        {"name": light_fn, "arguments": {}},
    ]
    return instruction, [
        ([_search_call(who, contact)], _search_result(contact)),
        (calls, None),
    ]


# kind -> (number of scenarios, generator). A scenario gives 2 or 3 rows.
SCENARIO_KINDS = {
    "send_message": (90, lambda rng, now: _send_message(rng, now, group=False)),
    "send_group_message": (30, lambda rng, now: _send_message(rng, now, group=True)),
    "make_call": (110, _make_call),
    "search_contact": (40, _search_contact),
    "cross_email": (50, _cross_email),
    "cross_save_contact": (40, _cross_save_contact),
    "cross_message_calendar": (40, _cross_message_calendar),
    "cross_message_map": (30, _cross_message_map),
    "cross_call_flashlight": (25, _cross_call_flashlight),
}
DEMO_TEST_FRACTION = 0.1


def call_counts(rows: list[dict]) -> dict[str, int]:
    """Tool calls per function name over all rows, most common first."""
    counts: dict[str, int] = {}
    for row in rows:
        for call in row["tool_calls"]:
            counts[call["name"]] = counts.get(call["name"], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def _random_now(rng: random.Random) -> datetime:
    start = datetime(2025, 1, 1)
    return start + timedelta(seconds=rng.randrange(int(timedelta(days=730).total_seconds())))


def _rows_for(scenario_id: str, kind: str, now: datetime, instruction: str, turns: list, tools: list) -> list[dict]:
    rows = []
    messages = [{"role": "user", "content": instruction}]
    for step, (model_turn, result) in enumerate(turns):
        calls = model_turn if isinstance(model_turn, list) else []
        text = model_turn if isinstance(model_turn, str) else ""
        rows.append(
            {
                "id": f"{scenario_id}-{step}",
                "scenario": scenario_id,
                "kind": kind,
                "step": step,
                "now": now.strftime("%Y-%m-%dT%H:%M:%S"),
                "messages": [dict(m) for m in messages],
                "prompt": pc.render_prompt(messages, now=now, tools=tools),
                "completion": pc.render_tool_calls(calls, text) + pc.END_OF_TURN,
                "tool_calls": calls,
            }
        )
        if result is not None:
            messages = messages + [
                {"role": "assistant", "content": "", "tool_calls": calls},
                {"role": "tool", "content": result},
            ]
    return rows


def generate(seed: int, tools: list[dict] | None = None) -> dict[str, list[dict]]:
    """Synthetic rows split into {"train", "demo_test"}; same seed, same rows.

    Instructions are unique. DEMO_TEST_FRACTION of each kind's scenarios (all
    their rows) go to the demo test set.
    """
    if tools is None:
        tools = pc.load_tools()
    rng = random.Random(seed)
    out = {"train": [], "demo_test": []}
    seen = set()
    n = 0
    for kind, (count, make) in SCENARIO_KINDS.items():
        held_out = set(rng.sample(range(count), round(count * DEMO_TEST_FRACTION)))
        for i in range(count):
            while True:
                now = _random_now(rng)
                instruction, turns = make(rng, now)
                if instruction not in seen:
                    break
            seen.add(instruction)
            split = "demo_test" if i in held_out else "train"
            for row in _rows_for(f"synthetic-{n:04d}", kind, now, instruction, turns, tools):
                out[split].append({"split": split, **row})
            n += 1
    return out
