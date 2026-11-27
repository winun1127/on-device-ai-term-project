"""Template-based training data and demo test set for the CalendarApp/TodoApp/ChatApp prompt contract.

A scenario is one user instruction and the conversation the agent has about
it. Each model turn of a scenario becomes one row:
{id, split, scenario, kind, category, step, now, messages, prompt, completion, tool_calls}.
`messages` is the history before the model turn and `tool_calls` the ground
truth for that turn ([] for a plain text answer). `prompt` + `completion` is the
Qwen3 chat template text of the conversation, ready for SFT. `category` is one of:
- single:     the instruction needs one call (create, list, search);
- multi_turn: a list/search call, then a call with an ID from its result;
- cross_app:  the instruction uses two or three apps.

The two splits (ADR-0005) share no instruction template and no name, title or
message body: every such list below is a {"train": [...], "demo_test": [...]}
dict, so the demo test set measures phrasings and values the model has not seen.
The golden case values and ChatApp's own contacts are test-only.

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
(GLOSSARY: an event has a time; a task has only a due date; an explicit
"calendar" or "to-do" in the instruction decides). The boundary_* kinds teach
exactly that rule.
"""

import random
from datetime import date, datetime, timedelta

from toolcall_slm import prompt_contract as pc

SPLITS = ("train", "demo_test")

# Upstream ChatApp RecipientsRepository (android/appfunctions 8340c0c): test-only.
UPSTREAM_RECIPIENTS = [
    ("1", "Alice Smith", "alice@example.com"),
    ("2", "Bob Johnson", "bob@example.com"),
    ("3", "Charlie Brown", "charlie@example.com"),
    ("4", "David Wilson", "david@example.com"),
    ("5", "Eve Davis", "eve@example.com"),
    ("6", "Frank Miller", "frank@example.com"),
]
UPSTREAM_GROUPS = [("g1", "Work Friends"), ("g2", "Family")]

FIRST_NAMES = {
    "train": [
        "Grace", "Henry", "Isabel", "Jack", "Karen", "Liam", "Mia", "Noah", "Olivia", "Paul", "Quinn",
        "Rachel", "Sam", "Tina", "Umar", "Victor", "Minjun", "Seoyeon", "Wendy", "Xavier", "Yuna", "Zoe",
    ],
    "demo_test": ["Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Jiho", "Hana", "Oscar", "Leah", "Nora", "Ivan"],
}
LAST_NAMES = {
    "train": [
        "Kim", "Lee", "Park", "Choi", "Garcia", "Martinez", "Nguyen", "Chen", "Patel", "Taylor",
        "Anderson", "Thomas", "Moore", "Clark",
    ],
    "demo_test": ["Smith", "Johnson", "Brown", "Wilson", "Davis", "Miller", "Jung", "Lopez", "Ortiz", "Reyes"],
}
GROUP_NAMES = {
    "train": ["Book Club", "Soccer Team", "Project Alpha", "Roommates", "Chess Club", "Hiking Crew"],
    "demo_test": ["Work Friends", "Family", "Study Group", "Running Club", "Climbing Buddies"],
}
TIMES = [  # (spoken, hour, minute)
    ("9 AM", 9, 0), ("10:30 AM", 10, 30), ("noon", 12, 0), ("1 PM", 13, 0), ("2 PM", 14, 0),
    ("2:30 PM", 14, 30), ("3 PM", 15, 0), ("4 PM", 16, 0), ("5:30 PM", 17, 30), ("7:30 PM", 19, 30),
]
# First-person statements: usable both quoted and after "that".
STATEMENTS = {
    "train": [
        "I'm running late", "I'll be there in 10 minutes", "I'm on my way", "I just landed",
        "I'll call you after the meeting", "I'm stuck in traffic", "I finished the report",
        "I'll bring the snacks", "the meeting moved to {time}", "dinner is at {time}",
    ],
    "demo_test": [
        "I can't make it today", "I'll pick you up at {time}", "the package arrived",
        "I left my keys at your place", "the train is delayed", "I'm almost home", "the store closes at {time}",
    ],
}
# Questions and other bodies: only quoted or after a colon.
QUESTIONS = {
    "train": ["Are you free for lunch?", "Can you call me back?", "Did you get my email?", "Want to grab coffee at {time}?", "Happy birthday!"],
    "demo_test": ["Where should we meet?", "Thanks for your help today!", "Do you need anything from the store?", "Can we talk tonight?"],
}
QUOTED_SEND_TEMPLATES = {
    "train": [
        'Text {who} "{body}"',
        'Send a message to {who} saying "{body}"',
        "Send {who} a message on ChatApp: {body}",
        "Message {who}: {body}",
        'On ChatApp, tell {who} "{body}"',
        'Can you send "{body}" to {who}?',
        'Write to {who} on ChatApp: "{body}"',
    ],
    "demo_test": [
        'Shoot {who} a message: "{body}"', "Drop {who} a line on ChatApp: {body}", 'Ping {who} with "{body}"',
        'Could you message {who} "{body}"?', 'Over ChatApp, say "{body}" to {who}',
    ],
}
THAT_SEND_TEMPLATES = {
    "train": [
        "Tell {who} that {body}", "Let {who} know that {body}", "Text {who} on ChatApp that {body}",
        "Message {who} that {body}", "Send {who} a note that {body}", "Remind {who} on ChatApp that {body}",
    ],
    "demo_test": [
        "Inform {who} that {body}", "Give {who} a heads-up that {body}", "Make sure {who} knows that {body}",
        "Pass along to {who} that {body}",
    ],
}
SENT_ANSWERS = ["I sent your message to {name}.", "Done. Your message was sent to {name}.", "Message sent to {name}."]
CALL_TEMPLATES = {
    "train": [
        "Call {who}", "Call {who} on ChatApp", "Start a voice call with {who}", "Give {who} a call",
        "Phone {who} on ChatApp", "Can you call {who}?",
    ],
    "demo_test": ["Ring {who}", "Get {who} on the phone", "Place a ChatApp call to {who}", "Dial {who} on ChatApp", "Hop on a call with {who}"],
}
SEARCH_TEMPLATES = {
    "train": [
        "Find {who} in my ChatApp contacts", "Search ChatApp for {who}", "Look up {who} on ChatApp",
        "Is {who} in my ChatApp contacts?", "Search my contacts for {who}", "Do I have {who} on ChatApp?",
    ],
    "demo_test": [
        "Check whether {who} is on ChatApp", "Pull up {who} in ChatApp", "Can you find {who} on ChatApp?",
        "Look for {who} in ChatApp", "See if {who} is in my ChatApp contacts",
    ],
}

