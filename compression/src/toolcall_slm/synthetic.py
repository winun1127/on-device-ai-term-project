"""Template-based demo test set for the CalendarApp/TodoApp/ChatApp prompt contract.

A scenario is one user instruction and the conversation the agent has about
it. Each model turn of a scenario becomes one row, like a Mobile Actions row:
{id, split, now, messages, prompt, completion, tool_calls} plus `scenario`,
`kind`, `category` and `step`. `messages` is the history before the model turn
and `tool_calls` the ground truth for that turn ([] for a plain text answer).
`category` is one of:
- single:     the instruction needs one call (create, list, search);
- multi_turn: a list/search call, then a call with an ID from its result;
- cross_app:  the instruction uses two or three apps.

The flow follows the apps and the agent:
- list_calendar_events / list_tasks return the JSON of a list of
  {event_id, title, datetime} / {task_id, title, due_date}, the format of the
  golden cases update_calendar_event_after_list / complete_task_after_list.
- searchContacts returns a list of ContactSearchResult objects; sendMessage
  returns "Message sent to: <name>."
- create/update/delete/complete and makeCall return a PendingIntent, which
  ends the agent turn, so no model turn follows them.
- Calls that don't need a previous result are made together with the final
  dependent call, so a PendingIntent never cuts the flow short.

Instructions never leave it open whether a calendar event or a task is meant
(GLOSSARY: an event has a time; a task has only a due date).
"""

import random
from datetime import date, datetime, timedelta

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
]
LAST_NAMES = [
    "Smith", "Johnson", "Brown", "Wilson", "Davis", "Miller", "Kim", "Lee", "Park", "Choi",
    "Garcia", "Martinez", "Nguyen", "Chen", "Patel", "Taylor", "Anderson", "Thomas", "Moore", "Clark",
]
GROUP_NAMES = ["Book Club", "Soccer Team", "Project Alpha", "Roommates", "Study Group", "Hiking Crew"]
TIMES = [  # (spoken, hour, minute)
    ("9 AM", 9, 0), ("10:30 AM", 10, 30), ("noon", 12, 0), ("1 PM", 13, 0), ("2 PM", 14, 0),
    ("2:30 PM", 14, 30), ("3 PM", 15, 0), ("4 PM", 16, 0), ("5:30 PM", 17, 30), ("7:30 PM", 19, 30),
]
# First-person statements: usable both quoted and after "that".
STATEMENTS = [
    "I'm running late", "I'll be there in 10 minutes", "I'm on my way", "I just landed",
    "I'll call you after the meeting", "I'm stuck in traffic", "I finished the report",
    "I'll bring the snacks", "I can't make it today", "the meeting moved to {time}",
    "dinner is at {time}", "I'll pick you up at {time}", "the package arrived",
]
# Questions and other bodies: only quoted or after a colon.
QUESTIONS = [
    "Are you free for lunch?", "Can you call me back?", "Did you get my email?",
    "Want to grab coffee at {time}?", "Where should we meet?", "Happy birthday!",
    "Thanks for your help today!",
]
QUOTED_SEND_TEMPLATES = [
    'Text {who} "{body}"',
    'Send a message to {who} saying "{body}"',
    "Send {who} a message on ChatApp: {body}",
    "Message {who}: {body}",
    'On ChatApp, tell {who} "{body}"',
    'Can you send "{body}" to {who}?',
]
THAT_SEND_TEMPLATES = ["Tell {who} that {body}", "Let {who} know that {body}", "Text {who} on ChatApp that {body}"]
SENT_ANSWERS = ["I sent your message to {name}.", "Done. Your message was sent to {name}.", "Message sent to {name}."]
CALL_TEMPLATES = ["Call {who}", "Call {who} on ChatApp", "Start a voice call with {who}", "Give {who} a call"]
SEARCH_TEMPLATES = [
    "Find {who} in my ChatApp contacts", "Search ChatApp for {who}", "Look up {who} on ChatApp",
    "Is {who} in my ChatApp contacts?",
]

