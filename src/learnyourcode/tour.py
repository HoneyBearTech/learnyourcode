"""The guided tour: turns the facts about a project into plain English.

Every piece of text that comes from the project goes through `show` before it is printed.
"""

import textwrap
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from learnyourcode.python_reader import (
    CHOSEN_AT_RUN_TIME,
    COMMANDS,
    DATABASE,
    DECORATED,
    ENVIRONMENT,
    FILES,
    MAYBE_FILES,
    NETWORK,
    STAR_IMPORT,
    THROUGH_OBJECT,
    UNKNOWN_NAME,
    Place,
    Project,
)
from learnyourcode.reading import show

WIDTH = 90
MIN_PLACES = 3
MAX_PLACES = 5
MAX_PER_RULE = 2
MAX_REST = 100
MAX_LISTED = 20
MAX_NAMES = 8
MAX_EXAMPLES = 3

# What each technical word means. The meaning is printed the first time the word is used.
MEANINGS = {
    "function": "a named piece of code that does one job",
    "class": "a template that keeps some data and the functions that work on it together",
    "method": "a function that belongs to a class",
    "calls": "makes that code run, then carries on",
    "package": "code written by other people that this project uses",
    "library": "code meant to be used by other programs, not started by itself",
    "terminal": "the window where you type commands",
    "import": "a line that lets one file use code from another",
    "environment variables": "settings your computer hands to a program when it starts",
    "database": "a program or file that stores data in an organised way",
    "decorator": "a line starting with @ that hands the function below it to other code",
    "secret value": "a password, key or token that only you should have",
    "tests": "code that checks that other code works",
}

_KINDS = {
    FILES: "files",
    NETWORK: "the network",
    ENVIRONMENT: "environment variables",
    DATABASE: "a database",
    COMMANDS: "other programs",
}

_UNSURE = {
    THROUGH_OBJECT: "a value is asked to do something (like `thing.save()`), and which code answers "
    "depends on what the value is when the program runs",
    UNKNOWN_NAME: "code is run by a name that I couldn't trace to one definition",
    CHOSEN_AT_RUN_TIME: "the program picks code by name, loads it or runs text as code while it is running",
    STAR_IMPORT: "`import *` brings in names without listing them",
    DECORATED: "other code may run it at a moment I can't see, for example when a web page is opened",
    MAYBE_FILES: "this looks like reading or writing a file, but I can't be sure",
}


@dataclass
class _Stop:
    """One of the most important places, with every reason it was picked."""

    place: Place
    reasons: list[str] = field(default_factory=list)