# Calendar events: (title, how the user refers to it). The golden case events are test-only.
EVENTS = {
    "train": [
        ("Team Sync", "the team sync"), ("Project Review", "the project review"),
        ("Lunch with Mom", "lunch with Mom"), ("Yoga Class", "my yoga class"),
        ("Budget Meeting", "the budget meeting"), ("Car Service", "the car service appointment"),
        ("Study Session", "the study session"), ("Haircut", "my haircut"), ("Piano Lesson", "my piano lesson"),
        ("Board Meeting", "the board meeting"), ("Doctor Appointment", "my doctor appointment"),
        ("Dinner with Grandma", "dinner with Grandma"), ("Tennis Lesson", "my tennis lesson"),
        ("Job Interview", "the job interview"), ("Vet Appointment", "the vet appointment"),
        ("Parent-Teacher Conference", "the parent-teacher conference"),
    ],
    "demo_test": [
        ("Meeting with Mina", "my meeting with Mina"), ("Dentist", "my dentist appointment"),
        ("Guitar Lesson", "my guitar lesson"), ("Eye Exam", "my eye exam"), ("Sprint Planning", "the sprint planning"),
        ("Brunch with Dad", "brunch with Dad"), ("Quarterly Review", "the quarterly review"),
        ("Swim Practice", "swim practice"), ("Physical Therapy", "my physical therapy session"),
        ("Wedding Rehearsal", "the wedding rehearsal"),
    ],
}
NEW_EVENT_TITLES = {
    "train": ["Design Review", "Weekly Planning", "Client Call", "Gym Session", "Code Review", "All-Hands Meeting", "Coffee Chat"],
    "demo_test": ["Coffee with Jiho", "Product Demo", "Strategy Session", "Team Dinner", "Roadmap Review", "Lunch and Learn"],
}
# {day} is an adverb ("tomorrow", "on December 5").
EVENT_TEMPLATES = {
    "train": [
        'Schedule "{title}" {day} at {time}',
        "Put {title} on my calendar {day} at {time}",
        "Create a calendar event called {title} {day} at {time}",
        "Add {title} to my calendar {day} at {time}",
        'Book "{title}" on my calendar for {time} {day}',
        'Can you add a calendar event "{title}" {day} at {time}?',
        "Set up a calendar event for {title} at {time} {day}",
    ],
    "demo_test": [
        'I need "{title}" on my calendar {day} at {time}',
        "Block {time} {day} on my calendar for {title}",
        'Make a calendar entry "{title}" at {time} {day}',
        'Pencil "{title}" into my calendar {day} at {time}',
        "Get {title} on my calendar at {time} {day}",
    ],
}
MOVE_EVENT_TEMPLATES = {
    "train": [
        "Push {ref} {day} to {time}", "Move {ref} {day} to {time}", "Reschedule {ref} {day} to {time}",
        "Change {ref} {day} to {time}", "Can you move {ref} {day} to {time}?", "Shift {ref} {day} to {time}",
    ],
    "demo_test": [
        "Let's do {ref} {day} at {time} instead", "Bump {ref} {day} to {time}", "Could you push back {ref} {day} to {time}?",
        "Slide {ref} {day} to {time}", "I'd like {ref} {day} moved to {time}",
    ],
}
RENAME_EVENT_TEMPLATES = {
    "train": [
        'Rename {ref} {day} to "{new}"', 'Change the title of {ref} {day} to "{new}"', 'Retitle {ref} {day} as "{new}"',
        'Update the name of {ref} {day} to "{new}"', 'Can you rename {ref} {day} to "{new}"?', 'Give {ref} {day} the title "{new}"',
    ],
    "demo_test": [
        'Relabel {ref} {day} as "{new}"', 'Edit {ref} {day} so the title is "{new}"', 'Switch the title of {ref} {day} to "{new}"',
        'Make the title of {ref} {day} "{new}"', 'Put "{new}" as the title of {ref} {day}',
    ],
}
DELETE_EVENT_TEMPLATES = {
    "train": [
        "Cancel {ref} {day}", "Delete {ref} {day} from my calendar", "Remove {ref} {day} from my calendar",
        "Take {ref} {day} off my calendar", "Clear {ref} {day} from my calendar", "Can you cancel {ref} {day}?",
    ],
    "demo_test": [
        "Scrap {ref} {day}", "Strike {ref} {day} from my calendar", "Get rid of {ref} {day} on my calendar",
        "Wipe {ref} {day} off my calendar", "I'm not going to {ref} {day}, cancel it",
    ],
}
LIST_EVENT_TEMPLATES = {
    "train": [
        "What's on my calendar {day}?", "Do I have anything scheduled {day}?", "What events do I have {day}?",
        "Show me my calendar {day}", "What does my calendar look like {day}?", "List my calendar events {day}",
    ],
    "demo_test": [
        "Any appointments on my calendar {day}?", "Tell me what's on my calendar {day}", "Read me my calendar events {day}",
        "What have I got on my calendar {day}?", "Pull up my calendar events {day}",
    ],
}