# Calendar events: (title, how the user refers to it). The first two are the golden case events.
EVENTS = [
    ("Meeting with Mina", "my meeting with Mina"), ("Dentist", "my dentist appointment"),
    ("Team Sync", "the team sync"), ("Project Review", "the project review"),
    ("Lunch with Mom", "lunch with Mom"), ("Yoga Class", "my yoga class"),
    ("Budget Meeting", "the budget meeting"), ("Car Service", "the car service appointment"),
    ("Study Session", "the study session"), ("Haircut", "my haircut"), ("Piano Lesson", "my piano lesson"),
]
NEW_EVENT_TITLES = ["Design Review", "Weekly Planning", "Coffee with Jiho", "Client Call", "Gym Session"]
EVENT_TEMPLATES = [
    'Schedule "{title}" {day} at {time}',
    "Put {title} on my calendar {day} at {time}",
    "Create a calendar event called {title} {day} at {time}",
    "Add {title} to my calendar {day} at {time}",
]
MOVE_EVENT_TEMPLATES = ["Push {ref} {day} to {time}", "Move {ref} {day} to {time}", "Reschedule {ref} {day} to {time}"]
RENAME_EVENT_TEMPLATES = ['Rename {ref} {day} to "{new}"', 'Change the title of {ref} {day} to "{new}"']
DELETE_EVENT_TEMPLATES = ["Cancel {ref} {day}", "Delete {ref} {day} from my calendar", "Remove {ref} {day} from my calendar"]
LIST_EVENT_TEMPLATES = ["What's on my calendar {day}?", "Do I have anything scheduled {day}?", "What events do I have {day}?"]

# To-do tasks: (title, gerund, "done" statement). The first three are the golden case tasks.
TASKS = [
    ("Buy milk", "buying milk", "I bought the milk"),
    ("Pay rent", "paying the rent", "I paid the rent"),
    ("Call the plumber", "calling the plumber", "I called the plumber"),
    ("Renew passport", "renewing my passport", "I renewed my passport"),
    ("Return library books", "returning the library books", "I returned the library books"),
    ("Water the plants", "watering the plants", "I watered the plants"),
    ("Submit expense report", "submitting the expense report", "I submitted the expense report"),
    ("Pick up dry cleaning", "picking up the dry cleaning", "I picked up the dry cleaning"),
    ("Book flight tickets", "booking the flight tickets", "I booked the flight tickets"),
    ("Take out the trash", "taking out the trash", "I took out the trash"),
]
NEW_TASK_TITLES = ["Buy snacks", "Print boarding pass", "Send thank-you cards", "Fix the bike", "Order a cake"]
CREATE_TASK_TEMPLATES = [
    'Add "{title}" to my to-do list',
    'Add a task "{title}" due {due}',
    'Put "{title}" on my to-do list for {due}',
    "Add {title} to my to-do list, due {due}",
]
MOVE_TASK_TEMPLATES = ["Move {gerund} to {due}", "Change the due date for {gerund} to {due}", "Push {gerund} on my to-do list to {due}"]
RENAME_TASK_TEMPLATES = ['Rename the task "{title}" to "{new}"', 'Change my to-do "{title}" to "{new}"']
COMPLETE_TASK_TEMPLATES = ["{done}.", "{done}, check it off my to-do list.", "Mark {gerund} as done", "Check off {gerund} on my to-do list"]
DELETE_TASK_TEMPLATES = ["Remove {gerund} from my to-do list", "Drop {gerund} from my to-do list", "Delete the task for {gerund}"]
LIST_TASK_TEMPLATES = ["What's on my to-do list?", "Show me my tasks", "What do I still need to do?", "List my open to-do items"]
MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
STAMP = "%Y-%m-%dT%H:%M:%S"


def _lower_first(text: str) -> str:
    return text[0].lower() + text[1:]


def _upper_first(text: str) -> str:
    return text[0].upper() + text[1:]


def _hex_id(rng: random.Random, used: set) -> str:
    while True:
        value = f"{rng.getrandbits(32):08x}"
        if value not in used:
            used.add(value)
            return value


def _day(rng: random.Random, now: datetime, far: bool = True) -> tuple[date, str]:
    """(date, spoken date) relative to `now`: "today", "tomorrow", ... or "December 5"."""
    offset = rng.choice([0, 1, 1, 2] + ([rng.randint(3, 30)] if far else []))
    d = (now + timedelta(days=offset)).date()
    return d, {0: "today", 1: "tomorrow", 2: "the day after tomorrow"}.get(offset, f"{MONTHS[d.month - 1]} {d.day}")


def _on(spoken: str) -> str:
    """The spoken date as an adverb: "tomorrow", "on December 5"."""
    return spoken if spoken in ("today", "tomorrow", "the day after tomorrow") else f"on {spoken}"


def _at(d: date, hour: int, minute: int) -> str:
    return datetime(d.year, d.month, d.day, hour, minute).strftime(STAMP)


# --- Tool results -------------------------------------------------------------------------