class _Tour:
    def __init__(self, project: Project) -> None:
        self.project = project
        self.lines: list[str] = []
        self.explained: set[str] = set()
        self.tests = [path for path, facts in project.files.items() if facts.is_test]
        self.code = [path for path, facts in project.files.items() if not facts.is_test]
        # Where each definition is called from, leaving out tests and code that calls itself.
        self.callers: dict[Place, list[Place]] = {}
        self.called: dict[Place, list[Place]] = {}
        for caller, target, _ in project.calls:
            if caller != target and not project.files[caller.path].is_test:
                self.callers.setdefault(target, []).append(caller)
                self.called.setdefault(caller, []).append(target)

    # --- Writing ---

    def say(self, text: str = "", indent: int = 0, bullet: str = "") -> None:
        start = " " * indent + bullet
        self.lines += textwrap.wrap(
            text,
            WIDTH,
            initial_indent=start,
            subsequent_indent=" " * len(start),
            break_long_words=False,
            break_on_hyphens=False,
        ) or [""]

    def heading(self, text: str) -> None:
        self.lines += ["", text, "-" * len(text)]

    def word(self, word: str, shown: str = "") -> str:
        """A technical word, with its meaning the first time it is used."""
        if word in self.explained:
            return shown or word
        self.explained.add(word)
        return f"{shown or word} ({MEANINGS[word]})"

    def kind(self, kind: str) -> str:
        if kind == ENVIRONMENT:
            return self.word("environment variables")
        return self.word("database", "a database") if kind == DATABASE else _KINDS[kind]

    def name(self, place: Place) -> str:
        if not place.name:
            return f"the main code of {show(place.path)}"
        ending = "" if self.project.files[place.path].definitions[place.name].kind == "class" else "()"
        return f"{show(place.name)}{ending}"

    def names(self, places: Iterable[Place]) -> str:
        return _some([self.name(place) for place in dict.fromkeys(places)])

    def spots(self, spots: Sequence[tuple[str, int]]) -> str:
        shown = [f"{show(path)} line {line}" for path, line in sorted(set(spots))[:MAX_EXAMPLES]]
        return ", ".join(shown)

    # --- The parts of the tour ---

    def write(self) -> str:
        project = self.project
        self.say(f"A tour of {show(project.listing.root.name) or 'this folder'}")
        self.lines.append("=" * len(self.lines[0]))
        if project.files:
            self.say(
                f"I read {_count(len(project.files), 'Python file')}. I didn't run or change any of them."
            )
            self.start_here()
            self.important_places()
            self.the_rest()
            self.packages()
            self.outside_world()
        else:
            self.say("I found no Python files that I could read here, so there is nothing to show.")
        self.secrets()
        self.not_sure()
        self.not_read()
        if project.files:
            self.lines.append("")
            self.say("This tour describes the code. It doesn't check that the code is correct or secure.")
        return "\n".join(self.lines) + "\n"

    def start_here(self) -> None:
        self.heading("Start here")
        project = self.project
        starts = [start for start in project.starts if not project.files[start.place.path].is_test]
        for start in starts[:MAX_LISTED]:
            path = show(start.place.path)
            if start.how == "command":
                terminal = self.word("terminal")
                self.say(
                    f"Typing `{show(start.command)}` in a {terminal}, once the project is installed, "
                    f"starts {self.name(start.place)}" + (f" in {path}." if start.place.name else "."),
                    2,
                    "- ",
                )
            elif start.how == "package":
                folder = path.rpartition("/")[0].rpartition("/")[2] or "this folder"
                self.say(
                    f"{path} runs when someone starts the whole folder with `python -m {folder}`.", 2, "- "
                )
            else:
                line = project.files[start.place.path].main_line
                self.say(f"{path} can be started directly. Its starting point is line {line}.", 2, "- ")
        if len(starts) > MAX_LISTED:
            self.say(f"and {len(starts) - MAX_LISTED} more.", 2, "- ")
        for command, target in project.unknown_commands[:MAX_LISTED]:
            self.say(
                f"The project says `{show(command)}` starts `{show(target)}`. I couldn't tell where that is.",
                2,
                "- ",
            )
        if not starts and not project.unknown_commands:
            self.say(
                "I couldn't tell where this program starts: I found none of the usual signs. It may be a "
                f"{self.word('library')}."
            )
        if project.has_setup_script:
            self.say(
                "There is also a setup.py file, which can create commands when the project is installed. "
                "I couldn't tell whether it does, because finding out would mean running it."
            )

    def pick_places(self) -> list[_Stop]:
        """The 3 to 5 most important places, by the rules in docs/interfaces.md."""
        project = self.project
        stops: dict[Place, _Stop] = {}

        def add(place: Place, reason: str) -> None:
            if place in stops:
                stops[place].reasons.append(reason)
            elif len(stops) < MAX_PLACES:
                stops[place] = _Stop(place, [reason])

        starts = [start.place for start in project.starts if start.place.path in self.code]
        for place in list(dict.fromkeys(starts))[:MAX_PER_RULE]:
            add(place, "The program starts here.")

        ranked = sorted(
            (
                place
                for place, callers in self.callers.items()
                if len(callers) > 1 and place.path in self.code
            ),
            key=lambda place: (-len(self.callers[place]), place.path, place.name),
        )
        for place in ranked[:MAX_PER_RULE]:
            add(
                place,
                f"Other code relies on it: I found {len(self.callers[place])} places that use it.",
            )

        kinds: dict[Place, Counter[str]] = {}
        for contact in project.contacts:
            if contact.place.path in self.code:
                kinds.setdefault(contact.place, Counter())[contact.kind] += 1
        touching = sorted(
            kinds, key=lambda place: (-len(kinds[place]), -kinds[place].total(), place.path, place.name)
        )
        for place in touching[:MAX_PER_RULE]:
            # Worded when it is printed, so that meanings appear in reading order.
            add(place, "\0".join(kinds[place]))

        biggest = sorted(
            (-definition.length, path, definition.name)
            for path in self.code
            for definition in project.files[path].definitions.values()
            if definition.kind != "method"
        )
        for size, path, name in biggest:
            if len(stops) >= MIN_PLACES:
                break
            if Place(path, name) not in stops:
                add(
                    Place(path, name),
                    f"It is one of the longest pieces of code here ({_count(-size, 'line')}).",
                )
        return list(stops.values())

    def important_places(self) -> None:
        self.heading("The most important places")
        stops = self.pick_places()
        if not stops:
            self.say("I found nothing that stands out. The files below are all there is.")
        for number, stop in enumerate(stops, start=1):
            place = stop.place
            definition = self.project.files[place.path].definitions.get(place.name)
            if definition:
                kind = self.word(definition.kind)
                self.say(
                    f"{self.name(place)}, a {kind} in {show(place.path)}, line {definition.line}",
                    0,
                    f"{number}. ",
                )
                summary = definition.summary
            else:
                self.say(f"The main code of {show(place.path)}", 0, f"{number}. ")
                summary = self.project.files[place.path].summary
            for reason in stop.reasons:
                kinds = reason.split("\0")
                if kinds[0] in _KINDS:
                    reason = f"It reaches outside the program: {_and([self.kind(kind) for kind in kinds])}."
                self.say(reason, 3)
            if summary:
                self.say(f"Its author says: {show(summary)}", 3)
            if place in self.called:
                self.say(f"It {self.word('calls')} {self.names(self.called[place])}.", 3)
            if place in self.callers:
                self.say(f"It is used by {self.names(self.callers[place])}.", 3)

    def the_rest(self) -> None:
        self.heading("The rest of the code")
        project = self.project
        for path in self.code[:MAX_REST]:
            facts = project.files[path]
            self.say(show(path), 0, "* ")
            if facts.summary:
                self.say(f"Its author says: {show(facts.summary)}", 4)
            for kind, plural in (("function", "functions"), ("class", "classes")):
                found = [show(item.name) for item in facts.definitions.values() if item.kind == kind]
                if found:
                    self.say(
                        f"{_count(len(found), self.word(kind), self.word(kind, plural))}: {_some(found)}", 4
                    )
            lines = 0
            for caller, targets in self.called.items():
                if caller.path == path and caller.name and lines < MAX_NAMES:
                    self.say(f"{self.name(caller)} {self.word('calls')} {self.names(targets)}", 4)
                    lines += 1
            if not facts.definitions and not facts.summary:
                self.say("No functions or classes of its own.", 4)
        if len(self.code) > MAX_REST:
            self.say(f"and {len(self.code) - MAX_REST} more files, not shown to keep this readable.")
        if self.tests:
            files = _count(len(self.tests), "file")
            self.say(
                f"{files} of {self.word('tests')}: {_some([show(path) for path in self.tests])}", 0, "* "
            )

    def packages(self) -> None:
        self.heading("Code from outside the project")
        project = self.project
        if not project.packages:
            self.say("I found none: apart from its own files, it uses only what comes with Python.")
        else:
            self.say(f"Each of these is a {self.word('package')}:")
        for name, users in sorted(project.packages.items())[:MAX_REST]:
            only = " (only in tests)" if set(users) <= set(self.tests) else ""
            self.say(f"{show(name)}, used in {_some([show(user) for user in users])}{only}", 2, "- ")
        if len(project.packages) > MAX_REST:
            self.say(f"and {len(project.packages) - MAX_REST} more.", 2, "- ")
        if project.unclear_packages:
            names = _some([show(name) for name in sorted(project.unclear_packages)])
            self.say(f"I couldn't tell whether these are part of the project or come from outside: {names}.")

    def outside_world(self) -> None:
        self.heading("Contact with the outside world")
        contacts = [contact for contact in self.project.contacts if contact.place.path in self.code]
        if not contacts:
            self.say("I found none that I could be sure of.")
        for kind in _KINDS:
            found = [contact for contact in contacts if contact.kind == kind]
            if found:
                label = self.kind(kind)
                self.say(f"{label[0].upper()}{label[1:]}:", 2, "- ")
                for contact in found[:MAX_NAMES]:
                    self.say(f"{show(contact.what)} in {show(contact.place.path)}, line {contact.line}", 6)
                if len(found) > MAX_NAMES:
                    self.say(f"and {len(found) - MAX_NAMES} more", 6)
        in_tests = len(self.project.contacts) - len(contacts)
        if in_tests:
            self.say(
                f"The {self.word('tests')} also reach outside the program, in {_count(in_tests, 'place')}."
            )

    def secrets(self) -> None:
        found = self.project.secrets
        if not found:
            return
        self.heading("Possible secrets in the code")
        self.say(
            f"These lines may hold a {self.word('secret value')}. I don't show the values. If one is "
            "real, replace it with a new one and keep the new one out of the code."
        )
        for path, line in found[:MAX_LISTED]:
            self.say(f"{show(path)}, line {line}", 2, "- ")
        if len(found) > MAX_LISTED:
            self.say(f"and {len(found) - MAX_LISTED} more.", 2, "- ")

    def not_sure(self) -> None:
        unsure = self.project.unsure
        if not unsure:
            return
        self.heading("What I couldn't tell")
        self.say("I only read the code, so some things stay open:")
        for reason, meaning in _UNSURE.items():
            if reason in unsure:
                label = reason
                if reason == DECORATED:
                    label = f"functions or classes handed to a {self.word('decorator')}"
                elif reason == STAR_IMPORT:
                    label = f"an {self.word('import')} of everything at once"
                spots = unsure[reason]
                self.say(
                    f"{label[0].upper()}{label[1:]}, {_count(len(spots), 'time')}: {meaning}. "
                    f"For example: {self.spots(spots)}.",
                    2,
                    "- ",
                )

    def not_read(self) -> None:
        project = self.project
        if project.skipped or project.limits:
            self.heading("What I couldn't read")
            for skipped in project.skipped[:MAX_LISTED]:
                self.say(f"{show(skipped.path)}: {skipped.reason}", 2, "- ")
            if len(project.skipped) > MAX_LISTED:
                self.say(f"and {len(project.skipped) - MAX_LISTED} more.", 2, "- ")
            for limit in project.limits:
                self.say(f"{limit} The tour is incomplete.", 2, "- ")
        if project.listing.left_out:
            self.lines.append("")
            folders = _some([show(folder) for folder in project.listing.left_out])
            self.say(f"Left out on purpose (installed packages, caches and built files): {folders}.")


def _count(number: int, one: str, many: str = "") -> str:
    return f"{number:,} {one if number == 1 else many or one + 's'}"


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _some(items: list[str]) -> str:
    """The first few items, and how many were left off."""
    if len(items) <= MAX_NAMES:
        return ", ".join(items)
    return f"{', '.join(items[:MAX_NAMES])} and {len(items) - MAX_NAMES} more"


def write_tour(project: Project) -> str:
    """The whole tour as text, ready to print."""
    return _Tour(project).write()