# To-do tasks: (title, gerund, "done" statement). The golden case tasks are test-only.
TASKS = {
    "train": [
        ("Renew passport", "renewing my passport", "I renewed my passport"),
        ("Return library books", "returning the library books", "I returned the library books"),
        ("Water the plants", "watering the plants", "I watered the plants"),
        ("Submit expense report", "submitting the expense report", "I submitted the expense report"),
        ("Pick up dry cleaning", "picking up the dry cleaning", "I picked up the dry cleaning"),
        ("Book flight tickets", "booking the flight tickets", "I booked the flight tickets"),
        ("Take out the trash", "taking out the trash", "I took out the trash"),
        ("Clean the garage", "cleaning the garage", "I cleaned the garage"),
        ("Wash the car", "washing the car", "I washed the car"),
        ("Buy groceries", "buying groceries", "I bought the groceries"),
        ("Send the invoice", "sending the invoice", "I sent the invoice"),
        ("Change the air filter", "changing the air filter", "I changed the air filter"),
        ("Back up the laptop", "backing up the laptop", "I backed up the laptop"),
        ("Vacuum the living room", "vacuuming the living room", "I vacuumed the living room"),
    ],
    "demo_test": [
        ("Buy milk", "buying milk", "I bought the milk"),
        ("Pay rent", "paying the rent", "I paid the rent"),
        ("Call the plumber", "calling the plumber", "I called the plumber"),
        ("Mail the package", "mailing the package", "I mailed the package"),
        ("Pay the phone bill", "paying the phone bill", "I paid the phone bill"),
        ("Buy a birthday gift", "buying a birthday gift", "I bought the birthday gift"),
        ("Refill prescription", "refilling my prescription", "I refilled my prescription"),
        ("Renew car insurance", "renewing the car insurance", "I renewed the car insurance"),
        ("Repair the fence", "repairing the fence", "I repaired the fence"),
    ],
}
NEW_TASK_TITLES = {
    "train": ["Buy snacks", "Print boarding pass", "Send thank-you cards", "Fix the bike", "Order a cake", "Defrost the freezer", "Clean the fridge"],
    "demo_test": ["Recycle old batteries", "Update my resume", "Buy printer ink", "Charge the camera", "Sort the mail", "Book a dentist visit"],
}
# {due} is a spoken date ("tomorrow", "December 5"); templates without it make a task with no due date.
CREATE_TASK_TEMPLATES = {
    "train": [
        'Add "{title}" to my to-do list',
        'Add a task "{title}" due {due}',
        'Put "{title}" on my to-do list for {due}',
        "Add {title} to my to-do list, due {due}",
        'Create a task called "{title}"',
        "New to-do: {title}",
        'Add a to-do "{title}" for {due}',
    ],
    "demo_test": [
        'Put "{title}" on my task list',
        'I need a to-do for "{title}", due {due}',
        'Make a task "{title}" with a due date of {due}',
        'Stick "{title}" on my to-do list',
        'Create a to-do item "{title}" due {due}',
    ],
}
MOVE_TASK_TEMPLATES = {
    "train": [
        "Move {gerund} to {due}", "Change the due date for {gerund} to {due}", "Push {gerund} on my to-do list to {due}",
        "Make {gerund} due {due}", "Set the due date of {gerund} to {due}", "Move the deadline for {gerund} to {due}",
    ],
    "demo_test": [
        "Can {gerund} be due {due} instead?", "Bump the due date for {gerund} to {due}", "Update the due date for {gerund} to {due}",
        "Set {gerund} to be due {due}", "Have {gerund} due {due} instead",
    ],
}
RENAME_TASK_TEMPLATES = {
    "train": [
        'Rename the task "{title}" to "{new}"', 'Change my to-do "{title}" to "{new}"', 'Retitle the task "{title}" as "{new}"',
        'Update the to-do "{title}" so it says "{new}"', 'Can you rename my task "{title}" to "{new}"?',
        'Change the name of the task "{title}" to "{new}"',
    ],
    "demo_test": [
        'Edit the to-do "{title}" to read "{new}"', 'Relabel my task "{title}" as "{new}"', 'Switch the to-do "{title}" to "{new}"',
        'Make my to-do "{title}" say "{new}"', 'Replace the task name "{title}" with "{new}"',
    ],
}
COMPLETE_TASK_TEMPLATES = {
    "train": [
        "{done}.", "{done}, check it off my to-do list.", "Mark {gerund} as done", "Check off {gerund} on my to-do list",
        "Cross {gerund} off my to-do list", "Mark the task for {gerund} as complete", "{done}, mark it done.",
    ],
    "demo_test": [
        "Tick off {gerund} on my to-do list", "Finished {gerund}, please mark it complete", "{done} today, so check it off.",
        "Done with {gerund}, cross it off", "{done}, you can mark that task done.",
    ],
}
DELETE_TASK_TEMPLATES = {
    "train": [
        "Remove {gerund} from my to-do list", "Drop {gerund} from my to-do list", "Delete the task for {gerund}",
        "Take {gerund} off my to-do list", "Clear {gerund} from my to-do list", "Forget about {gerund}, delete it from my to-do list",
    ],
    "demo_test": [
        "Erase {gerund} from my to-do list", "Get rid of the task for {gerund}", "Scratch {gerund} off my to-do list",
        "Toss {gerund} off my to-do list", "I no longer need to worry about {gerund}, delete that task",
    ],
}
LIST_TASK_TEMPLATES = {
    "train": [
        "What's on my to-do list?", "Show me my tasks", "What do I still need to do?", "List my open to-do items",
        "Show my to-do list", "Which tasks are still open?",
    ],
    "demo_test": [
        "Read me my to-do list", "What tasks haven't I finished yet?", "Anything left on my to-do list?",
        "What's still on my task list?", "Give me a rundown of my to-do list",
    ],
}
# Read the to-do list, then put a task on the calendar: by its due date ({due}) or by name ({gerund}).
TASK_TO_EVENT_TEMPLATES = {
    "train": [
        "Check my to-do list and put the task due {due} on my calendar {day} at {time}",
        "Find {gerund} on my to-do list and block {time} {day} for it on my calendar",
        "Look at my to-do list and schedule the task due {due} for {time} {day}",
        "Take {gerund} from my to-do list and put it on my calendar {day} at {time}",
        "Go through my to-do list and add a calendar event at {time} {day} for the one due {due}",
        "Make time for {gerund} from my to-do list: put it on my calendar {day} at {time}",
    ],
    "demo_test": [
        "See which task is due {due} on my to-do list and book it on my calendar {day} at {time}",
        "Turn {gerund} from my to-do list into a calendar event {day} at {time}",
        "Schedule {gerund} from my to-do list on my calendar {day} at {time}",
        "Grab the task due {due} from my to-do list and put it on my calendar {day} at {time}",
        "Find the task due {due} on my to-do list and give it a calendar slot {day} at {time}",
    ],
}
# No "calendar" or "to-do" word: a time of day ({when} = "tomorrow at 3 PM") makes it a calendar
# event, a date alone ({when} = "by tomorrow") a task.
BOUNDARY_TEMPLATES = {
    "train": [
        'Add "{title}" {when}', 'Put down "{title}" {when}', 'Save "{title}" {when}', 'Note down "{title}" {when}',
        "Don't let me forget \"{title}\" {when}", 'Remind me about "{title}" {when}',
    ],
    "demo_test": [
        'Make a note of "{title}" {when}', 'Jot down "{title}" {when}', 'Log "{title}" {when}',
        'Keep track of "{title}" {when}', 'Write down "{title}" {when}',
    ],
}
EVENT_WHEN = ["{day} at {time}", "at {time} {day}"]
TASK_WHEN = ["for {due}", "by {due}", "due {due}"]

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
STAMP = "%Y-%m-%dT%H:%M:%S"