def _events_on(rng: random.Random, d: date, target: tuple | None = None) -> list[dict]:
    """2-4 events on day `d` with distinct titles and times, sorted by time; `target` among them."""
    pool = [e for e in EVENTS if e != target]
    picked = rng.sample(pool, rng.randint(1, 3)) + ([target] if target else [rng.choice(pool)])
    times = rng.sample(TIMES, len(picked))
    used: set = set()
    events = [
        {"event_id": _hex_id(rng, used), "title": title, "datetime": _at(d, h, m), "_spoken": spoken, "_ref": ref}
        for (title, ref), (spoken, h, m) in zip(picked, times)
    ]
    return sorted(events, key=lambda e: e["datetime"])


def _public(items: list[dict]) -> list[dict]:
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]


def _open_tasks(rng: random.Random, now: datetime, target: tuple, exclusive_due: date | None = None) -> list[dict]:
    """3-5 open tasks with mixed due dates (at least one without); `target` among them.

    `exclusive_due`: the target is due that day and no other task is.
    """
    picked = rng.sample([t for t in TASKS if t != target], rng.randint(2, 4)) + [target]
    rng.shuffle(picked)
    used: set = set()
    tasks = []
    for i, (title, gerund, done) in enumerate(picked):
        if (title, gerund, done) == target and exclusive_due is not None:
            due = exclusive_due
        elif i == 0 or rng.random() < 0.3:
            due = None
        else:
            due = (now + timedelta(days=rng.randint(-1, 10))).date()
            if due == exclusive_due:
                due += timedelta(days=1)
        tasks.append(
            {"task_id": _hex_id(rng, used), "title": title, "due_date": due and due.isoformat(), "_gerund": gerund, "_done": done}
        )
    if all(t["due_date"] is not None for t in tasks if t["title"] != target[0]):
        next(t for t in tasks if t["title"] != target[0])["due_date"] = None
    return tasks


def _find(items: list[dict], title: str) -> dict:
    return next(item for item in items if item["title"] == title)


LIST_TASKS = {"name": "list_tasks", "arguments": {}}


def _list_events_call(d: date) -> dict:
    return {"name": "list_calendar_events", "arguments": {"date": d.isoformat()}}


# --- ChatApp ------------------------------------------------------------------------------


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
        email = f"{first}.{last}".lower() + "@example.com"
    return {
        "first": name.split()[0],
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


def _search_call(query: str, contact: dict) -> dict:
    return {"name": "searchContacts", "arguments": {"query": query, "contactType": contact["contactType"]}}


def _message(rng: random.Random, who: str, clause: bool = False) -> tuple[str, str]:
    """(instruction, messageBody) for sending a message to `who`.

    `clause`: the instruction will be joined with another one, so skip
    templates phrased as a question or ending in a free-form body.
    """
    fill = lambda text: text.replace("{time}", rng.choice(TIMES)[0])  # noqa: E731
    if clause or rng.random() < 0.5:
        body = fill(rng.choice(STATEMENTS))
        if clause and rng.random() < 0.5:
            return f'text {who} "{_upper_first(body)}"', _upper_first(body)
        return rng.choice(THAT_SEND_TEMPLATES).format(who=who, body=body), body
    body = _upper_first(fill(rng.choice(STATEMENTS + QUESTIONS)))
    return rng.choice(QUOTED_SEND_TEMPLATES).format(who=who, body=body), body


def _send(contact: dict, body: str) -> dict:
    return {"name": "sendMessage", "arguments": {"endpointValue": contact["endpointValue"], "messageBody": body}}


def _make_call_call(contact: dict) -> dict:
    return {"name": "makeCall", "arguments": {"endpointValue": contact["endpointValue"]}}


# --- Scenarios ----------------------------------------------------------------------------
# Each returns (instruction, turns); a turn is (model turn, tool results or None).
# The model turn is a list of calls or a text answer; tool results are one string per call.


def _create_calendar_event(rng, now):
    title = rng.choice([e[0] for e in EVENTS] + NEW_EVENT_TITLES)
    d, spoken = _day(rng, now)
    t, h, m = rng.choice(TIMES)
    text = rng.choice(EVENT_TEMPLATES).format(title=title, day=_on(spoken), time=t)
    return text, [([{"name": "create_calendar_event", "arguments": {"title": title, "datetime": _at(d, h, m)}}], None)]


def _create_task_parts(rng, now):
    title = rng.choice([t[0] for t in TASKS] + NEW_TASK_TITLES)
    template = rng.choice(CREATE_TASK_TEMPLATES)
    args = {"title": title}
    if "{due}" in template:
        d, spoken = _day(rng, now)
        args["due_date"] = d.isoformat()
        template = template.replace("{due}", spoken)
    return template.format(title=title), {"name": "create_task", "arguments": args}


def _create_task(rng, now):
    text, call = _create_task_parts(rng, now)
    return text, [([call], None)]


def _list_calendar_events(rng, now):
    d, spoken = _day(rng, now)
    events = _events_on(rng, d)
    items = [f"{e['title']} at {e['_spoken']}" for e in events]
    listing = items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" and {items[-1]}"
    n = len(events)
    answer = f"You have {n} event{'s' if n > 1 else ''} {_on(spoken)}: {listing}."
    text = rng.choice(LIST_EVENT_TEMPLATES).format(day=_on(spoken))
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), (answer, None)]


