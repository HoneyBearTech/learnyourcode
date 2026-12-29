"""The guided tour: turns the facts about a project into plain English.

Every piece of text that comes from the project goes through `show` before it is printed.
"""

import re
import textwrap
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from learnyourcode.project import (
    CHOSEN_AT_RUN_TIME,
    CLASS,
    COMMANDS,
    DATABASE,
    DECORATED,
    ENVIRONMENT,
    FILES,
    FUNCTION,
    INSTALLED,
    LOADED_AT_RUN_TIME,
    MAYBE_CONTACT,
    MAYBE_FILES,
    NETWORK,
    SEVERAL_DEFINITIONS,
    STAR_IMPORT,
    THROUGH_OBJECT,
    TYPED,
    UNKNOWN_NAME,
    UNNAMED,
    Definition,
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
    "object": "a value that carries its own functions",
    "main code": "the lines of a file that run as soon as the file is started or loaded",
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
    SEVERAL_DEFINITIONS: "I couldn't tell which of the definitions runs",
    CHOSEN_AT_RUN_TIME: "the program looks something up by a name it works out while it is running",
    LOADED_AT_RUN_TIME: "this can load code by name, or run text as code, while the program is running",
    STAR_IMPORT: "`import *` brings in names without listing them",
    DECORATED: "other code may run it at a moment I can't see, for example when a web page is opened",
    MAYBE_FILES: "this looks like using a file, but I can't be sure",
    MAYBE_CONTACT: "this uses code that can reach files, the network, a database or other programs, but I "
    "can't be sure that it does so here",
}