def _lower_first(text: str) -> str:
    if text.startswith(("I ", "I'")):
        return text
    return text[0].lower() + text[1:]


def _upper_first(text: str) -> str:
    return text[0].upper() + text[1:]


def _clause_templates(templates: list[str]) -> list[str]:
    """Templates that can be joined with another instruction: no question, no colon."""
    return [t for t in templates if not t.endswith("?") and ":" not in t]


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


def _event_titles(s: str) -> list[str]:
    return [e[0] for e in EVENTS[s]] + NEW_EVENT_TITLES[s]


def _task_titles(s: str) -> list[str]:
    return [t[0] for t in TASKS[s]] + NEW_TASK_TITLES[s]


# --- Tool results -------------------------------------------------------------------------


def _events_on(rng: random.Random, s: str, d: date, target: tuple | None = None) -> list[dict]:
    """2-4 events on day `d` with distinct titles and times, sorted by time; `target` among them."""
    pool = [e for e in EVENTS[s] if e != target]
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


def _open_tasks(rng: random.Random, s: str, now: datetime, target: tuple, exclusive_due: date | None = None) -> list[dict]:
    """3-5 open tasks with mixed due dates (at least one without); `target` among them.

    `exclusive_due`: the target is due that day and no other task is.
    """
    picked = rng.sample([t for t in TASKS[s] if t != target], rng.randint(2, 4)) + [target]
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