def _list_tasks(rng, now):
    tasks = _open_tasks(rng, now, rng.choice(TASKS))
    answer = f"You have {len(tasks)} open tasks: " + ", ".join(t["title"] for t in tasks) + "."
    return rng.choice(LIST_TASK_TEMPLATES), [([LIST_TASKS], [pc.to_json(_public(tasks))]), (answer, None)]


def _search_contact(rng, now):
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
    return instruction, [([_search_call(who, contact)], [_search_result(contact)]), (answer, None)]


def _event_target(rng, now):
    """(day, spoken day, events on that day, the event the user means)."""
    d, spoken = _day(rng, now)
    target = rng.choice(EVENTS)
    events = _events_on(rng, d, target)
    return d, spoken, events, _find(events, target[0])


def _update_event_parts(rng, now):
    d, spoken, events, event = _event_target(rng, now)
    if rng.random() < 0.7:
        t, h, m = rng.choice([x for x in TIMES if _at(d, x[1], x[2]) != event["datetime"]])
        text = rng.choice(MOVE_EVENT_TEMPLATES).format(ref=event["_ref"], day=_on(spoken), time=t)
        args = {"event_id": event["event_id"], "datetime": _at(d, h, m)}
    else:
        new = rng.choice(NEW_EVENT_TITLES)
        text = rng.choice(RENAME_EVENT_TEMPLATES).format(ref=event["_ref"], day=_on(spoken), new=new)
        args = {"event_id": event["event_id"], "title": new}
    return text, d, events, {"name": "update_calendar_event", "arguments": args}


def _update_calendar_event(rng, now):
    text, d, events, call = _update_event_parts(rng, now)
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), ([call], None)]


def _delete_event_parts(rng, now):
    d, spoken, events, event = _event_target(rng, now)
    text = rng.choice(DELETE_EVENT_TEMPLATES).format(ref=event["_ref"], day=_on(spoken))
    return text, d, events, {"name": "delete_calendar_event", "arguments": {"event_id": event["event_id"]}}


def _delete_calendar_event(rng, now):
    text, d, events, call = _delete_event_parts(rng, now)
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), ([call], None)]


def _task_target(rng, now):
    target = rng.choice(TASKS)
    tasks = _open_tasks(rng, now, target)
    return tasks, _find(tasks, target[0])


def _update_task(rng, now):
    tasks, task = _task_target(rng, now)
    if rng.random() < 0.7:
        while True:
            d, spoken = _day(rng, now)
            if d.isoformat() != task["due_date"]:
                break
        text = rng.choice(MOVE_TASK_TEMPLATES).format(gerund=task["_gerund"], due=spoken)
        args = {"task_id": task["task_id"], "due_date": d.isoformat()}
    else:
        new = rng.choice(NEW_TASK_TITLES)
        text = rng.choice(RENAME_TASK_TEMPLATES).format(title=task["title"], new=new)
        args = {"task_id": task["task_id"], "title": new}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([{"name": "update_task", "arguments": args}], None)]


def _complete_task(rng, now):
    tasks, task = _task_target(rng, now)
    text = rng.choice(COMPLETE_TASK_TEMPLATES).format(gerund=task["_gerund"], done=task["_done"])
    call = {"name": "complete_task", "arguments": {"task_id": task["task_id"]}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _delete_task(rng, now):
    tasks, task = _task_target(rng, now)
    text = rng.choice(DELETE_TASK_TEMPLATES).format(gerund=task["_gerund"])
    call = {"name": "delete_task", "arguments": {"task_id": task["task_id"]}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _send_message(rng, now):
    contact = _pick_group(rng) if rng.random() < 0.25 else _pick_individual(rng)
    who = _who(rng, contact)
    instruction, body = _message(rng, f"the {who} group" if contact["contactType"] == "GROUP" else who)
    name = contact["contactDisplayName"]
    return instruction, [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_send(contact, body)], [pc.to_json(f"Message sent to: {name}.")]),
        (rng.choice(SENT_ANSWERS).format(name=name), None),
    ]


