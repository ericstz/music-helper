#!/usr/bin/env python3
"""Command line for backlog.md (the file edited by backlog-app.html). Stdlib only, Python 3.10+.

Why: backlog.md grows (one brief per story). Agents must never read it whole: they read one story,
change one field, and leave every other byte alone. Edits here are minimal line edits, the file is
never re-serialised, so the HTML app and git diffs stay clean.

    python3 product/backlog.py list                  # active stories (backlog, todo, doing, blocked)
    python3 product/backlog.py list --status done --epic A --json
    python3 product/backlog.py next                  # what to work on now (doing, then todo; by priority)
    python3 product/backlog.py show A3               # one story (--task 2: one task; --archive: full archived brief)
    python3 product/backlog.py set A3 status=doing priority=P1 labels=api,db
    python3 product/backlog.py task A3 2 status=done # status of task 2 of story A3
    python3 product/backlog.py tick A3 all           # tick Done-when checks (a number, several, or all)
    python3 product/backlog.py add --epic A "Title"  # new story, next free id (A4), brief skeleton
    python3 product/backlog.py add-epic B "Title" --goal "One sentence"
    python3 product/backlog.py stats
    python3 product/backlog.py lint [--strict]       # exit 1 on errors
    python3 product/backlog.py archive --dry-run     # move done/dropped stories to backlog-archive.md
    python3 product/backlog.py export-agents         # team -> .claude/agents/<id>.md

The file defaults to backlog.md next to this script; override with --file or BACKLOG_FILE.
Format: see the comment at the top of backlog-app.html.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

__version__ = "1.0.0"  # bump when the CLI or the app changes; init-backlog.sh --update compares it
HERE = Path(__file__).resolve().parent
STATUSES = ["backlog", "todo", "doing", "blocked", "done", "dropped"]
ACTIVE = ["backlog", "todo", "doing", "blocked"]
PRIOS = ["P0", "P1", "P2", "P3"]
TASK_STATUSES = ["todo", "doing", "done", "blocked"]
ITEM_KEYS = ["status", "priority", "labels", "est", "due", "created", "done", "model", "ran", "cost"]
EPIC_KEYS = ["status", "goal"]
AGENT_KEYS = ["description", "model", "tools", "color"]
TASK_KEYS = ["needs", "status"]
ARCHIVABLE = {"done", "dropped"}
STUB_MARK = "> Archived: full brief in `backlog-archive.md` (python3 backlog.py show <ID> --archive)."
STUB_PREFIX = "> Archived:"
STUB_INTRO_MAX = 600
ARCHIVE_HEADER = (
    "<!-- backlog:v2 · archive of finished stories, moved out of backlog.md by backlog.py archive. "
    "Read-only history: edit backlog.md instead. -->"
)

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,3})\s+(.*\S)\s*$")
SECTION = re.compile(r"^####\s+(.*\S)\s*$")
META = re.compile(r"^([A-Za-z]+):[ \t]*(.*)$")
EPIC_ID = re.compile(r"^([A-Za-z]+)\s*[·:—–-]\s+")
STORY_ID = re.compile(r"^([A-Za-z]+\d+)\s*[·:—–-]\s+")
AGENT_HEAD = re.compile(r"^@?([\w-]+)\s*[·:—–-]\s+(.*)$")
TASK_HEAD = re.compile(r"^Task\s+(\d+)\s*[·:—–|-]\s*@([\w-]+)\s*(?:[·:—–|-]\s*(.*))?$", re.I)
CHECK = re.compile(r"^(\s*[-*]\s+\[)([ xX])(\]\s)")


class BacklogError(Exception):
    pass


# ───────────────────────────── model ─────────────────────────────

class Block:
    """A level 2 / 3 heading line plus the lines up to the next level 2 / 3 heading."""

    def __init__(self, level: int, title: str, head: str) -> None:
        self.level, self.title, self.head = level, title, head
        self.body: list[str] = []

    @property
    def id(self) -> str:
        m = (EPIC_ID if self.level == 2 else STORY_ID).match(self.title)
        return m.group(1) if m else ""

    @property
    def is_team(self) -> bool:
        return self.level == 2 and self.title.lstrip().lower().startswith("@team")

    def meta_end(self, keys: list[str]) -> int:
        n = 0
        while n < len(self.body):
            m = META.match(self.body[n])
            if not m or m.group(1).lower() not in keys:
                break
            n += 1
        return n

    def meta(self, keys: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for ln in self.body[: self.meta_end(keys)]:
            m = META.match(ln)
            assert m
            out[m.group(1).lower()] = m.group(2).strip()
        return out

    def lines(self) -> list[str]:
        return [self.head, *self.body]

    def is_stub(self) -> bool:
        return any(ln.strip().startswith(STUB_PREFIX) for ln in self.body)


class Doc:
    def __init__(self, path: Path, text: str, eol: str) -> None:
        self.path, self.eol = path, eol
        self.pre: list[str] = []
        self.blocks: list[Block] = []
        fence = False
        for line in text.split("\n"):
            if FENCE.match(line):
                fence = not fence
            m = None if fence else HEADING.match(line)
            if m and len(m.group(1)) in (2, 3):
                self.blocks.append(Block(len(m.group(1)), m.group(2), line))
                continue
            (self.blocks[-1].body if self.blocks else self.pre).append(line)

    @classmethod
    def load(cls, path: Path) -> "Doc":
        if not path.exists():
            raise BacklogError(f"{path} not found (use --file or BACKLOG_FILE)")
        raw = path.read_bytes().decode("utf-8")
        eol = "\r\n" if "\r\n" in raw else "\n"
        return cls(path, raw.replace("\r\n", "\n"), eol)

    def render(self) -> str:
        lines = list(self.pre)
        for b in self.blocks:
            lines += b.lines()
        return "\n".join(lines)

    def save(self) -> None:
        data = self.render().replace("\n", self.eol).encode("utf-8")
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, self.path)

    # lookups
    def epics(self) -> list[Block]:
        return [b for b in self.blocks if b.level == 2 and not b.is_team]

    def team(self) -> list[Block]:
        out: list[Block] = []
        inside = False
        for b in self.blocks:
            if b.level == 2:
                inside = b.is_team
            elif inside:
                out.append(b)
        return out

    def stories(self) -> list[tuple[Block, Block]]:
        """(epic block, story block) in file order; team agents are not stories."""
        out: list[tuple[Block, Block]] = []
        epic: Block | None = None
        for b in self.blocks:
            if b.level == 2:
                epic = b
            elif epic is not None and not epic.is_team:
                out.append((epic, b))
        return out

    def story(self, sid: str) -> tuple[Block, Block]:
        for epic, b in self.stories():
            if b.id.upper() == sid.upper():
                return epic, b
        raise BacklogError(f"story {sid} not found")

    def all_ids(self) -> set[str]:
        return {b.id.upper() for _, b in self.stories() if b.id}


def sections(body: list[str]) -> list[tuple[str | None, int, int]]:
    """Split a body into (head, start, end) at '#### ' lines (fence aware). start = first line after the head."""
    out: list[tuple[str | None, int, int]] = []
    fence = False
    cur: tuple[str | None, int] = (None, 0)
    for i, ln in enumerate(body):
        if FENCE.match(ln):
            fence = not fence
        m = None if fence else SECTION.match(ln)
        if m:
            out.append((cur[0], cur[1], i))
            cur = (m.group(1).strip(), i + 1)
    out.append((cur[0], cur[1], len(body)))
    return out


def tasks_of(body: list[str]) -> list[dict]:
    """Tasks of a story: number, agent, title, needs, status, and the body line of the heading."""
    out = []
    for head, start, end in sections(body):
        m = TASK_HEAD.match(head) if head else None
        if not m:
            continue
        meta: dict[str, str] = {}
        j = start
        while j < end:
            mm = META.match(body[j])
            if not mm or mm.group(1).lower() not in TASK_KEYS:
                break
            meta[mm.group(1).lower()] = mm.group(2).strip()
            j += 1
        out.append({
            "num": int(m.group(1)), "agent": m.group(2), "title": (m.group(3) or "").strip(),
            "needs": [int(x) for x in re.findall(r"\d+", meta.get("needs", ""))],
            "status": meta.get("status", "todo"), "head_line": start - 1, "meta_end": j,
            "prompt_len": len("\n".join(body[j:end]).strip()),
        })
    return out


def norm_status(v: str) -> str:
    v = v.strip().lower()
    return "dropped" if v == "canceled" else v


def today() -> str:
    return dt.date.today().isoformat()


# ───────────────────────────── meta edits ─────────────────────────────

def set_meta(block: Block, key: str, value: str, keys: list[str]) -> None:
    """Set / replace / remove (value == '') one meta line, keeping canonical order and the blank separator."""
    n = block.meta_end(keys)
    for i in range(n):
        m = META.match(block.body[i])
        assert m
        if m.group(1).lower() == key:
            if value == "":
                del block.body[i]
            else:
                block.body[i] = f"{key}: {value}"
            return
    if value == "":
        return
    pos = 0
    for i in range(n):
        m = META.match(block.body[i])
        assert m
        if keys.index(m.group(1).lower()) < keys.index(key):
            pos = i + 1
    block.body.insert(pos, f"{key}: {value}")
    if n + 1 >= len(block.body) or block.body[n + 1] != "":
        block.body.insert(n + 1, "")


def validate_value(key: str, value: str) -> str:
    if key == "status":
        value = norm_status(value)
        if value not in STATUSES:
            raise BacklogError(f"status must be one of {', '.join(STATUSES)}")
    elif key == "priority" and value:
        value = value.upper()
        if value not in PRIOS:
            raise BacklogError("priority must be P0, P1, P2 or P3 (or empty to clear)")
    elif key == "ran" and value and value not in ("solo", "team"):
        raise BacklogError("ran must be solo or team")
    elif key in ("created", "due", "done") and value and not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        raise BacklogError(f"{key} must be YYYY-MM-DD")
    elif key == "labels":
        value = ", ".join(x.strip() for x in value.split(",") if x.strip())
    return value.replace("\n", " ").strip()


# ───────────────────────────── commands ─────────────────────────────

def story_row(epic: Block, b: Block) -> dict:
    m = b.meta(ITEM_KEYS)
    return {
        "id": b.id, "epic": epic.id, "title": STORY_ID.sub("", b.title, count=1),
        "status": norm_status(m.get("status", "todo")), "priority": m.get("priority", "").upper(),
        "labels": [x.strip() for x in m.get("labels", "").split(",") if x.strip()],
        "archived": b.is_stub(),
    }


def cmd_list(doc: Doc, a: argparse.Namespace) -> int:
    wanted = {s.strip() for s in a.status.split(",")} if a.status else (set(STATUSES) if a.all else set(ACTIVE))
    rows = []
    for epic, b in doc.stories():
        if not b.id:
            continue
        r = story_row(epic, b)
        if r["status"] not in wanted:
            continue
        if a.epic and r["epic"].upper() != a.epic.upper():
            continue
        if a.label and a.label.lower() not in [x.lower() for x in r["labels"]]:
            continue
        if a.priority and r["priority"] != a.priority.upper():
            continue
        rows.append(r)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    for r in rows:
        lab = f"  [{', '.join(r['labels'])}]" if r["labels"] else ""
        print(f"{r['id']:<6} {r['status']:<8} {r['priority'] or '-':<3} {r['title']}{lab}")
    print(f"{len(rows)} stories", file=sys.stderr)
    return 0


def cmd_next(doc: Doc, a: argparse.Namespace) -> int:
    rows = [story_row(e, b) for e, b in doc.stories() if b.id]
    order = {"doing": 0, "todo": 1}
    cands = [(order[r["status"]], PRIOS.index(r["priority"]) if r["priority"] in PRIOS else 9, i, r)
             for i, r in enumerate(rows) if r["status"] in order]
    cands.sort(key=lambda t: t[:3])
    if not cands:
        print("nothing to do: no story is todo or doing")
        return 0
    for *_, r in cands[: a.n]:
        print(f"{r['id']:<6} {r['status']:<6} {r['priority'] or '-':<3} {r['title']}")
    return 0


def read_archive(doc: Doc) -> Doc | None:
    p = doc.path.with_name("backlog-archive.md")
    return Doc.load(p) if p.exists() else None


def cmd_show(doc: Doc, a: argparse.Namespace) -> int:
    epic, b = doc.story(a.id)
    if a.archive:
        arch = read_archive(doc)
        if arch is None:
            raise BacklogError("no backlog-archive.md next to the backlog")
        _, b = arch.story(a.id)
    body = b.body
    if a.task:
        for head, start, end in sections(body):
            m = TASK_HEAD.match(head) if head else None
            if m and int(m.group(1)) == a.task:
                print(f"#### {head}")
                print("\n".join(body[start:end]).strip())
                return 0
        raise BacklogError(f"{b.id} has no task {a.task}")
    print("\n".join(b.lines()).rstrip("\n"))
    if b.is_stub() and not a.archive:
        print(f"\n(archived story: `python3 backlog.py show {b.id} --archive` prints the full brief)")
    return 0


def cmd_set(doc: Doc, a: argparse.Namespace) -> int:
    _, b = doc.story(a.id)
    for pair in a.pairs:
        if "=" not in pair:
            raise BacklogError(f"expected key=value, got {pair!r}")
        key, value = pair.split("=", 1)
        key = key.strip().lower()
        if key not in ITEM_KEYS:
            raise BacklogError(f"unknown field {key!r}; fields: {', '.join(ITEM_KEYS)}")
        value = validate_value(key, value)
        set_meta(b, key, value, ITEM_KEYS)
        if key == "status":
            if value == "done" and not b.meta(ITEM_KEYS).get("done"):
                set_meta(b, "done", today(), ITEM_KEYS)
            elif value != "done":
                set_meta(b, "done", "", ITEM_KEYS)
    doc.save()
    m = b.meta(ITEM_KEYS)
    print(f"{b.id}: " + ", ".join(f"{k}={m[k]}" for k in ITEM_KEYS if k in m))
    return 0


def cmd_task(doc: Doc, a: argparse.Namespace) -> int:
    _, b = doc.story(a.id)
    ts = [t for t in tasks_of(b.body) if t["num"] == a.num]
    if not ts:
        raise BacklogError(f"{b.id} has no task {a.num}")
    t = ts[0]
    status = ""
    for pair in a.pairs:
        key, _, value = pair.partition("=")
        if key.strip().lower() != "status" or value.strip().lower() not in TASK_STATUSES:
            raise BacklogError(f"only status={'|'.join(TASK_STATUSES)} can be set on a task")
        status = value.strip().lower()
    # rewrite the task meta (needs first, then status; status omitted when todo, like the app does)
    head = t["head_line"]
    needs_line = next((b.body[i] for i in range(head + 1, t["meta_end"]) if b.body[i].lower().startswith("needs:")), None)
    new_meta = ([needs_line] if needs_line else []) + ([f"status: {status}"] if status != "todo" else [])
    old = t["meta_end"] - (head + 1)
    b.body[head + 1: head + 1 + old] = new_meta
    nxt = head + 1 + len(new_meta)
    if nxt < len(b.body) and b.body[nxt] != "" and new_meta:
        b.body.insert(nxt, "")
    doc.save()
    print(f"{b.id} task {a.num}: status={status}")
    return 0


def cmd_tick(doc: Doc, a: argparse.Namespace) -> int:
    _, b = doc.story(a.id)
    spans = [(s, e) for h, s, e in sections(b.body) if h and re.match(r"(done when|definition of done|dod|acceptance criteria)$", h, re.I)]
    if not spans:
        raise BacklogError(f"{b.id} has no 'Done when' section")
    idx = [i for s, e in spans for i in range(s, e) if CHECK.match(b.body[i])]
    want = range(1, len(idx) + 1) if a.which == ["all"] else [int(x) for x in a.which]
    for n in want:
        if not 1 <= n <= len(idx):
            raise BacklogError(f"{b.id} has {len(idx)} checks, no check {n}")
        b.body[idx[n - 1]] = CHECK.sub(r"\g<1>x\g<3>", b.body[idx[n - 1]], count=1)
    doc.save()
    ticked = sum(1 for i in idx if CHECK.match(b.body[i]).group(2) != " ")  # type: ignore[union-attr]
    print(f"{b.id}: {ticked}/{len(idx)} checks ticked")
    return 0


def all_known_ids(doc: Doc) -> set[str]:
    ids = doc.all_ids()
    arch = read_archive(doc)
    if arch:
        ids |= arch.all_ids()
    return ids


def next_story_id(doc: Doc, epic_id: str) -> str:
    pre, n = epic_id.upper(), 0
    for sid in all_known_ids(doc):
        m = re.fullmatch(r"([A-Z]+)(\d+)", sid)
        if m and m.group(1) == pre:
            n = max(n, int(m.group(2)))
    return f"{pre}{n + 1}"


def trim_end(b: Block) -> None:
    while b.body and b.body[-1] == "":
        b.body.pop()
    b.body.append("")


def cmd_add(doc: Doc, a: argparse.Namespace) -> int:
    epics = [e for e in doc.epics() if e.id.upper() == a.epic.upper()]
    if not epics:
        raise BacklogError(f"epic {a.epic} not found (backlog.py add-epic {a.epic.upper()} 'Title')")
    epic = epics[0]
    status = validate_value("status", a.status)
    sid = next_story_id(doc, epic.id)
    meta = [f"status: {status}"]
    if a.priority:
        meta.append(f"priority: {validate_value('priority', a.priority)}")
    if a.labels:
        meta.append(f"labels: {validate_value('labels', a.labels)}")
    meta.append(f"created: {today()}")
    blk = Block(3, f"{sid} · {a.title}", f"### {sid} · {a.title}")
    blk.body = [*meta, "", "#### Goal", a.goal or "TODO", "", "#### Context", "TODO", "",
                "#### Done when", "- [ ] TODO", "", "#### Verify", "TODO", ""]
    i = doc.blocks.index(epic) + 1
    while i < len(doc.blocks) and doc.blocks[i].level == 3:
        i += 1
    if i > 0:
        trim_end(doc.blocks[i - 1])
    doc.blocks.insert(i, blk)
    doc.save()
    print(f"{sid} added to epic {epic.id}")
    return 0


def cmd_add_epic(doc: Doc, a: argparse.Namespace) -> int:
    eid = a.id.upper()
    if not re.fullmatch(r"[A-Z]+", eid):
        raise BacklogError("epic id is letters only (A, B, ..., AB)")
    if any(e.id.upper() == eid for e in doc.epics()):
        raise BacklogError(f"epic {eid} already exists")
    blk = Block(2, f"{eid} · {a.title}", f"## {eid} · {a.title}")
    blk.body = ["status: todo", *([f"goal: {a.goal}"] if a.goal else []), ""]
    if doc.blocks:
        trim_end(doc.blocks[-1])
    doc.blocks.append(blk)
    doc.save()
    print(f"epic {eid} added")
    return 0


def cmd_stats(doc: Doc, a: argparse.Namespace) -> int:
    per: dict[str, dict[str, int]] = {}
    for epic, b in doc.stories():
        if b.id:
            d = per.setdefault(epic.title, {})
            st = story_row(epic, b)["status"]
            d[st] = d.get(st, 0) + 1
    if a.json:
        print(json.dumps(per, ensure_ascii=False, indent=2))
        return 0
    total: dict[str, int] = {}
    for name, d in per.items():
        done = d.get("done", 0) + d.get("dropped", 0)
        print(f"{name:<44} {done}/{sum(d.values())} finished  " + " ".join(f"{k}={v}" for k, v in d.items() if k not in ARCHIVABLE))
        for k, v in d.items():
            total[k] = total.get(k, 0) + v
    print("total: " + ", ".join(f"{k}={total.get(k, 0)}" for k in STATUSES))
    return 0


# lint ----------------------------------------------------------------

def cmd_lint(doc: Doc, a: argparse.Namespace) -> int:
    errors: list[str] = []
    warns: list[str] = []
    text = doc.render()
    if sum(1 for ln in text.split("\n") if FENCE.match(ln)) % 2:
        errors.append("file: odd number of ``` fences (headings after the open fence are not parsed)")
    team_ids = [m.group(1) for b in doc.team() if (m := AGENT_HEAD.match(b.title))]
    if len(set(team_ids)) != len(team_ids):
        errors.append("team: duplicate agent ids")
    for b in doc.team():
        if not b.meta(AGENT_KEYS).get("description"):
            warns.append(f"team @{b.title.split()[0].lstrip('@')}: no description (agents are picked from it)")
    seen_e: set[str] = set()
    for e in doc.epics():
        if not e.id:
            errors.append(f"epic '{e.title}': no id (## A · Title)")
        elif e.id.upper() in seen_e:
            errors.append(f"epic {e.id}: duplicate id")
        seen_e.add(e.id.upper())
        st = norm_status(e.meta(EPIC_KEYS).get("status", ""))
        if st and st not in STATUSES:
            errors.append(f"epic {e.id}: bad status {st!r}")
    seen: set[str] = set()
    arch = read_archive(doc)
    arch_ids = arch.all_ids() if arch else set()
    for epic, b in doc.stories():
        sid = b.id
        if not sid:
            errors.append(f"story '{b.title}' (epic {epic.id}): no id (### A1 · Title)")
            continue
        if sid.upper() in seen:
            errors.append(f"{sid}: duplicate id")
        seen.add(sid.upper())
        if not re.fullmatch(re.escape(epic.id) + r"\d+", sid, re.I) and epic.id.upper() != "X":
            warns.append(f"{sid}: id does not start with its epic id {epic.id}")
        m = b.meta(ITEM_KEYS)
        st = norm_status(m.get("status", ""))
        if "status" not in m:
            errors.append(f"{sid}: no 'status:' line right under the heading")
        elif st not in STATUSES:
            errors.append(f"{sid}: bad status {st!r}")
        if m.get("priority") and m["priority"].upper() not in PRIOS:
            errors.append(f"{sid}: bad priority {m['priority']!r}")
        if m.get("ran") and m["ran"] not in ("solo", "team"):
            errors.append(f"{sid}: ran must be solo or team")
        if st == "done" and not m.get("done"):
            warns.append(f"{sid}: status done but no 'done:' date")
        if st != "done" and m.get("done"):
            warns.append(f"{sid}: 'done:' date on a story that is {st}")
        if b.is_stub():
            if arch is not None and sid.upper() not in arch_ids:
                errors.append(f"{sid}: archived stub but the story is missing from backlog-archive.md")
            continue
        ts = tasks_of(b.body)
        nums = [t["num"] for t in ts]
        if len(set(nums)) != len(nums):
            errors.append(f"{sid}: duplicate task numbers")
        for t in ts:
            if team_ids and t["agent"] not in team_ids:
                errors.append(f"{sid} task {t['num']}: agent @{t['agent']} is not in the team")
            for n in t["needs"]:
                if n not in nums or n >= t["num"]:
                    errors.append(f"{sid} task {t['num']}: needs {n}, which is not an earlier task")
            if t["status"] not in TASK_STATUSES:
                errors.append(f"{sid} task {t['num']}: bad status {t['status']!r}")
            if st in ("todo", "doing") and t["prompt_len"] < 40:
                warns.append(f"{sid} task {t['num']}: prompt shorter than 40 characters")
        if st in ("todo", "doing"):
            secs = {h.lower(): "\n".join(b.body[s:e]).strip() for h, s, e in sections(b.body) if h}
            if not secs.get("goal"):
                warns.append(f"{sid}: brief has no Goal")
            if not any(re.match(r"done when|definition of done|dod|acceptance criteria", k) and re.search(r"\[[ xX]\]", v) for k, v in secs.items()):
                warns.append(f"{sid}: no '- [ ]' check under Done when")
            if not secs.get("verify"):
                warns.append(f"{sid}: no Verify section")
            if any("TODO" == v.strip() for v in secs.values()):
                warns.append(f"{sid}: brief still contains a TODO placeholder")
    for msg in errors:
        print(f"error: {msg}")
    for msg in warns:
        print(f"warn:  {msg}")
    print(f"{len(errors)} errors, {len(warns)} warnings, {len(seen)} stories")
    return 1 if errors or (a.strict and warns) else 0


# archive -------------------------------------------------------------

def make_stub(b: Block) -> Block:
    keep = [ln for ln in b.body[: b.meta_end(ITEM_KEYS)]]
    stub = Block(3, b.title, b.head)
    stub.body = [*keep, ""]
    intro: list[str] = []
    fence = False
    for ln in b.body[len(keep):]:
        if FENCE.match(ln):
            fence = not fence
        if not fence and ln.startswith("#### "):
            break
        intro.append(ln)
    text = "\n".join(intro).strip()
    if text and len(text) <= STUB_INTRO_MAX and not text.startswith(">"):
        stub.body += [*text.split("\n"), ""]
    stub.body += [STUB_MARK, ""]
    return stub


def cmd_archive(doc: Doc, a: argparse.Namespace) -> int:
    keep = {e.upper() for e in a.keep_epic}
    arch_path = doc.path.with_name("backlog-archive.md")
    arch = Doc.load(arch_path) if arch_path.exists() else Doc(arch_path, f"{ARCHIVE_HEADER}\n# Backlog archive\n", doc.eol)
    have = arch.all_ids()
    moved: list[tuple[Block, Block, Block]] = []  # (epic, original, stub)
    for epic, b in doc.stories():
        st = norm_status(b.meta(ITEM_KEYS).get("status", ""))
        if b.id and st in ARCHIVABLE and not b.is_stub() and epic.id.upper() not in keep:
            moved.append((epic, b, make_stub(b)))
    for epic, orig, _ in moved:
        if orig.id.upper() in have:
            print(f"warning: {orig.id} already in the archive, keeping the archived copy", file=sys.stderr)
            continue
        if not any(x.level == 2 and x.id.upper() == epic.id.upper() for x in arch.blocks):
            h = Block(2, epic.title, epic.head)
            h.body = [*epic.body[: epic.meta_end(EPIC_KEYS)], ""]
            if arch.blocks:
                trim_end(arch.blocks[-1])
            elif not arch.pre or arch.pre[-1] != "":
                arch.pre.append("")
            arch.blocks.append(h)
        idx = max(i for i, x in enumerate(arch.blocks) if x.level == 2 and x.id.upper() == epic.id.upper())
        while idx + 1 < len(arch.blocks) and arch.blocks[idx + 1].level == 3:
            idx += 1
        trim_end(arch.blocks[idx])
        copy = Block(orig.level, orig.title, orig.head)
        copy.body = list(orig.body)  # a real copy: orig is turned into a stub below
        arch.blocks.insert(idx + 1, copy)
    by_id = {x.id.upper(): x for x in arch.blocks if x.level == 3}
    for _, orig, _ in moved:  # safety: every archived body must be byte for byte in the archive
        got = by_id.get(orig.id.upper())
        if got is None or "\n".join(got.lines()).strip("\n") != "\n".join(orig.lines()).strip("\n"):
            raise BacklogError(f"refusing to write: {orig.id} differs in the archive")
    before = len(doc.render().encode())
    for _, orig, stub in moved:
        orig.body = stub.body
    print(f"stories archived: {len(moved)}")
    print(f"backlog.md: {before} -> {len(doc.render().encode())} bytes")
    if a.dry_run:
        print("dry run: nothing written")
        return 0
    if moved:
        arch.save()
        doc.save()
        print("written.")
    return 0


# export-agents ---------------------------------------------------------

def agent_file(b: Block) -> tuple[str, str]:
    m = AGENT_HEAD.match(b.title)
    aid, name = (m.group(1), m.group(2).strip()) if m else (re.sub(r"\W+", "-", b.title.lstrip("@")), b.title)
    meta = b.meta(AGENT_KEYS)
    fm = ["---", f"name: {aid}", f"description: {meta.get('description') or name}"]
    if meta.get("tools"):
        fm.append(f"tools: {meta['tools']}")
    if meta.get("model"):
        fm.append(f"model: {meta['model']}")
    prompt = "\n".join(b.body[b.meta_end(AGENT_KEYS):]).strip() or f"You are {name}."
    return aid, "\n".join(fm) + "\n---\n\n" + prompt + "\n"


def cmd_export_agents(doc: Doc, a: argparse.Namespace) -> int:
    agents = doc.team()
    if not agents:
        raise BacklogError("the backlog has no '## @team' section")
    root = Path(a.dir) if a.dir else (HERE.parent / ".claude" / "agents")
    wrote = skipped = 0
    for b in agents:
        aid, content = agent_file(b)
        p = root / f"{aid}.md"
        if p.exists() and p.read_text(encoding="utf-8").replace("\r\n", "\n") == content:
            continue
        if p.exists() and not a.force:
            print(f"differs, skipped: {p} (use --force to overwrite)")
            skipped += 1
            continue
        print(f"{'would write' if a.dry_run else 'write'}: {p}")
        if not a.dry_run:
            root.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8", newline="\n")
        wrote += 1
    print(f"{wrote} written, {skipped} skipped, {len(agents) - wrote - skipped} unchanged")
    return 0


# ───────────────────────────── cli ─────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"backlog.py {__version__}")
    ap.add_argument("--file", default=os.environ.get("BACKLOG_FILE"), help="backlog file (default: backlog.md next to this script)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="list stories")
    p.add_argument("--status", help="comma list, e.g. todo,doing")
    p.add_argument("--all", action="store_true", help="include done and dropped")
    p.add_argument("--epic"); p.add_argument("--label"); p.add_argument("--priority")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("next", help="the story to work on now")
    p.add_argument("-n", type=int, default=1)
    p.set_defaults(fn=cmd_next)

    p = sub.add_parser("show", help="print one story")
    p.add_argument("id"); p.add_argument("--task", type=int); p.add_argument("--archive", action="store_true")
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("set", help="set meta fields: status, priority, labels, est, due, created, done, model, ran, cost")
    p.add_argument("id"); p.add_argument("pairs", nargs="+", metavar="key=value")
    p.set_defaults(fn=cmd_set)

    p = sub.add_parser("task", help="set the status of a task of a story")
    p.add_argument("id"); p.add_argument("num", type=int); p.add_argument("pairs", nargs="+", metavar="status=done")
    p.set_defaults(fn=cmd_task)

    p = sub.add_parser("tick", help="tick Done-when checks")
    p.add_argument("id"); p.add_argument("which", nargs="+", metavar="N|all")
    p.set_defaults(fn=cmd_tick)

    p = sub.add_parser("add", help="add a story with a brief skeleton")
    p.add_argument("title"); p.add_argument("--epic", required=True)
    p.add_argument("--status", default="backlog"); p.add_argument("--priority"); p.add_argument("--labels"); p.add_argument("--goal")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("add-epic", help="add an epic")
    p.add_argument("id"); p.add_argument("title"); p.add_argument("--goal")
    p.set_defaults(fn=cmd_add_epic)

    p = sub.add_parser("stats", help="counts per epic and status")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_stats)

    p = sub.add_parser("lint", help="check the file format and briefs")
    p.add_argument("--strict", action="store_true", help="warnings fail too")
    p.set_defaults(fn=cmd_lint)

    p = sub.add_parser("archive", help="move done / dropped stories to backlog-archive.md, leaving stubs")
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--keep-epic", action="append", default=[], metavar="ID")
    p.set_defaults(fn=cmd_archive)

    p = sub.add_parser("export-agents", help="write the team to .claude/agents/<id>.md")
    p.add_argument("--dir"); p.add_argument("--force", action="store_true"); p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_export_agents)
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass
    a = build_parser().parse_args(argv)
    try:
        doc = Doc.load(Path(a.file) if a.file else HERE / "backlog.md")
        return a.fn(doc, a)
    except BacklogError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