def _pick_individual(rng: random.Random, s: str) -> dict:
    if s == "demo_test" and rng.random() < 0.3:
        id_, name, email = rng.choice(UPSTREAM_RECIPIENTS)
    else:
        first, last = rng.choice(FIRST_NAMES[s]), rng.choice(LAST_NAMES[s])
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


def _pick_group(rng: random.Random, s: str) -> dict:
    name = rng.choice(GROUP_NAMES[s])
    id_ = dict((n, i) for i, n in UPSTREAM_GROUPS).get(name) or f"g{rng.randint(3, 99)}"
    return {"contactDisplayName": name, "contactType": "GROUP", "endpointValue": id_, "endpointDisplayName": name}


def _search_result(contact: dict) -> str:
    keys = ("contactDisplayName", "contactType", "endpointValue", "endpointDisplayName")
    return pc.to_json([{k: contact[k] for k in keys}])


def _search_call(query: str, contact: dict) -> dict:
    return {"name": "searchContacts", "arguments": {"query": query, "contactType": contact["contactType"]}}


def _message(rng: random.Random, s: str, who: str, clause: bool = False) -> tuple[str, str]:
    """(instruction, messageBody) for sending a message to `who`.

    `clause`: the instruction will be joined with another one, so skip
    templates phrased as a question or ending in a free-form body.
    """
    fill = lambda text: text.replace("{time}", rng.choice(TIMES)[0])  # noqa: E731
    if clause or rng.random() < 0.5:
        body = fill(rng.choice(STATEMENTS[s]))
        quoted = [t for t in QUOTED_SEND_TEMPLATES[s] if t.endswith('"')]
        if clause and rng.random() < 0.5:
            return rng.choice(quoted).format(who=who, body=_upper_first(body)), _upper_first(body)
        return rng.choice(THAT_SEND_TEMPLATES[s]).format(who=who, body=body), body
    body = _upper_first(fill(rng.choice(STATEMENTS[s] + QUESTIONS[s])))
    return rng.choice(QUOTED_SEND_TEMPLATES[s]).format(who=who, body=body), body


def _send(contact: dict, body: str) -> dict:
    return {"name": "sendMessage", "arguments": {"endpointValue": contact["endpointValue"], "messageBody": body}}


def _make_call_call(contact: dict) -> dict:
    return {"name": "makeCall", "arguments": {"endpointValue": contact["endpointValue"]}}


# --- Scenarios ----------------------------------------------------------------------------
# Each takes (rng, now, split) and returns (instruction, turns); a turn is (model turn, tool
# results or None). The model turn is a list of calls or a text answer; tool results are one
# string per call. `clause=True` parts pick templates that can be joined with another instruction.


def _event_call(rng, now, title: str, template: str) -> tuple[str, dict]:
    d, spoken = _day(rng, now)
    t, h, m = rng.choice(TIMES)
    text = template.format(title=title, day=_on(spoken), time=t)
    return text, {"name": "create_calendar_event", "arguments": {"title": title, "datetime": _at(d, h, m)}}


def _task_call(rng, now, title: str, template: str) -> tuple[str, dict]:
    args = {"title": title}
    if "{due}" in template:
        d, spoken = _day(rng, now)
        args["due_date"] = d.isoformat()
        template = template.replace("{due}", spoken)
    return template.format(title=title), {"name": "create_task", "arguments": args}