def _make_call(rng, now):
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    return rng.choice(CALL_TEMPLATES).format(who=who), [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_make_call_call(contact)], None),  # PendingIntent: the agent turn ends here.
    ]


def _join(rng, first: str, second: str) -> str:
    """Two instructions as one sentence, in random order."""
    a, b = (first, second) if rng.random() < 0.5 else (second, first)
    return f"{_upper_first(a)} and {_lower_first(b)}"


def _cross_task_to_event(rng, now):
    """Read the to-do list, then put one of the tasks on the calendar."""
    target = rng.choice(TASKS)
    t, h, m = rng.choice(TIMES)
    if rng.random() < 0.5:
        d, spoken = _day(rng, now, far=False)
        tasks = _open_tasks(rng, now, target, exclusive_due=d)
        text = f"Check my to-do list and put the task due {spoken} on my calendar {_on(spoken)} at {t}"
    else:
        d, spoken = _day(rng, now)
        tasks = _open_tasks(rng, now, target)
        text = f"Find {target[1]} on my to-do list and block {t} {_on(spoken)} for it on my calendar"
    call = {"name": "create_calendar_event", "arguments": {"title": target[0], "datetime": _at(d, h, m)}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _cross_message_and_task(rng, now):
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    message, body = _message(rng, who, clause=True)
    task_text, task_call = _create_task_parts(rng, now)
    return _join(rng, message, task_text), [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_send(contact, body), task_call], None),
    ]


def _cross_event_and_message(rng, now, parts) -> tuple[str, list]:
    """Change an event and message someone: list + search, then both actions."""
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    event_text, d, events, event_call = parts(rng, now)
    message, body = _message(rng, who, clause=True)
    search = _search_call(who, contact)
    return _join(rng, event_text, message), [
        ([_list_events_call(d), search], [pc.to_json(_public(events)), _search_result(contact)]),
        ([event_call, _send(contact, body)], None),
    ]


def _cross_reschedule_and_message(rng, now):
    return _cross_event_and_message(rng, now, _update_event_parts)


def _cross_cancel_and_call(rng, now):
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    event_text, d, events, event_call = _delete_event_parts(rng, now)
    call_text = rng.choice(CALL_TEMPLATES).format(who=who)
    return _join(rng, event_text, call_text), [
        ([_list_events_call(d), _search_call(who, contact)], [pc.to_json(_public(events)), _search_result(contact)]),
        ([event_call, _make_call_call(contact)], None),
    ]


def _cross_complete_and_message(rng, now):
    contact = _pick_individual(rng)
    who = _who(rng, contact)
    tasks, task = _task_target(rng, now)
    message, body = _message(rng, who, clause=True)
    task_call = {"name": "complete_task", "arguments": {"task_id": task["task_id"]}}
    return _join(rng, f"mark {task['_gerund']} as done", message), [
        ([LIST_TASKS, _search_call(who, contact)], [pc.to_json(_public(tasks)), _search_result(contact)]),
        ([task_call, _send(contact, body)], None),
    ]


def _cross_event_and_task(rng, now):
    """A calendar event and a task in one instruction: both in one turn."""
    event_text, event_turns = _create_calendar_event(rng, now)
    task_text, task_call = _create_task_parts(rng, now)
    return _join(rng, event_text, task_text), [(event_turns[0][0] + [task_call], None)]


# kind -> (category, number of scenarios, generator).
SCENARIO_KINDS = {
    "create_calendar_event": ("single", 5, _create_calendar_event),
    "create_task": ("single", 5, _create_task),
    "list_calendar_events": ("single", 3, _list_calendar_events),
    "list_tasks": ("single", 3, _list_tasks),
    "search_contact": ("single", 3, _search_contact),
    "update_calendar_event": ("multi_turn", 4, _update_calendar_event),
    "delete_calendar_event": ("multi_turn", 4, _delete_calendar_event),
    "update_task": ("multi_turn", 4, _update_task),
    "complete_task": ("multi_turn", 4, _complete_task),
    "delete_task": ("multi_turn", 4, _delete_task),
    "send_message": ("multi_turn", 3, _send_message),
    "make_call": ("multi_turn", 3, _make_call),
    "cross_task_to_event": ("cross_app", 3, _cross_task_to_event),
    "cross_message_and_task": ("cross_app", 3, _cross_message_and_task),
    "cross_reschedule_and_message": ("cross_app", 3, _cross_reschedule_and_message),
    "cross_cancel_and_call": ("cross_app", 2, _cross_cancel_and_call),
    "cross_complete_and_message": ("cross_app", 2, _cross_complete_and_message),
    "cross_event_and_task": ("cross_app", 3, _cross_event_and_task),
}