# A command name that is safe to suggest: it can't hold options, spaces or signs a terminal acts on.
_PLAIN_COMMAND = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")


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
        # Who uses each definition and what each one uses, each once and leaving out tests.
        self.callers: dict[Place, list[Place]] = {}
        self.called: dict[Place, list[Place]] = {}
        for caller, target in project.calls:
            if not project.files[caller.path].is_test:
                self.called.setdefault(caller, []).append(target)
                if caller != target:
                    self.callers.setdefault(target, []).append(caller)
        # In how many files, and how often in each file, a name is defined.
        self.files_with = Counter(
            name for path in self.code for name in {name for name, _ in project.files[path].definitions}
        )
        self.times_in = Counter(
            (path, name) for path, facts in project.files.items() for name, _ in facts.definitions
        )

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

    def definition(self, place: Place) -> Definition | None:
        return self.project.files[place.path].definitions.get((place.name, place.number))

    def name(self, place: Place) -> str:
        """What a place is called, without saying where it is."""
        definition = self.definition(place)
        if definition is None:
            return f"the {self.word('main code')} of {show(place.path)}"
        if definition.kind == UNNAMED:
            text = f"an unnamed {self.word('function')}"
        else:
            text = show(definition.short) + ("" if definition.kind == CLASS else "()")
        if definition.inside:
            outer = self.definition(Place(place.path, definition.inside))
            text += f" inside {show(definition.inside)}" + ("" if outer and outer.kind == CLASS else "()")
        return text

    def full_name(self, place: Place, with_file: bool = True) -> str:
        """What a place is called, with its file or line if the name alone could mean another place."""
        definition = self.definition(place)
        if definition is None:
            return self.name(place)
        text = self.name(place)
        if self.times_in[place.path, place.name] > 1 or definition.kind == UNNAMED:
            text += f" at line {definition.line}"
        return text + (f" in {show(place.path)}" if with_file and self.files_with[place.name] > 1 else "")

    def names(self, places: Iterable[Place], near: Place) -> str:
        shown = list(places)
        texts = ["itself" if place == near else self.full_name(place) for place in shown[:MAX_NAMES]]
        return _some(texts, len(shown))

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
                f"I read {_count(len(project.files), f'{project.language} file')}. "
                "I didn't run or change any of them."
            )
            self.start_here()
            self.important_places()
            self.the_rest()
            self.packages()
            self.outside_world()
        else:
            self.say(
                f"I found no {project.language} files that I could read here, so there is nothing to show."
            )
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
            at = f", at line {start.line}" if start.line else ""
            if start.how == INSTALLED and not _PLAIN_COMMAND.fullmatch(start.command):
                text = (
                    f"The project lists a command with an unusual name, `{show(start.command)}`. Don't "
                    f"type it without checking it first. It is meant to start {self.name(start.place)}"
                    + (f" in {path}." if start.place.name else ".")
                )
            elif start.how == INSTALLED:
                text = (
                    f"Typing `{show(start.command)}` in a {self.word('terminal')}, once the project is "
                    f"installed, starts {self.name(start.place)}"
                    + (f" in {path}." if start.place.name else ".")
                )
            elif start.how == TYPED:
                folder = f"the folder {show(start.folder)}" if start.folder else "the project's top folder"
                text = (
                    f"Typing `{show(start.command)}` in a {self.word('terminal')}, in {folder}, starts "
                    f"{self.name(start.place)}{at}."
                )
            else:
                text = f"{path} is made to be started{at}, but I couldn't tell exactly how to start it."
            self.say(text, 2, "- ")
        if len(starts) > MAX_LISTED:
            self.say(f"and {len(starts) - MAX_LISTED} more.", 2, "- ")
        for command, target in project.unknown_commands[:MAX_LISTED]:
            self.say(
                f"The project lists a command named `{show(command)}` for `{show(target)}`. I couldn't tell "
                "where that is.",
                2,
                "- ",
            )
        if len(project.unknown_commands) > MAX_LISTED:
            self.say(f"and {len(project.unknown_commands) - MAX_LISTED} more like that.", 2, "- ")
        if not starts and not project.unknown_commands:
            self.say(
                "I couldn't tell where this program starts: I found none of the usual signs. It may be a "
                f"{self.word('library')}."
            )
        for note in project.start_notes:
            self.say(note)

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
            (-definition.length, path, definition.name, number)
            for path in self.code
            for (_, number), definition in project.files[path].definitions.items()
            if definition.kind in (FUNCTION, CLASS) and not definition.inside
        )
        for size, path, name, number in biggest:
            if len(stops) >= MIN_PLACES:
                break
            if Place(path, name, number) not in stops:
                add(
                    Place(path, name, number),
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
            definition = self.definition(place)
            if definition:
                name = self.name(place)
                kind = "" if definition.kind == UNNAMED else f", a {self.word(definition.kind)}"
                self.say(
                    f"{name[0].upper() if not kind else name[0]}{name[1:]}{kind} in {show(place.path)}, "
                    f"line {definition.line}",
                    0,
                    f"{number}. ",
                )
                summary = definition.summary
            else:
                self.say(f"The {self.word('main code')} of {show(place.path)}", 0, f"{number}. ")
                summary = self.project.files[place.path].summary
            for reason in stop.reasons:
                kinds = reason.split("\0")
                if kinds[0] in _KINDS:
                    reason = f"It reaches outside the program: {_and([self.kind(kind) for kind in kinds])}."
                self.say(reason, 3)
            if summary:
                self.say(f"Its author says: {show(summary)}", 3)
            if place in self.called:
                self.say(f"It {self.word('calls')} {self.names(self.called[place], place)}.", 3)
            if place in self.callers:
                self.say(f"It is used by {self.names(self.callers[place], place)}.", 3)

    def the_rest(self) -> None:
        self.heading("The rest of the code")
        project = self.project
        for path in self.code[:MAX_REST]:
            facts = project.files[path]
            self.say(show(path), 0, "* ")
            if facts.summary:
                self.say(f"Its author says: {show(facts.summary)}", 4)
            for kind, plural in ((FUNCTION, "functions"), (CLASS, "classes")):
                found = [
                    show(item.name)
                    for item in facts.definitions.values()
                    if item.kind == kind and not item.inside
                ]
                if found:
                    word = self.word(kind, kind if len(found) == 1 else plural)
                    self.say(f"{len(found):,} {word}: {_some(found)}", 4)
            main_code = Place(path)
            if main_code in self.called:
                called = self.names(self.called[main_code], main_code)
                self.say(f"Its {self.word('main code')} {self.word('calls')} {called}", 4)
            callers = [caller for caller in self.called if caller.path == path and caller.name]
            for caller in callers[:MAX_NAMES]:
                called = self.names(self.called[caller], caller)
                self.say(f"{self.full_name(caller, with_file=False)} {self.word('calls')} {called}", 4)
            if len(callers) > MAX_NAMES:
                self.say(f"and {len(callers) - MAX_NAMES} more that call other code", 4)
            passed_on: dict[str, list[str]] = {}
            for name, place in facts.passed_on:
                passed_on.setdefault(place.path, []).append(show(name))
            for source, offered in list(passed_on.items())[:MAX_NAMES]:
                self.say(f"It makes {_some(offered)} from {show(source)} available.", 4)
            if len(passed_on) > MAX_NAMES:
                self.say(f"and names from {len(passed_on) - MAX_NAMES} more files", 4)
            if not facts.definitions and not facts.summary and not passed_on:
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
        incomplete = project.skipped or project.limits
        if project.packages:
            self.say(f"Each of these is a {self.word('package')}:")
        elif (
            project.unclear_packages or incomplete or {LOADED_AT_RUN_TIME, STAR_IMPORT} & set(project.unsure)
        ):
            self.say("I found none that I could be sure of.")
        else:
            self.say(
                f"I found none: apart from its own files, it uses only what comes with {project.language}."
            )
        for name, users in sorted(project.packages.items())[:MAX_REST]:
            always = [show(user) for user, sometimes in users.items() if not sometimes]
            sometimes = [show(user) for user, sometimes in users.items() if sometimes]
            text = show(name) + (f", used in {_some(always)}" if always else "")
            if sometimes:
                text += f", {'and ' if always else ''}used only in some cases in {_some(sometimes)}"
            self.say(text + (" (only in tests)" if set(users) <= set(self.tests) else ""), 2, "- ")
        if len(project.packages) > MAX_REST:
            self.say(f"and {len(project.packages) - MAX_REST} more.", 2, "- ")
        if project.unclear_packages:
            names = _some([show(name) for name in sorted(project.unclear_packages)])
            self.say(f"I couldn't tell whether these are part of the project or come from outside: {names}.")
        if LOADED_AT_RUN_TIME in project.unsure:
            self.say("The code can also load more code while it is running. I couldn't tell what that uses.")
        if incomplete:
            self.say("Some files couldn't be read, so there may be more.")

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
                elif reason == THROUGH_OBJECT:
                    label = f"calls through an {self.word('object')}"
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


def _some(items: list[str], total: int = 0) -> str:
    """The first few items, and how many were left off."""
    left_off = max(total, len(items)) - MAX_NAMES
    return ", ".join(items[:MAX_NAMES]) + (f" and {left_off} more" if left_off > 0 else "")


def write_tour(project: Project) -> str:
    """The whole tour as text, ready to print."""
    return _Tour(project).write()