def _create_event_parts(rng, now, s, clause=False):
    templates = _clause_templates(EVENT_TEMPLATES[s]) if clause else EVENT_TEMPLATES[s]
    return _event_call(rng, now, rng.choice(_event_titles(s)), rng.choice(templates))


def _create_task_parts(rng, now, s, clause=False):
    templates = _clause_templates(CREATE_TASK_TEMPLATES[s]) if clause else CREATE_TASK_TEMPLATES[s]
    return _task_call(rng, now, rng.choice(_task_titles(s)), rng.choice(templates))


def _create_calendar_event(rng, now, s):
    text, call = _create_event_parts(rng, now, s)
    return text, [([call], None)]


def _create_task(rng, now, s):
    text, call = _create_task_parts(rng, now, s)
    return text, [([call], None)]


def _boundary_explicit(rng, now, s):
    """"calendar" or "to-do" in the instruction decides, against what the title sounds like."""
    if rng.random() < 0.5:
        templates = [t for t in EVENT_TEMPLATES[s] if "calendar" in t]
        text, call = _event_call(rng, now, rng.choice(_task_titles(s)), rng.choice(templates))
    else:
        templates = [t for t in CREATE_TASK_TEMPLATES[s] if "to-do" in t or "task" in t]
        text, call = _task_call(rng, now, rng.choice(_event_titles(s)), rng.choice(templates))
    return text, [([call], None)]


def _boundary_time(rng, now, s):
    """No app word: a time of day makes a calendar event, a date alone a task."""
    title = rng.choice(_event_titles(s) + _task_titles(s))
    template = rng.choice(BOUNDARY_TEMPLATES[s])
    d, spoken = _day(rng, now)
    if rng.random() < 0.5:
        t, h, m = rng.choice(TIMES)
        when = rng.choice(EVENT_WHEN).format(day=_on(spoken), time=t)
        call = {"name": "create_calendar_event", "arguments": {"title": title, "datetime": _at(d, h, m)}}
    else:
        when = rng.choice(TASK_WHEN).format(due=spoken)
        call = {"name": "create_task", "arguments": {"title": title, "due_date": d.isoformat()}}
    return template.format(title=title, when=when), [([call], None)]


def _list_calendar_events(rng, now, s):
    d, spoken = _day(rng, now)
    events = _events_on(rng, s, d)
    items = [f"{e['title']} at {e['_spoken']}" for e in events]
    listing = items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" and {items[-1]}"
    n = len(events)
    answer = f"You have {n} event{'s' if n > 1 else ''} {_on(spoken)}: {listing}."
    text = rng.choice(LIST_EVENT_TEMPLATES[s]).format(day=_on(spoken))
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), (answer, None)]


def _list_tasks(rng, now, s):
    tasks = _open_tasks(rng, s, now, rng.choice(TASKS[s]))
    answer = f"You have {len(tasks)} open tasks: " + ", ".join(t["title"] for t in tasks) + "."
    return rng.choice(LIST_TASK_TEMPLATES[s]), [([LIST_TASKS], [pc.to_json(_public(tasks))]), (answer, None)]


def _search_contact(rng, now, s):
    if rng.random() < 0.3:
        contact = _pick_group(rng, s)
        who = contact["contactDisplayName"]
        instruction = rng.choice(SEARCH_TEMPLATES[s]).format(who=f"the {who} group")
        answer = f"I found the group {who} on ChatApp."
    else:
        contact = _pick_individual(rng, s)
        who = _who(rng, contact)
        instruction = rng.choice(SEARCH_TEMPLATES[s]).format(who=who)
        answer = f"I found {contact['contactDisplayName']} ({contact['endpointDisplayName']}) on ChatApp."
    return instruction, [([_search_call(who, contact)], [_search_result(contact)]), (answer, None)]


def _event_target(rng, now, s):
    """(day, spoken day, events on that day, the event the user means)."""
    d, spoken = _day(rng, now)
    target = rng.choice(EVENTS[s])
    events = _events_on(rng, s, d, target)
    return d, spoken, events, _find(events, target[0])


def _update_event_parts(rng, now, s, clause=False):
    d, spoken, events, event = _event_target(rng, now, s)
    pick = (lambda ts: rng.choice(_clause_templates(ts))) if clause else rng.choice
    if rng.random() < 0.7:
        t, h, m = rng.choice([x for x in TIMES if _at(d, x[1], x[2]) != event["datetime"]])
        text = pick(MOVE_EVENT_TEMPLATES[s]).format(ref=event["_ref"], day=_on(spoken), time=t)
        args = {"event_id": event["event_id"], "datetime": _at(d, h, m)}
    else:
        new = rng.choice(NEW_EVENT_TITLES[s])
        text = pick(RENAME_EVENT_TEMPLATES[s]).format(ref=event["_ref"], day=_on(spoken), new=new)
        args = {"event_id": event["event_id"], "title": new}
    return text, d, events, {"name": "update_calendar_event", "arguments": args}


