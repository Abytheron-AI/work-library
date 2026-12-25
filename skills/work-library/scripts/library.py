#!/usr/bin/env python3
"""Work Library: keep every kind of work sorted. Python 3.9+, no packages, no network.

This program never deletes a file. Files are copied. Only files that already lie in the
library's own inbox can be moved, and every change can be undone.
"""
import argparse, csv, datetime as dt, difflib, filecmp, hashlib, io, json, os, re, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
CONFIG = "library.json"
FILE_LIST = "Where files went.csv"
STATUSES = ["Making", "Check", "Idea", "Paused", "Finished", "Published"]
SCRATCH = "Work files (can be deleted)"
SKIP = {"node_modules", ".git", "__pycache__", ".venv", "venv", "env", "site-packages", ".next", ".cache", "$RECYCLE.BIN",
        "System Volume Information", ".Trash", "Library.photoslibrary"}
PROJECT_MARKS = {".git", "package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "composer.json", "Gemfile", ".sln",
                 "requirements.txt", "wrangler.toml", "wrangler.jsonc", "docker-compose.yml"}
SECRET_NAME = re.compile(r"(^\.env)|(^id_(rsa|dsa|ecdsa|ed25519))|\.(pem|key|pfx|p12|kdbx|keystore|jks|ppk)$|client[_-]?secret|"
                         r"credential|passw(or)?d|(^|[ _.-])(api|access|auth|secret)[ _-]?(key|token)|seed[ _-]?phrase|recovery[ _-]?code|"
                         r"passport|aadhaar|aadhar|(^|[ _-])pan[ _-]?card|social[ _-]?security|driving[ _-]?licen|bank[ _-]?statement", re.I)
SECRET_TEXT = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{24,}|"
                         rb"xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}")