# The demo functions the final model was not trained on (ADR-0004): CalendarApp and TodoApp
# without create_calendar_event, which comes from Mobile Actions.
NEW_FUNCTIONS = {
    "list_calendar_events", "update_calendar_event", "delete_calendar_event",
    "create_task", "list_tasks", "update_task", "complete_task", "delete_task",
}
NO_CALL = "(no call)"  # rows_per_function key for rows that expect a plain text answer


def call_counts(rows: list[dict]) -> dict[str, int]:
    """Tool calls per function name over all rows, most common first."""
    counts: dict[str, int] = {}
    for row in rows:
        for call in row["tool_calls"]:
            counts[call["name"]] = counts.get(call["name"], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def counts(rows: list[dict]) -> dict:
    """Row and scenario counts per function, kind and category.

    A row counts once for each distinct function in its tool calls (like the eval harness's
    per_function); `rows_with_new_functions` counts rows that call any of NEW_FUNCTIONS.
    """
    def tally(keys) -> dict[str, int]:
        out: dict[str, int] = {}
        for key in keys:
            out[key] = out.get(key, 0) + 1
        return dict(sorted(out.items()))

    names = [sorted({c["name"] for c in r["tool_calls"]}) or [NO_CALL] for r in rows]
    scenarios = {r["scenario"]: r for r in rows}.values()
    return {
        "rows": len(rows),
        "scenarios": len(scenarios),
        "rows_with_new_functions": sum(bool(set(n) & NEW_FUNCTIONS) for n in names),
        "calls_per_function": call_counts(rows),
        "rows_per_function": tally(name for n in names for name in n),
        "rows_per_category": tally(r["category"] for r in rows),
        "scenarios_per_category": tally(r["category"] for r in scenarios),
        "rows_per_kind": tally(r["kind"] for r in rows),
        "scenarios_per_kind": tally(r["kind"] for r in scenarios),
    }


def _random_now(rng: random.Random) -> datetime:
    start = datetime(2025, 1, 1, 7)
    # Between 7 AM and 9 PM, so "today" still has the day ahead.
    return start + timedelta(days=rng.randrange(730), seconds=rng.randrange(14 * 3600))


def _rows_for(scenario_id: str, kind: str, category: str, now: datetime, instruction: str, turns: list, tools: list) -> list[dict]:
    rows = []
    messages = [{"role": "user", "content": instruction}]
    for step, (model_turn, results) in enumerate(turns):
        calls = model_turn if isinstance(model_turn, list) else []
        text = model_turn if isinstance(model_turn, str) else ""
        rows.append(
            {
                "id": f"{scenario_id}-{step}",
                "scenario": scenario_id,
                "kind": kind,
                "category": category,
                "step": step,
                "now": now.strftime(STAMP),
                "messages": [dict(m) for m in messages],
                "prompt": pc.render_prompt(messages, now=now, tools=tools),
                "completion": pc.render_tool_calls(calls, text) + pc.END_OF_TURN,
                "tool_calls": calls,
            }
        )
        if results is not None:
            messages = messages + [{"role": "assistant", "content": "", "tool_calls": calls}]
            messages += [{"role": "tool", "content": r} for r in results]
    return rows


def generate(seed: int, tools: list[dict] | None = None) -> list[dict]:
    """The demo test set rows; same seed, same rows. Instructions are unique."""
    if tools is None:
        tools = pc.load_tools()
    rng = random.Random(seed)
    rows: list[dict] = []
    seen = set()
    n = 0
    for kind, (category, count, make) in SCENARIO_KINDS.items():
        for _ in range(count):
            while True:
                now = _random_now(rng)
                instruction, turns = make(rng, now)
                if instruction not in seen:
                    break
            seen.add(instruction)
            for row in _rows_for(f"demo-{n:03d}", kind, category, now, instruction, turns, tools):
                rows.append({"split": "demo_test", **row})
            n += 1
    return rows