def _update_calendar_event(rng, now, s):
    text, d, events, call = _update_event_parts(rng, now, s)
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), ([call], None)]


def _delete_event_parts(rng, now, s, clause=False):
    d, spoken, events, event = _event_target(rng, now, s)
    templates = _clause_templates(DELETE_EVENT_TEMPLATES[s]) if clause else DELETE_EVENT_TEMPLATES[s]
    text = rng.choice(templates).format(ref=event["_ref"], day=_on(spoken))
    return text, d, events, {"name": "delete_calendar_event", "arguments": {"event_id": event["event_id"]}}


def _delete_calendar_event(rng, now, s):
    text, d, events, call = _delete_event_parts(rng, now, s)
    return text, [([_list_events_call(d)], [pc.to_json(_public(events))]), ([call], None)]


def _task_target(rng, now, s):
    target = rng.choice(TASKS[s])
    tasks = _open_tasks(rng, s, now, target)
    return tasks, _find(tasks, target[0])


def _update_task(rng, now, s):
    tasks, task = _task_target(rng, now, s)
    if rng.random() < 0.7:
        while True:
            d, spoken = _day(rng, now)
            if d.isoformat() != task["due_date"]:
                break
        text = rng.choice(MOVE_TASK_TEMPLATES[s]).format(gerund=task["_gerund"], due=spoken)
        args = {"task_id": task["task_id"], "due_date": d.isoformat()}
    else:
        new = rng.choice(NEW_TASK_TITLES[s])
        text = rng.choice(RENAME_TASK_TEMPLATES[s]).format(title=task["title"], new=new)
        args = {"task_id": task["task_id"], "title": new}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([{"name": "update_task", "arguments": args}], None)]


def _complete_task(rng, now, s):
    tasks, task = _task_target(rng, now, s)
    text = rng.choice(COMPLETE_TASK_TEMPLATES[s]).format(gerund=task["_gerund"], done=task["_done"])
    call = {"name": "complete_task", "arguments": {"task_id": task["task_id"]}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _delete_task(rng, now, s):
    tasks, task = _task_target(rng, now, s)
    text = rng.choice(DELETE_TASK_TEMPLATES[s]).format(gerund=task["_gerund"])
    call = {"name": "delete_task", "arguments": {"task_id": task["task_id"]}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _send_message(rng, now, s):
    contact = _pick_group(rng, s) if rng.random() < 0.25 else _pick_individual(rng, s)
    who = _who(rng, contact)
    instruction, body = _message(rng, s, f"the {who} group" if contact["contactType"] == "GROUP" else who)
    name = contact["contactDisplayName"]
    return instruction, [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_send(contact, body)], [pc.to_json(f"Message sent to: {name}.")]),
        (rng.choice(SENT_ANSWERS).format(name=name), None),
    ]


def _make_call(rng, now, s):
    contact = _pick_individual(rng, s)
    who = _who(rng, contact)
    return rng.choice(CALL_TEMPLATES[s]).format(who=who), [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_make_call_call(contact)], None),  # PendingIntent: the agent turn ends here.
    ]


def _join(rng, first: str, second: str) -> str:
    """Two instructions as one sentence, in random order."""
    a, b = (first, second) if rng.random() < 0.5 else (second, first)
    return f"{_upper_first(a)} and {_lower_first(b)}"


def _cross_task_to_event(rng, now, s):
    """Read the to-do list, then put one of the tasks on the calendar."""
    target = rng.choice(TASKS[s])
    t, h, m = rng.choice(TIMES)
    template = rng.choice(TASK_TO_EVENT_TEMPLATES[s])
    if "{due}" in template:
        d, spoken = _day(rng, now, far=False)
        tasks = _open_tasks(rng, s, now, target, exclusive_due=d)
    else:
        d, spoken = _day(rng, now)
        tasks = _open_tasks(rng, s, now, target)
    text = template.format(due=spoken, day=_on(spoken), time=t, gerund=target[1])
    call = {"name": "create_calendar_event", "arguments": {"title": target[0], "datetime": _at(d, h, m)}}
    return text, [([LIST_TASKS], [pc.to_json(_public(tasks))]), ([call], None)]


def _cross_message_and_task(rng, now, s):
    contact = _pick_individual(rng, s)
    who = _who(rng, contact)
    message, body = _message(rng, s, who, clause=True)
    task_text, task_call = _create_task_parts(rng, now, s, clause=True)
    return _join(rng, message, task_text), [
        ([_search_call(who, contact)], [_search_result(contact)]),
        ([_send(contact, body), task_call], None),
    ]