# Used by "safe". The program says what kind of secret it found and where, and never prints the secret.
FINDINGS = [(n, re.compile(p)) for n, p in (
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("AWS key", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("GitHub token", r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    ("AI service key", r"\bsk-[A-Za-z0-9_-]{24,}"),
    ("Slack token", r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}"),
    ("Google key", r"\bAIza[0-9A-Za-z_-]{35}|\bGOCSPX-[A-Za-z0-9_-]{20,}"),
    ("payment key", r"\b[rs]k_(live|test)_[A-Za-z0-9]{16,}"),
    ("bot token", r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    ("Instagram or Facebook token", r"\b(EAA[A-Za-z0-9]{40,}|IGQ[A-Za-z0-9_-]{40,})"),
    ("npm or PyPI token", r"\bnpm_[A-Za-z0-9]{36}|\bpypi-[A-Za-z0-9_-]{50,}"),
    ("login token", r"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}"),
    ("password in a link", r"[a-z][a-z0-9+.-]*://[^\s/:@'\"<>{}$]+:[^\s/@'\"<>{}$]{4,}@"),
    ("written password or key", r"(?i)(api[_-]?key|secret|passw(or)?d|token)[\"']?\s*[:=]\s*[\"'][^\"'\s{}<>$]{12,}[\"']"))]
PERSONAL = [(n, re.compile(p)) for n, p in (
    ("email address", r"\b(?!noreply@)[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|example\.(com|org))[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    ("folder with a person's name", r"(?i)([a-z]:[\\/]+users[\\/]+|/home/|/Users/)(?!you\b|name\b|<)[a-z0-9._-]+"))]
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)


class Problem(Exception):
    """An error the user can act on; shown without a traceback."""


def today():
    return dt.date.today().isoformat()


def clean(name):
    name = BAD_CHARS.sub("-", name).strip().rstrip(". ")
    if not name:
        raise Problem("The name is empty.")
    return ("_" + name if RESERVED.match(name) else name)[:120].rstrip(". ")


def read_text(path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc).replace("\r\n", "\n")
        except UnicodeDecodeError:
            pass


def write_new(path, text):
    """Write a file only if it does not exist yet, so the user's own text always wins."""
    if not path.exists():
        path.write_text(text, encoding="utf-8")


def looks_secret(path):
    if path.suffix.lower() == ".key" and path.stat().st_size > 20000:
        return False  # an Apple Keynote file, not a key
    if SECRET_NAME.search(path.name):
        return True
    try:
        if path.stat().st_size < 1_000_000:
            return bool(SECRET_TEXT.search(path.read_bytes()))
    except OSError:
        pass
    return False


class Library:
    def __init__(self, root):
        self.root = Path(root).resolve()
        f = self.root / CONFIG
        if not f.exists():
            raise Problem(f"No library in {self.root} ({CONFIG} is missing). Start one with: init")
        try:
            self.cfg = json.loads(read_text(f))
            self.folders = self.cfg["folders"]
            self.types = self.cfg["types"]
        except (ValueError, KeyError) as x:
            raise Problem(f"{f} cannot be read: {x}")

    @classmethod
    def find(cls, given=None):
        start = Path(given or os.environ.get("WORK_LIBRARY") or ".").resolve()
        for p in (start, *start.parents):
            if (p / CONFIG).exists():
                return cls(p)
        raise Problem(f"No library found at {start}. Give its folder with --library.")

    def dir(self, key):
        return self.root / self.folders[key]

    def type_dir(self, kind):
        return self.root / self.types[kind]["folder"]

    def type_of(self, path):
        ext = path.suffix.lower()
        return next((t for t, v in self.types.items() if ext in v["extensions"]), None)

    def works(self):
        base = self.dir("works")
        for kind in sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
            for w in sorted(p for p in kind.iterdir() if p.is_dir()):
                yield kind.name, w, about(w)

    def find_work(self, text):
        all_ = [w for _, w, _ in self.works()]
        exact = [w for w in all_ if w.name.lower() == text.lower()]
        hits = exact or [w for w in all_ if text.lower() in w.name.lower()]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise Problem("More than one work fits: " + "; ".join(w.name for w in hits))
        raise Problem(f'No work called "{text}". Make it with: new "{text}" --kind ...')

    def note(self, action, batch, item):
        """Write down one file BEFORE it is touched, so nothing is lost track of if the program is stopped."""
        d = self.root / ".library"
        d.mkdir(exist_ok=True)
        with open(d / "history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "action": action, "batch": batch, **item}, ensure_ascii=False) + "\n")

    def history(self):
        f = self.root / ".library" / "history.jsonl"
        return [json.loads(x) for x in read_text(f).splitlines() if x.strip()] if f.exists() else []

    def places(self):
        """Every filed file as (entry, where it is now). The place is None when it cannot be found."""
        old, names = self.history(), defaultdict(list)
        if any(not Path(i["to"]).exists() for i in old):  # the user moved something by hand
            for d, dirs, files in os.walk(self.root):
                dirs[:] = [x for x in dirs if x != ".library"]
                for f in files:
                    names[f].append(Path(d) / f)
        for i in old:
            to = Path(i["to"])
            if to.exists():
                yield i, to
            elif names[to.name]:
                yield i, names[to.name][0]
            elif not (i["moved"] and Path(i["from"]).exists()):  # otherwise it never left its old place
                yield i, None


def about(work):
    f = work / "ABOUT.md"
    text = read_text(f) if f.exists() else ""
    info = dict(re.findall(r"^- \*\*(.+?):\*\*[ \t]*(.*)$", text, re.M))
    title = re.search(r"^# (.+)$", text, re.M)
    info["title"] = title[1].strip() if title else work.name
    return info


def about_text(title="(name of the work)", what="", status="Idea", source="", nxt=""):
    return (f"# {title}\n\n- **What it is for:** {what}\n- **Status:** {status}\n- **Started:** {today()}\n- **Finished:** \n"
            f"- **Large or working files are in:** {source}\n- **Next step:** {nxt}\n\n## Notes\n\n")


def free_name(folder, name, src=None):
    """A free path in folder. Returns (path, already_there)."""
    p, stem, ext, n = folder / name, Path(name).stem, Path(name).suffix, 2
    while p.exists():
        if src and p.is_file() and filecmp.cmp(src, p, shallow=False):
            return p, True
        p = folder / f"{stem} ({n}){ext}"
        n += 1
    return p, False


# ---------------------------------------------------------------- commands

def cmd_examples(a):
    print("Examples only. Use the words that fit the person.\n")
    for k, v in json.loads(read_text(ASSETS / "examples.json"))["examples"].items():
        print(f"{k:13} {v['for']}\n{'':13} kinds of work: {', '.join(v['kinds'])}" + (f"\n{'':13} inside a job, when needed: {', '.join(v['inside'])}" if v["inside"] else ""))


def cmd_init(a):
    data = json.loads(read_text(ASSETS / "examples.json"))
    if a.example and a.example not in data["examples"]:
        raise Problem("Unknown example. Choose: " + ", ".join(data["examples"]))
    root = Path(a.folder).expanduser().resolve()
    if (root / CONFIG).exists():
        raise Problem(f"{root} is already a library. Nothing was changed.")
    if root.exists() and any(root.iterdir()):
        raise Problem(f"{root} is not empty. Choose a new folder, so your files are not mixed with the library.")
    kinds = [clean(k) for k in a.kinds.split(",") if k.strip()] if a.kinds else data["examples"][a.example]["kinds"] if a.example else []
    folders = {"inbox": "Inbox", "works": "Works"}
    cfg = {"version": 1, "name": a.name or root.name, "folders": folders, "kinds": kinds,
           "types": {t: {"folder": f"Finished/{t}", "extensions": x} for t, x in data["types"].items()},
           "statuses": STATUSES}
    # Only the inbox is made now, because files are dropped there. Every other folder is made with its first file.
    (root / folders["inbox"]).mkdir(parents=True)
    (root / CONFIG).write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    write_new(root / ".gitignore", "# A library holds private work, so git ignores all of it.\n# Publish single projects from their own folders instead.\n*\n")
    write_new(root / "START HERE.md", f"""# {cfg['name']}

Two ways to find something:

- **By work:** `{folders['works']}`, then the kind of work, then the job. Everything for one job is together.
- **By file type:** `Finished`, then the type, for example Videos or Images. It holds the finished files of every job.

Looking for a file by its old place? Open `{FILE_LIST}`. It shows for every file where it was and where it is now.

A folder appears when its first file arrives. If a folder is not there, there is nothing to put in it yet.

| Folder | What goes in |
|---|---|
| {folders['inbox']} | Drop anything here. It is sorted later |
| {folders['works']} | One folder for each job |
| Finished | Finished files, sorted by type |

## Rules

1. Every new job gets its own folder in `{folders['works']}`. Two jobs are never mixed.
2. No empty folders. A folder is made when there is a file for it.
3. Names: date, what it is, version. Example: `{today()} Product video - final.mp4`
4. Only good versions go into `Finished`. Tests stay in "{SCRATCH}" inside the job.
5. Old project folders stay where they are. Programs and websites can stop working when files move.
6. No passwords, keys, bank papers or ID papers in here.
7. A copy on another drive or in a private cloud, every week.
""")
    refresh(Library(root))
    print(f"Library made: {root}")


def cmd_new(a):
    lib = Library.find(a.library)
    base = lib.dir("works")
    kinds = list(dict.fromkeys([*(p.name for p in (base.iterdir() if base.is_dir() else ()) if p.is_dir()), *lib.cfg.get("kinds", [])]))
    kind = next((k for k in kinds if k.lower() == a.kind.lower()), None)
    if not kind:
        near = difflib.get_close_matches(a.kind.lower(), [k.lower() for k in kinds], 1, .8)
        if near and not a.new_kind:
            raise Problem(f'"{a.kind}" looks like "{next(k for k in kinds if k.lower() == near[0])}". Use that name, or add --new-kind if it is really a new one.')
        kind = clean(a.kind)
    w = base / kind / clean(f"{a.date or today()} {a.title}")
    if w.exists():
        raise Problem(f"{w} already exists.")
    w.mkdir(parents=True)  # only ABOUT.md goes in; "add" makes each folder with its first file
    (w / "ABOUT.md").write_text(about_text(a.title, a.what, a.status, a.source, a.next), encoding="utf-8")
    refresh(lib)
    print(f"Work made: {w}")


def place(lib, src, folder, name, action, batch, move=False, apply=True):
    dst, there = free_name(folder, name, src)
    if there:
        print(f"  already there: {dst.relative_to(lib.root)}")
        return 0
    if not apply:
        print(f"  {src}\n    -> {dst.relative_to(lib.root)} ({'moves' if move else 'copy, the old file stays'})")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    lib.note(action, batch, {"from": str(src), "to": str(dst), "moved": move})
    (shutil.move if move else shutil.copy2)(str(src), str(dst))
    if not dst.exists() or not move and not filecmp.cmp(src, dst, shallow=False):
        raise Problem(f"{dst.name} was not written correctly. The old file is still in {src.parent}.")
    print(f"  {'moved' if move else 'copied'}: {src.name} -> {dst.relative_to(lib.root)}")
    return 1


def drop_empty(lib, folder):
    """Remove a folder, and the ones above it, when they became empty. A folder with anything inside stays."""
    while lib.root in folder.parents and folder != lib.dir("inbox"):
        try:
            folder.rmdir()  # works on empty folders only
        except OSError:
            return
        folder = folder.parent


def dated(src, title=None):
    if title:
        if src.suffix and title.lower().endswith(src.suffix.lower()):
            title = title[:-len(src.suffix)]  # "--name cover.png" and "--name cover" mean the same
        name = clean(title) + src.suffix.lower()
    else:
        name = clean(src.stem) + src.suffix
    if re.match(r"\d{4}-\d{2}(-\d{2})?\b", name):
        return name
    return f"{dt.date.fromtimestamp(src.stat().st_mtime).isoformat()} {name}"


def cmd_add(a):
    lib, n, todo, batch = Library.find(a.library), 0, [], dt.datetime.now().isoformat()
    if a.name and len(a.files) > 1:
        raise Problem("--name works with one file only.")
    work = lib.find_work(a.work) if a.work else None
    for f in a.files:
        src = Path(f).expanduser().resolve()
        if not src.is_file():
            print(f"  not a file, skipped: {f}")
            continue
        if looks_secret(src) and not a.not_secret:
            print(f"  SKIPPED, may hold a password, key or ID: {src.name}. Ask the user first.")
            continue
        kind = a.type or lib.type_of(src)
        if kind and kind not in lib.types:
            raise Problem(f'No type "{kind}". There is: {", ".join(lib.types)}')
        if not kind and not work:
            print(f"  no folder for {src.suffix or 'this kind of file'}, skipped: {src.name}. Use --type or --work.")
            continue
        name = dated(src, a.name)
        to = [lib.type_dir(kind)] if kind and (not work or a.finished) else []
        if work:
            to.append(work / (a.sub or kind or SCRATCH))
        # a file from the inbox leaves it with the last step
        todo += [(src, t, name, t == to[-1] and lib.dir("inbox") in src.parents) for t in to]
    need = sum(src.stat().st_size for src, t, name, move in todo if not move and not free_name(t, name, src)[1])
    free = shutil.disk_usage(lib.root).free
    if a.apply and need > free - 500_000_000:
        raise Problem(f"The copies need {size(need)}, but only {size(free)} is free. Nothing was changed.")
    for src, t, name, move in todo:
        n += place(lib, src, t, name, "add", batch, move, a.apply)
        if a.apply:
            drop_empty(lib, src.parent)
    if not a.apply:
        print(f"Space: the copies need {size(need)}. Free now {size(free)}, afterwards {size(max(0, free - need))}.")
        if need > free - 500_000_000:
            print("NOT ENOUGH SPACE for this plan. Choose fewer files or another drive.")
        elif free - need < max(10e9, need):
            print("SPACE GETS LOW. Tell the user before asking for a yes.")
        print(f"PLAN ONLY, nothing was changed. {n} step(s). Show this to the user. After their yes, run it again with --apply.")
        return
    if n:
        refresh(lib)
    print(f"{n} file(s) added.")


def inbox_files(lib):
    box = lib.dir("inbox")
    return [p for p in sorted(box.rglob("*")) if p.is_file() and not p.name.startswith(".") and p.name.lower() not in ("desktop.ini", "thumbs.db")] if box.is_dir() else []


def cmd_sort(a):
    lib, n, stay, batch = Library.find(a.library), 0, 0, dt.datetime.now().isoformat()
    for src in inbox_files(lib):
        kind = lib.type_of(src)
        if looks_secret(src) or not kind:
            print(f"  stays, {'unknown kind of file' if kind is None and not looks_secret(src) else 'may hold a password, key or ID'}: {src.name}")
            stay += 1
            continue
        n += place(lib, src, lib.type_dir(kind), dated(src), "sort", batch, move=True, apply=a.apply)
        if a.apply:
            drop_empty(lib, src.parent)
    if a.apply:
        refresh(lib)
        print(f"{n} moved, {stay} need a decision.")
    else:
        print(f"PLAN ONLY, nothing was changed. {n} can be sorted, {stay} need a decision. Show this to the user. After their yes, run it again with --apply.")


def cmd_where(a):
    """Find a file by its old name, its new name or its old folder."""
    lib, word, n, seen = Library.find(a.library), a.text.lower(), 0, set()
    for i, now in lib.places():
        if word in i["from"].lower() or word in Path(i["to"]).name.lower():
            n += 1
            seen.add(now)
            print(f"- {Path(i['from']).name}\n    now:    {now.relative_to(lib.root) if now else 'NOT FOUND, last seen in ' + i['to']}\n    before: {i['from']} ({'moved' if i['moved'] else 'copied'} on {i['when'][:10]})")
    for d, dirs, files in os.walk(lib.root):
        dirs[:] = [x for x in dirs if x != ".library"]
        for f in files:
            if word in f.lower() and Path(d) / f not in seen:
                n += 1
                print(f"- {f}\n    now:    {(Path(d) / f).relative_to(lib.root)}")
    print(f"{n} found.")


def cmd_undo(a):
    lib = Library.find(a.library)
    old = lib.history()
    if not old:
        raise Problem("Nothing to undo.")
    steps = old if a.all else [i for i in old if i["batch"] == old[-1]["batch"]]
    show, back = a.all and not a.apply, 0
    for i in reversed(steps):
        src, dst = Path(i["from"]), Path(i["to"])
        if not dst.exists():
            if not (i["moved"] and src.exists()):
                print(f"  not in its place any more, left alone: {dst.name}")
            continue
        # A moved file goes back to its old folder. A copy is put aside, never deleted; its original never left.
        target, _ = free_name(*((src.parent, src.name) if i["moved"] else (lib.root / ".library" / "undone", dst.name)))
        print(f"  {dst.relative_to(lib.root)} -> {target}")
        back += 1
        if not show:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(target))
            drop_empty(lib, dst.parent)
    if show:
        print(f"PLAN ONLY, nothing was changed. {back} file(s) would go back. Show this to the user. After their yes, run it again with --apply.")
        return
    with open(lib.root / ".library" / "history-undone.jsonl", "a", encoding="utf-8") as f:
        f.writelines(json.dumps(i, ensure_ascii=False) + "\n" for i in steps)
    keep = [] if a.all else [i for i in old if i["batch"] != old[-1]["batch"]]
    (lib.root / ".library" / "history.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in keep), encoding="utf-8")
    refresh(lib)
    print(f"Undone: {'everything' if a.all else 'the last step, ' + old[-1]['action'] + ' from ' + old[-1]['when']}, {back} file(s).")
    if a.all:
        print("Still there: the library folder and the job folders with their ABOUT.md notes. Copies are in .library/undone.")


def size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else "less than 1 MB"


def cmd_scan(a):
    root = Path(a.folder).expanduser().resolve()
    if not root.is_dir():
        raise Problem(f"{root} is not a folder.")
    ext = {e: t for t, es in json.loads(read_text(ASSETS / "examples.json"))["types"].items() for e in es}
    per, sizes, secrets, same, equal, seq, projects, big = defaultdict(Counter), Counter(), [], defaultdict(list), defaultdict(list), [], [], []
    for d, dirs, files in os.walk(root):
        here = Path(d)
        rel = here.relative_to(root)
        marks = PROJECT_MARKS & set(files + dirs)
        if marks and here != root:
            projects.append(f"{rel} ({sorted(marks)[0]})")
        dirs[:] = sorted(x for x in dirs if x not in SKIP and not (here / x).is_symlink())
        files.sort()  # the same order on every computer
        top = rel.parts[0] if rel.parts else "(loose files)"
        if sum(bool(re.search(r"\d{3,}\.\w+$", f)) for f in files) > 50:
            seq.append(f"{rel}: {len(files)} numbered files")
        for f in files:
            p = here / f
            try:
                if p.is_symlink():
                    continue
                s = p.stat().st_size
            except OSError:
                continue
            per[top][ext.get(p.suffix.lower(), "Other")] += 1
            sizes[top] += s
            if SECRET_NAME.search(f):
                secrets.append(str(rel / f))
            if 0 < s < 50_000_000:
                equal[s].append(p)
            else:
                same[s, f.lower()].append(str(rel / f))
            if s > 200_000_000:
                big.append((s, str(rel / f)))
    print(f"# {root}\nRead only. Nothing was changed. Free on this drive: {size(shutil.disk_usage(root).free)}\n\n## Folders")
    for t, n in sizes.most_common():
        print(f"- {t}: {size(n)}; " + ", ".join(f"{k} {v}" for k, v in per[t].most_common(6)))
    def part(title, rows):
        if rows:
            print(f"\n## {title}")
            print("\n".join(f"- {r}" for r in rows[:a.limit]) + (f"\n- and {len(rows) - a.limit} more" if len(rows) > a.limit else ""))
    part("Projects: do not move these", projects)
    twins = defaultdict(list)
    for s, ps in equal.items():
        for p in ps if len(ps) > 1 else ():
            try:
                twins[s, hashlib.sha256(p.read_bytes()).digest()].append(str(p.relative_to(root)))
            except OSError:
                pass
    part("Exactly the same content", [" | ".join(v) for v in twins.values() if len(v) > 1])
    part("Same name and size, maybe copies", [" | ".join(v) for v in same.values() if len(v) > 1])
    part("Many numbered files, often pictures made for a video", seq)
    part("Very large files", [f"{size(s)} {p}" for s, p in sorted(big, reverse=True)])
    part("Names that look private: leave these out", secrets)


def cmd_check(a):
    lib, notes = Library.find(a.library), []
    ok = lib.cfg.get("statuses", STATUSES)
    for kind, w, i in lib.works():
        if not (w / "ABOUT.md").exists():
            notes.append(f"{w.name}: ABOUT.md is missing")
        elif i.get("Status") not in ok:
            notes.append(f'{w.name}: status "{i.get("Status", "")}" is not one of {", ".join(ok)}')
        elif i["Status"] in ("Making", "Check") and not i.get("Next step"):
            notes.append(f"{w.name}: no next step")
    known = {CONFIG, "START HERE.md", FILE_LIST}
    notes += [f"Cannot find {Path(i['to']).name}. It was filed in {Path(i['to']).parent}. It came from {i['from']}" for i, now in lib.places() if not now]
    loose = [p.name for p in lib.root.iterdir() if p.is_file() and p.name not in known and not p.name.startswith(".")]
    if loose:
        notes.append("Loose files at the top: " + ", ".join(loose[:8]))
    n = len(inbox_files(lib))
    if n:
        notes.append(f"Inbox: {n} file(s) to sort")
    for d, dirs, files in os.walk(lib.root):
        if not dirs and not files and Path(d) != lib.dir("inbox"):
            notes.append(f"Empty folder, can go: {Path(d).relative_to(lib.root)}")
        dirs[:] = [x for x in dirs if x not in SKIP and x != ".library"]
        notes += [f"May be private: {(Path(d) / f).relative_to(lib.root)}" for f in files if looks_secret(Path(d) / f)]
    b = last_backup(lib)
    if not b or (dt.date.today() - b).days > 7:
        notes.append(f"Last backup: {b or 'never'}")
    free = shutil.disk_usage(lib.root).free
    if free < 10e9:
        notes.append(f"Only {size(free)} free on this drive")
    print("\n".join(f"- {x}" for x in notes) or "Everything is in order.")


def git(root, *a):
    try:
        r = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def cmd_safe(a):
    """Look for secrets before a folder is shared or published."""
    root = Path(a.folder).expanduser().resolve()
    if not root.is_dir():
        raise Problem(f"{root} is not a folder.")
    bad, rules = set(), FINDINGS + ([] if a.allow_personal else PERSONAL)
    if a.words:
        words = [w.strip() for w in read_text(Path(a.words)).splitlines() if w.strip()]
        rules = rules + [("private word", re.compile("|".join(map(re.escape, words)), re.I))] if words else rules
    def look(where, line):
        for kind, rule in rules:
            if rule.search(line):
                bad.add(f"{where}: {kind}")
    def look_name(name):
        n = name.replace("\\", "/").rsplit("/", 1)[-1]
        if SECRET_NAME.search(n) and not re.search(r"\.(example|sample|template)$", n):
            bad.add(f"{name}: file name of a secret")
    def look_patch(label, text):
        name = "?"
        for line in text.splitlines():
            if line.startswith("+++ "):
                name = line[6:].strip('"') if line[4:] != "/dev/null" else "?"
                if name != "?":
                    look_name(name)
            elif line.startswith("+"):
                look(f"{name} ({label})", line[1:])
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed is None:
        if (root / ".git").exists():
            raise Problem("git did not answer, so the history cannot be checked. Not safe to publish yet.")
        names = [str((Path(d) / f).relative_to(root)) for d, dirs, fs in os.walk(root) for f in fs]
    else:
        names = [n for n in listed.split("\0") if n]
    for n in names:
        p = root / n
        look_name(n)
        look(n, n)
        if p.is_symlink() or not p.is_file():
            continue
        try:
            raw = p.read_bytes()
        except OSError:
            bad.add(f"{n}: could not be read, so it was not checked")
            continue
        for i, line in enumerate(raw.decode("utf-8" if b"\0" not in raw[:4096] else "latin-1", "replace").splitlines(), 1):
            look(f"{n} line {i}" if b"\0" not in raw[:4096] else n, line)
    past = 0
    if listed is not None:
        look_patch("ready to commit", git(root, "diff", "--cached", "--no-color", "--no-ext-diff", "--text") or "")
        if git(root, "rev-parse", "--verify", "HEAD") is not None:
            log = git(root, "log", "--all", "--format=", "-p", "-m", "--no-color", "--no-ext-diff", "--text")
            who = git(root, "log", "--all", "--format=%H%x00%an <%ae>%x00%cn <%ce>%x00%B%x01")
            if log is None or who is None:
                raise Problem("The git history could not be read. Not safe to publish yet.")
            look_patch("in the history", log)
            for c in filter(None, (x.strip() for x in who.split("\x01"))):
                past += 1
                h, _, rest = c.partition("\0")
                for line in re.split(r"[\0\n]", rest):
                    look(f"commit {h[:8]} (author or message)", line)
    if bad:
        print("NOT SAFE. Do not publish.\n" + "\n".join(f"- {b}" for b in sorted(bad)))
        print("\nA secret that was ever online must be cancelled at its service. Deleting it from the file is not enough.")
        raise Problem(f"{len(bad)} finding(s).")
    print(f"No secrets found in {len(names)} file(s) and {past} commit(s). A person should still look once before publishing.")


def last_backup(lib):
    f = lib.root / ".library" / "last-backup.txt"
    try:
        return dt.date.fromisoformat(f.read_text(encoding="utf-8").strip()[:10])
    except (OSError, ValueError):
        return None


def cmd_backup(a):
    lib, to = Library.find(a.library), Path(a.to).expanduser().resolve()
    if to == lib.root or lib.root in to.parents:
        raise Problem("The backup cannot be inside the library.")
    if not to.is_dir():
        raise Problem(f"{to} is not there. Is the drive plugged in?")
    if to.stat().st_dev == lib.root.stat().st_dev and not a.same_drive:
        raise Problem("This is the same drive as the library. If it breaks, both copies are gone. Choose another drive.")
    base, old, n, kept = to / f"{clean(lib.cfg['name'])} backup", None, 0, 0
    old = base / "_older versions" / dt.datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    todo = []
    for d, dirs, files in os.walk(lib.root):
        dirs[:] = [x for x in dirs if not (Path(d) / x).is_symlink()]
        for f in files:
            s = Path(d) / f
            if s.is_symlink():
                continue
            t, st = base / s.relative_to(lib.root), s.stat()
            if not t.exists() or t.stat().st_size != st.st_size or abs(t.stat().st_mtime - st.st_mtime) > 2:
                todo.append((s, t, st.st_size))
    need, free = sum(x[2] for x in todo), shutil.disk_usage(to).free
    if need > free * .98:
        raise Problem(f"The backup needs {size(need)}, but only {size(free)} is free. Nothing was copied.")
    for s, t, z in todo:
        if t.exists():  # keep the older version, so a damaged file cannot replace a good one
            k = old / t.relative_to(base)
            k.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(t), str(k))
            kept += 1
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, t)
        if t.stat().st_size != z:
            raise Problem(f"{t} was not copied completely.")
        n += 1
    (lib.root / ".library").mkdir(exist_ok=True)
    (lib.root / ".library" / "last-backup.txt").write_text(dt.datetime.now().isoformat(timespec="minutes"), encoding="utf-8")
    refresh(lib)
    print(f"Backup finished: {n} new or changed file(s), {size(need)}, {kept} older version(s) kept.\n{base}")


def refresh(lib):
    """Bring the list of old and new places up to date."""
    f, filed = lib.root / FILE_LIST, list(lib.places())
    if filed or f.exists():
        cell = lambda s: "'" + s if s[:1] in "=+-@" else s  # Excel must not run a file name as a formula
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows([["When", "File", "Now in", "Was in before", "How"], *(
            [i["when"][:10], cell(Path(i["to"]).name), cell(p.parent.relative_to(lib.root).as_posix()) if p else "NOT FOUND", i["from"], "moved" if i["moved"] else "copied, the old file was not touched"] for i, p in reversed(filed))])
        try:
            f.write_text(buf.getvalue(), encoding="utf-8-sig")
        except PermissionError:
            print(f'"{FILE_LIST}" is open in another program. Close it, and it is brought up to date with the next change.')


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Keep every kind of work sorted. Never deletes a file.")
    c = p.add_subparsers(dest="cmd", required=True)
    def sub(name, fn, text, lib=True):
        s = c.add_parser(name, help=text, description=text)
        s.set_defaults(fn=fn)
        if lib:
            s.add_argument("--library", help="folder of the library (default: this folder, or WORK_LIBRARY)")
        return s
    sub("examples", cmd_examples, "show example kinds of work, for ideas", False)
    s = sub("scan", cmd_scan, "look at a messy folder, change nothing", False)
    s.add_argument("folder"); s.add_argument("--limit", type=int, default=15)
    s = sub("safe", cmd_safe, "look for secrets before publishing a folder", False)
    s.add_argument("folder"); s.add_argument("--words", help="file with private words, one on each line"); s.add_argument("--allow-personal", action="store_true", help="do not report email addresses and personal folders")
    s = sub("init", cmd_init, "make a new library", False)
    s.add_argument("folder"); s.add_argument("--example", help="start with the kinds of work of an example"); s.add_argument("--name")
    s.add_argument("--kinds", help="own kinds of work, separated by commas")
    s = sub("new", cmd_new, "make the folder for a new job")
    s.add_argument("title"); s.add_argument("--kind", required=True); s.add_argument("--new-kind", action="store_true"); s.add_argument("--what", default="")
    s.add_argument("--status", default="Idea", choices=STATUSES); s.add_argument("--source", default=""); s.add_argument("--next", default=""); s.add_argument("--date")
    s = sub("add", cmd_add, "show where files would go; --apply copies them")
    s.add_argument("files", nargs="+"); s.add_argument("--work"); s.add_argument("--sub", help="folder inside the work"); s.add_argument("--type"); s.add_argument("--name")
    s.add_argument("--finished", action="store_true", help="also copy to the file type folder"); s.add_argument("--not-secret", action="store_true", help="only after the user said the file is not private"); s.add_argument("--apply", action="store_true", help="do it; without this only the plan is shown")
    s = sub("sort", cmd_sort, "show where inbox files go; --apply moves them"); s.add_argument("--apply", action="store_true")
    s = sub("where", cmd_where, "find a file by its old or new name, or its old folder"); s.add_argument("text")
    s = sub("undo", cmd_undo, "take back the last step"); s.add_argument("--all", action="store_true", help="put every file back, as it was before the library"); s.add_argument("--apply", action="store_true", help="needed with --all, after the user saw the plan")
    sub("check", cmd_check, "list what needs attention")
    s = sub("backup", cmd_backup, "copy the library to another drive"); s.add_argument("--to", required=True); s.add_argument("--same-drive", action="store_true")
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except (Problem, OSError) as x:
        print(f"Stopped: {x}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