def _cross_reschedule_and_message(rng, now, s):
    """Change an event and message someone: list + search, then both actions."""
    contact = _pick_individual(rng, s)
    who = _who(rng, contact)
    event_text, d, events, event_call = _update_event_parts(rng, now, s, clause=True)
    message, body = _message(rng, s, who, clause=True)
    return _join(rng, event_text, message), [
        ([_list_events_call(d), _search_call(who, contact)], [pc.to_json(_public(events)), _search_result(contact)]),
        ([event_call, _send(contact, body)], None),
    ]


def _cross_cancel_and_call(rng, now, s):
    contact = _pick_individual(rng, s)
    who = _who(rng, contact)
    event_text, d, events, event_call = _delete_event_parts(rng, now, s, clause=True)
    call_text = rng.choice(_clause_templates(CALL_TEMPLATES[s])).format(who=who)
    return _join(rng, event_text, call_text), [
        ([_list_events_call(d), _search_call(who, contact)], [pc.to_json(_public(events)), _search_result(contact)]),
        ([event_call, _make_call_call(contact)], None),
    ]


def _cross_complete_and_message(rng, now, s):
    contact = _pick_individual(rng, s)
    who = _who(rng, contact)
    tasks, task = _task_target(rng, now, s)
    message, body = _message(rng, s, who, clause=True)
    template = rng.choice([t for t in _clause_templates(COMPLETE_TASK_TEMPLATES[s]) if "{done}" not in t])
    task_call = {"name": "complete_task", "arguments": {"task_id": task["task_id"]}}
    return _join(rng, template.format(gerund=task["_gerund"]), message), [
        ([LIST_TASKS, _search_call(who, contact)], [pc.to_json(_public(tasks)), _search_result(contact)]),
        ([task_call, _send(contact, body)], None),
    ]


def _cross_event_and_task(rng, now, s):
    """A calendar event and a task in one instruction: both in one turn."""
    event_text, event_call = _create_event_parts(rng, now, s, clause=True)
    task_text, task_call = _create_task_parts(rng, now, s, clause=True)
    return _join(rng, event_text, task_text), [([event_call, task_call], None)]


# kind -> (category, scenario count, generator). Train has TRAIN_SCALE times as many scenarios and the demo
# test set TEST_SCALE times as many (about 1000 rows); TEST_SCALE leaves the training data as it was.
SCENARIO_KINDS = {
    "create_calendar_event": ("single", 12, _create_calendar_event),
    "create_task": ("single", 12, _create_task),
    "boundary_explicit": ("single", 10, _boundary_explicit),
    "boundary_time": ("single", 12, _boundary_time),
    "list_calendar_events": ("single", 6, _list_calendar_events),
    "list_tasks": ("single", 6, _list_tasks),
    "search_contact": ("single", 6, _search_contact),
    "update_calendar_event": ("multi_turn", 10, _update_calendar_event),
    "delete_calendar_event": ("multi_turn", 8, _delete_calendar_event),
    "update_task": ("multi_turn", 10, _update_task),
    "complete_task": ("multi_turn", 10, _complete_task),
    "delete_task": ("multi_turn", 8, _delete_task),
    "send_message": ("multi_turn", 8, _send_message),
    "make_call": ("multi_turn", 6, _make_call),
    "cross_task_to_event": ("cross_app", 8, _cross_task_to_event),
    "cross_message_and_task": ("cross_app", 8, _cross_message_and_task),
    "cross_reschedule_and_message": ("cross_app", 8, _cross_reschedule_and_message),
    "cross_cancel_and_call": ("cross_app", 6, _cross_cancel_and_call),
    "cross_complete_and_message": ("cross_app", 6, _cross_complete_and_message),
    "cross_event_and_task": ("cross_app", 8, _cross_event_and_task),
}
TRAIN_SCALE = 35
TEST_SCALE = 3.5
MAX_TRIES = 20  # attempts at an instruction not seen yet; list requests have few distinct ones


# The "new function" subset of the demo test set (ADR-0004, kept by ADR-0005): CalendarApp and
# TodoApp without create_calendar_event, the functions the first attempt was not trained on.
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


def generate(split: str, seed: int, tools: list[dict] | None = None) -> list[dict]:
    """The rows of one split ("train" or "demo_test"); same split and seed, same rows."""
    if split not in SPLITS:
        raise ValueError(f"unknown split: {split!r}")
    if tools is None:
        tools = pc.load_tools()
    rng = random.Random(seed)
    scale, prefix = (TRAIN_SCALE, "train") if split == "train" else (TEST_SCALE, "demo")
    rows: list[dict] = []
    seen = set()
    n = 0
    for kind, (category, count, make) in SCENARIO_KINDS.items():
        for _ in range(round(count * scale)):
            for _ in range(MAX_TRIES):
                now = _random_now(rng)
                instruction, turns = make(rng, now, split)
                if instruction not in seen:
                    break
            seen.add(instruction)
            for row in _rows_for(f"{prefix}-{n:04d}", kind, category, now, instruction, turns, tools):
                rows.append({"split": split, **row})
            n += 1
    return rows
