#!/usr/bin/env python3
"""Work Library: keep every kind of work sorted. Python 3.9+, no packages, no network.

This program never deletes a file. Files from elsewhere are copied, files move only inside the
folder the user asked to arrange, and every change can be undone.
"""
import argparse, csv, datetime as dt, difflib, filecmp, fnmatch, hashlib, io, json, os, re, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
CONFIG = "library.json"
FILE_LIST = "Where files went.csv"
STATUSES = ["Making", "Check", "Idea", "Paused", "Finished", "Published"]
SCRATCH = "Work files (can be deleted)"
LINKED = {".prproj", ".aep", ".drp", ".veg", ".kdenlive", ".fcpxml", ".mlt", ".wfp", ".sesx", ".blend", ".ma", ".mb", ".c4d", ".max", ".3dm", ".gltf", ".indd", ".qxp", ".sla", ".afpub",
          ".als", ".flp", ".rpp", ".aup3", ".ptx", ".cpr", ".tex", ".html", ".htm", ".lrcat", ".dll", ".dwg", ".dxf", ".rvt", ".skp", ".sldasm", ".sldprt", ".slddrw", ".iam", ".ipt", ".f3d",
          ".qgz", ".qgs", ".mxd", ".aprx", ".xlsm", ".xlsb", ".accdb", ".mdb", ".qbw", ".gnucash", ".sdlproj", ".pst", ".ost"}
# Small files that only work next to the file with the same name: subtitles, photo edits, materials, parts of a map.
BESIDE = {".srt", ".vtt", ".ass", ".lrc", ".xmp", ".aae", ".thm", ".mtl", ".cue", ".shx", ".dbf", ".prj", ".cpg", ".sbn", ".sbx"}
SKIP = {"node_modules", ".git", "__pycache__", ".venv", "venv", "env", "site-packages", ".next", ".cache", "$RECYCLE.BIN",
        "System Volume Information", ".Trash", "Library.photoslibrary"}
# One of these names or endings is enough: the folder is a code project and nothing in it moves. Small letters only.
PROJECT_MARKS = {".git", ".hg", ".svn", "package.json", "package-lock.json", "yarn.lock", "pnpm-workspace.yaml", "deno.json", "tsconfig.json", "angular.json", "manifest.json", "node_modules",
                 "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "pipfile", "poetry.lock", "environment.yml", "manage.py", ".venv", "venv", "cargo.toml", "go.mod", "pom.xml",
                 "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "gradlew", "androidmanifest.xml", "composer.json", "artisan", "wp-config.php", "wp-content",
                 "gemfile", "rakefile", "mix.exs", "package.swift", "podfile", "pubspec.yaml", "makefile", "cmakelists.txt", "meson.build", "dockerfile", "docker-compose.yml", "docker-compose.yaml",
                 "compose.yml", "compose.yaml", "wrangler.toml", "wrangler.jsonc", "platformio.ini", "projectsettings", "project.godot"}
PROJECT_ENDS = {".sln", ".slnx", ".csproj", ".vbproj", ".fsproj", ".vcxproj", ".xcodeproj", ".xcworkspace", ".uproject", ".unity", ".ino", ".gemspec", ".cabal", ".tf",
                ".app", ".fcpbundle", ".photoslibrary", ".logicx"}
# Folders with these names mean a code project only when there is code in them.
CODE_FOLDERS = {"src", "apps", "packages", "frontend", "backend", "server", "api", "lib", "libs", "include", "services", "modules", "components", "functions"}
CODE = {".py", ".pyw", ".ipynb", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".php", ".rb", ".go", ".rs", ".java", ".kt", ".swift", ".dart", ".cs", ".vb",
        ".c", ".cc", ".cpp", ".h", ".hpp", ".m", ".r", ".jl", ".lua", ".pl", ".scala", ".ex", ".hs", ".gd", ".sol", ".asm", ".sql", ".sh", ".ps1", ".bat", ".cmd"}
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


def online_only(path):
    """A cloud file that is not on this computer yet. Reading it would start a download."""
    try:
        return bool(getattr(path.stat(), "st_file_attributes", 0) & 0x441000)
    except OSError:
        return False


def looks_secret(path):
    if path.suffix.lower() == ".key" and path.stat().st_size > 20000:
        return False  # an Apple Keynote file, not a key
    if SECRET_NAME.search(path.name):
        return True
    try:
        if path.stat().st_size < 1_000_000 and not online_only(path):
            return bool(SECRET_TEXT.search(path.read_bytes()))
    except OSError:
        pass
    return False


class Library:
    def __init__(self, root, cfg=None):
        self.root, self.new = Path(root).resolve(), bool(cfg)
        f = self.root / CONFIG
        if cfg:  # not written yet: a plan leaves nothing behind
            self.cfg, self.folders, self.types = cfg, cfg["folders"], cfg["types"]
            return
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

    @property
    def style(self):
        return self.cfg.get("style", "project")

    def word(self, kind):
        return self.types[kind].get("word", kind)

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

    def structure(self):
        """The folders and files as they are now, with size and time, so a file is known again after it was moved or renamed."""
        files, folders = {}, []
        for d, dirs, names in os.walk(self.root):
            dirs[:] = sorted(x for x in dirs if x != ".library" and x not in SKIP)
            here = Path(d)
            folders += [(here / x).relative_to(self.root).as_posix() for x in dirs]
            for n in sorted(names):
                p = here / n
                if here == self.root and n in (CONFIG, FILE_LIST):
                    continue
                try:
                    st = p.stat()
                    files[p.relative_to(self.root).as_posix()] = [st.st_size, int(st.st_mtime)]
                except OSError:
                    files[p.relative_to(self.root).as_posix()] = [-1, 0]
        return {"when": dt.datetime.now().isoformat(timespec="seconds"), "files": files, "folders": folders}

    def saved(self, which):
        f = self.root / ".library" / f"structure {which}.json"
        try:
            return json.loads(read_text(f)) if f.exists() else None
        except ValueError:
            return None

    def save(self, which):
        f = self.root / ".library" / f"structure {which}.json"
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(self.structure(), ensure_ascii=False, indent=0), encoding="utf-8")

    def remember(self):
        """Save the structure from before the very first change. Only when nothing is filed yet, so it always shows the old order."""
        if self.style in ("inside", "own") and not self.history():
            f = self.root / ".library" / "structure before.json"
            if f.exists():  # from an earlier time, kept
                f.replace(f.with_name(f"structure before, until {dt.datetime.now():%Y-%m-%d %H%M%S %f}.json"))
            self.save("before")

    def moved_since(self, skip=()):
        """Files that are not in their place from before, as (old place, where the same file is now or None)."""
        before = self.saved("before")
        if not before:
            return []
        now, by = self.structure()["files"], defaultdict(list)
        for p, mark in now.items():
            if p not in before["files"] and p not in skip:
                by[tuple(mark)].append(p)
                by[(*mark, p.rsplit("/", 1)[-1])].append(p)
        out = []
        for p, mark in before["files"].items():
            if p not in now:
                same = by[tuple(mark)]
                named = by[(*mark, p.rsplit("/", 1)[-1])]
                hit = named if len(named) == 1 else same if len(same) == 1 else []
                out.append((p, hit[0] if hit else None))
        found = Counter(q for _, q in out if q)
        return [(p, q if q and found[q] == 1 else None) for p, q in out]

    def note(self, action, batch, item):
        """Write down one file BEFORE it is touched, so nothing is lost track of if the program is stopped."""
        d = self.root / ".library"
        d.mkdir(exist_ok=True)
        with open(d / "history.jsonl", "a", encoding="utf-8") as f:
            rel = lambda p: "./" + Path(p).relative_to(self.root).as_posix() if self.root in Path(p).parents else str(p)
            item = {**item, "from": rel(item["from"]), "to": rel(item["to"]), "made": [rel(p) for p in item["made"]]}
            f.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "action": action, "batch": batch, **item}, ensure_ascii=False) + "\n")

    def history(self):
        f = self.root / ".library" / "history.jsonl"
        out = [json.loads(x) for x in read_text(f).splitlines() if x.strip()] if f.exists() else []
        full = lambda p: str(self.root / p[2:]) if p.startswith("./") else p
        return [{**i, "from": full(i["from"]), "to": full(i["to"]), "made": [full(p) for p in i.get("made", [])]} for i in out]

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


def settings(data, name, style, names="keep", kinds=(), words=None):
    words, before = words or {}, "Finished/" if style == "project" else ""
    return {"version": 2, "name": name, "style": style, "names": names, "rules": [], "folders": {"inbox": "Inbox", "works": "Works"}, "kinds": list(kinds),
            "types": {t: {"folder": before + words.get(t, t), "word": words.get(t, t), "extensions": x} for t, x in data["types"].items()}, "statuses": STATUSES}


def cmd_init(a):
    data = json.loads(read_text(ASSETS / "examples.json"))
    if a.example and a.example not in data["examples"]:
        raise Problem("Unknown example. Choose: " + ", ".join(data["examples"]))
    root = Path(a.folder).expanduser().resolve()
    if (root / CONFIG).exists() and not (a.again and not Library(root).history()):
        raise Problem(f"{root} is already a library. Nothing was changed. To choose another style: undo --all --apply first, then init with --again.")
    above = next((p for p in root.parents if (p / CONFIG).exists()), None)
    if above:
        raise Problem(f"{root} is inside the library {above}. Use that one. Nothing was changed.")
    here = a.style in ("inside", "own")  # these two may work in a folder that is already in use
    if a.style == "inside" and not root.is_dir():
        raise Problem(f"{root} is not a folder. Give the folder that holds the projects.")
    if not here and root.exists() and any(p.name not in (CONFIG, FILE_LIST, "START HERE.md", ".library", ".gitignore", "Inbox") for p in root.iterdir()):
        raise Problem(f"{root} is not empty. Choose a new folder, so your files are not mixed with the library.")
    if root.is_dir() and code_project(root):
        raise Problem(f"{root} is a code project. Moving its files would break it. Nothing was changed.")
    if root == Path.home() or root.parent == root:
        raise Problem("A whole home folder or drive is too much. Choose one folder in it.")
    kinds = [clean(k) for k in a.kinds.split(",") if k.strip()] if a.kinds else data["examples"][a.example]["kinds"] if a.example else []
    words = {}
    for pair in filter(None, (a.call or "").split(",")):
        k, _, w = pair.partition("=")
        t = next((t for t in data["types"] if t.lower() == k.strip().lower()), None)
        if not t or not w.strip():
            raise Problem(f'"{pair.strip()}" is not clear. Write for example "Images=Photos". There is: {", ".join(data["types"])}')
        words[t] = clean(w)
    cfg = settings(data, a.name or root.name, a.style, a.names, kinds, words)
    folders = cfg["folders"]
    # An inbox is made only for a user who wants one. Every other folder is made with its first file.
    (root if here or not a.inbox else root / folders["inbox"]).mkdir(parents=True, exist_ok=True)
    (root / CONFIG).write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    if not here:
        write_new(root / ".gitignore", "# A library holds private work, so git ignores all of it.\n# Publish single projects from their own folders instead.\n*\n")
        how = (f"- **By work:** `{folders['works']}`, then the kind of work, then the job. Everything for one job is together.\n" if a.style == "project"
               else "- **By file type:** one folder for each type, for example Images or Videos.\n")
        example = f"{today()} Product video - final.mp4" if a.names == "date" else "Product video - final.mp4"
        write_new(root / "START HERE.md", f"""# {cfg['name']}

How to find something:

{how}- **By its old place:** open `{FILE_LIST}`. It shows for every file where it was and where it is now.

A folder appears when its first file arrives. If a folder is not there, there is nothing to put in it yet.
New files can wait in a folder called `{folders['inbox']}`. They are sorted later.

## Rules

1. {'Two jobs are never mixed in one folder.' if a.style == 'project' else 'Each file lies in the folder of its type.'}
2. No empty folders.
3. Names look like this: `{example}`
4. Projects with code, and files that belong to an editing program, stay where they are. They can stop working when files move.
5. No passwords, keys, bank papers or ID papers in here.
6. A copy on another drive or in a private cloud, every week.
""")
    print(f"Ready: {root} (style: {a.style}, names: {a.names})")


def marked(folder):
    """The name in this folder that shows it is a code project, or None."""
    if folder.suffix.lower() in PROJECT_ENDS:
        return folder.name
    try:
        return next((n for n in sorted(os.listdir(folder)) if n.lower() in PROJECT_MARKS or Path(n).suffix.lower() in PROJECT_ENDS), None)
    except OSError:
        return None


def code_project(folder):
    """The first folder with code marks, looking at this folder and the ones above it."""
    return next((p for p in (folder, *folder.parents) if p != Path.home() and p.parent != p and marked(p)), None)


def has_code(folder, deep=3):
    for d, dirs, files in os.walk(folder):
        if marked(Path(d)) or any(Path(f).suffix.lower() in CODE for f in files):
            return True
        dirs[:] = [] if len(Path(d).relative_to(folder).parts) >= deep else dirs
    return False


def what_is(folder):
    """What a folder is, before anything in it may move: ("code" | "program" | "scripts", the name that shows it), or None.

    code: nothing in it moves, ever. program: a program remembers where its files are.
    scripts: has files with code but no clear mark. Both stay too, until the user has said what the folder is."""
    mark = marked(folder)
    if mark:
        return "code", mark
    try:
        items = sorted(folder.iterdir())
    except OSError:
        return None
    for p in items:
        if p.name.lower() in CODE_FOLDERS and p.is_dir() and has_code(p):
            return "code", p.name
    for kind, ends in (("program", LINKED), ("scripts", CODE)):
        for p in items:
            if p.suffix.lower() in ends and p.is_file():
                return kind, p.name
    return None


SAY = {"code": "code project, not touched ({})", "program": "not touched, {} may need its files where they are, also in the folders inside",
       "scripts": "not touched, has code or scripts ({}). Ask the user what this folder is"}


def keeps(base, folder, itself=True):
    """Is this folder, or one above it below base, something that has to stay whole? Returns (folder, kind, name) or None."""
    found = [(p, *w) for p in reversed((folder, *folder.parents)) if base in p.parents or itself and p == base == folder for w in [what_is(p)] if w]
    return next((x for x in found if x[1] == "code"), found[0] if found else None)


def inside(base, text):
    """A folder below base, from text such as "Client A/Logo job". Never outside of base."""
    parts = [x for x in re.split(r"[\\/]+", text) if x.strip() not in ("", ".")]
    if not parts or ".." in parts or re.match(r"^([A-Za-z]:|[\\/])", text):
        raise Problem(f'"{text}" is not a folder inside {base}.')
    for x in parts:
        base = base / clean(x)
    return base


def beside(lib, p, files):
    """The type of the file this one belongs to: film.srt or film.en.srt to film.mp4, IMG_1.mov to IMG_1.heic."""
    ext = p.suffix.lower()
    if ext not in BESIDE and ext != ".mov":
        return None
    for q in files:
        if q != p and q.suffix.lower() not in BESIDE and (q.suffix.lower() == ".heic" if ext == ".mov" else True) \
                and (p.stem.lower() == q.stem.lower() or p.stem.lower() == q.name.lower() or ext != ".mov" and p.stem.lower().startswith(q.stem.lower() + ".")):
            return lib.type_of(q)
    return None


class InOrder(argparse.Action):
    """Keeps --for and --into in the order they were written."""
    def __call__(self, parser, ns, value, option=None):
        ns.steps = [*(ns.steps or []), (self.dest, value)]


def few(names, n, full=False):
    """A short list, because long lists cost the user tokens."""
    names = list(names)
    return "; ".join(names if full else names[:n]) + (f"; and {len(names) - n} more" if len(names) > n and not full else "")


def tidy_library(a):
    """The library of the folder that was named. If there is none, the folder itself becomes one with the first --apply."""
    for start in filter(None, (a.library, os.environ.get("WORK_LIBRARY"), a.folders[0], ".")):
        p = Path(start).expanduser().resolve()
        for q in (p, *p.parents) if p.is_dir() else ():
            if (q / CONFIG).exists():
                return Library(q)
    root = Path(a.library or a.folders[0]).expanduser().resolve()
    if not root.is_dir():
        raise Problem(f"{root} is not a folder.")
    if root == Path.home() or root.parent == root:
        raise Problem("A whole home folder or drive is too much. Choose one folder in it.")
    if code_project(root):
        raise Problem(f"{code_project(root)} is a code project. Its files stay where they are.")
    return Library(root, settings(json.loads(read_text(ASSETS / "examples.json")), root.name, "inside"))


def cmd_tidy(a):
    """Sort the loose files of a project into folders inside that same project. Projects are never mixed.

    The assistant says which folders fit each project (--for, --into). Kind of file is never used unless it was asked for (--by-type)."""
    lib, batch, todo, stay = tidy_library(a), dt.datetime.now().isoformat(), [], []
    if lib.style != "inside":
        raise Problem('This library has another style. "tidy" is for the style "inside".')
    if bool(a.steps) == a.by_type:
        raise Problem('First understand what each folder is for, then say which folders fit it: --for "Shop" --into "Invoices=invoice*,bill*" --into "Contracts=contract*". '
                      "Use --by-type only where the kind of file is what matters, for example a film (footage, music, pictures). Nothing was changed.")
    if a.steps and a.nested:
        raise Problem("--nested works only with --by-type. Name each project with --for, because every project needs its own folders.")

    def where(f):
        p = Path(f).expanduser()
        tries = [p] if p.is_absolute() else [Path(a.folders[0]).expanduser().resolve() / f, lib.root / f, Path.cwd() / f]
        top = next((t.resolve() for t in tries if t.is_dir()), tries[-1].resolve())
        if not top.is_dir() or top != lib.root and lib.root not in top.parents:
            raise Problem(f"{f} is not a folder inside {lib.root}.")
        if code_project(top):
            raise Problem(f"{code_project(top)} is a code project. Its files stay where they are.")
        return top

    groups, last = [], None  # [folders, rules]: what goes where in which projects
    for what, x in a.steps or ():
        if what == "for":
            if last != "for":
                groups.append([[], []])
            groups[-1][0].append(where(x))
        else:
            if not groups:
                groups.append([[where(f) for f in a.folders], []])
            to, _, pats = x.partition("=")
            pats = [q.strip().lower() for q in pats.split(",") if q.strip()]
            if not pats:
                raise Problem(f'"{x}" is not clear. Write for example "Invoices=invoice*,bill*".')
            inside(lib.root, to)  # stops at a place outside
            groups[-1][1].append((to, pats))
        last = what
    if any(not rules for _, rules in groups):
        raise Problem("After each --for comes at least one --into.")
    own = {v["word"].lower() for v in lib.types.values()}
    done = {now.parent for _, now in lib.places() if now}  # folders that were filled before, for example "Invoices"
    folders = []
    for top, rules in [(t, rules) for tops, rules in groups for t in tops] or [(where(f), None) for f in a.folders]:
        hold = keeps(lib.root, top)
        if hold and top != lib.root and (hold[1] == "code" or not a.also_linked):
            stay.append(f"{hold[0].relative_to(lib.root)}: " + SAY[hold[1]].format(hold[2]))
            continue
        if not a.nested:
            folders.append((top, rules))
            continue
        for d, dirs, _ in os.walk(top):
            here, keep = Path(d), []
            for x in sorted(dirs):
                p = here / x
                if x in SKIP or x.startswith(".") or p.is_symlink():
                    continue
                w = None if x.lower() in own or p in done else what_is(p)
                if w and (w[0] == "code" or not a.also_linked):
                    stay.append(f"{p.relative_to(lib.root)}: " + SAY[w[0]].format(w[1]))
                elif x.lower() not in own and p not in done:
                    keep.append(x)
            dirs[:] = keep
            folders.append((here, None))
    seen = set()
    for folder, rules in folders:
        if folder in seen:
            raise Problem(f"{folder.name} is in the plan twice. Put all its --into behind one --for.") if rules else Problem(f"{folder.name} was named twice.")
        seen.add(folder)
        rel = "this folder" if folder == lib.root else str(folder.relative_to(lib.root))
        files = [p for p in sorted(folder.iterdir()) if p.is_file() and not p.is_symlink() and not p.name.startswith((".", "~$"))
                 and p.name.lower() not in ("desktop.ini", "thumbs.db") and not (folder == lib.root and p.name in (CONFIG, FILE_LIST))]
        w = what_is(folder) if folder == lib.root else None
        if w and (w[0] == "code" or not a.also_linked):
            stay.append(f"{rel}: the loose files are " + SAY[w[0]].format(w[1]))
            continue
        moves, private, left = [], [], []
        if rules:
            chosen = {p: next((to for to, pats in rules if any(fnmatch.fnmatchcase(p.name.lower(), q) for q in pats)), None) for p in files}
            mains = defaultdict(list)
            for q in files:
                if q.suffix.lower() not in BESIDE:
                    mains[q.stem.lower()].append(q)
                    mains[q.name.lower()].append(q)
            for p in files:  # subtitles and photo edits go where their file goes
                stem = p.stem.lower()
                main = next(iter(mains[stem] or mains[stem.rpartition(".")[0]]), None) if p.suffix.lower() in BESIDE else None
                to = chosen[main] if main else chosen[p]
                if looks_secret(p):
                    private.append(p.name)
                elif to:
                    moves.append((p, inside(folder, to)))
                else:
                    left.append(p.name)
        else:
            frames = Counter(p.suffix.lower() for p in files if re.search(r"\d{3,}$", p.stem))
            frames = {x for x, c in frames.items() if c > 50}
            if frames:
                stay.append(f"{rel}: many numbered {', '.join(sorted(frames))} files, often pictures of one film, they stay together")
            for p in files:
                kind = beside(lib, p, files) or lib.type_of(p)
                if p.suffix.lower() in frames and re.search(r"\d{3,}$", p.stem):
                    continue
                if looks_secret(p):
                    private.append(p.name)
                elif not kind:
                    left.append(p.name)
                else:
                    moves.append((p, folder / lib.word(kind)))
            if len({t for _, t in moves}) < 2 and not a.one_type:
                if moves:
                    stay.append(f"{rel}: only {moves[0][1].name}, already tidy")
                moves = []
        if private:
            stay.append(f"{rel}: may hold a password, key or ID: {few(private, 8, a.full)}")
        if left:
            stay.append(f"{rel}: {'not in the plan' if rules else 'unknown kind of file'}: {few(left, 12, a.full)}")
        if moves:
            todo.append((rel, folder, moves))
    if a.apply and lib.new and todo:
        (lib.root / CONFIG).write_text(json.dumps(lib.cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    n, count = 0, len(lib.structure()["files"]) if a.apply else 0
    for rel, folder, moves in todo:
        print(rel)
        places, went = {}, defaultdict(list)
        for p, to in moves:
            if to not in places:  # an existing folder is used, whatever its capital letters
                places[to] = next((x for x in to.parent.iterdir() if x.name.lower() == to.name.lower() and x.is_dir()), to) if to.parent.is_dir() else to
            to = places[to]
            try:
                ok = place(lib, p, to, dated(p, lib=lib), "tidy", batch, move=True, apply=a.apply, quiet=True)
                n += ok
                if ok:
                    went[to].append(p.name)
                else:
                    stay.append(f"{rel}: {p.name} is already in {to.name}, with the same content")
            except OSError as x:
                stay.append(f"{rel}: {p.name} could not be moved, maybe it is open ({x.strerror})")
        for to, names in went.items():
            print(f"  {to.relative_to(folder)} ({len(names)})" + ("" if a.apply else f": {few(names, 12, a.full)}"))
    if stay:
        print("Stays as it is:\n" + "\n".join(f"- {x}" for x in stay))
    if a.apply:
        refresh(lib)
        now = len(lib.structure()["files"])
        print(f"{n} file(s) moved, each inside its own project. {count} files before, {now} files now" + (", nothing is lost." if now == count else ". THE NUMBERS ARE NOT THE SAME, look at it with: structure"))
    else:
        print(f"PLAN ONLY, nothing was changed. {n} file(s) in {len(todo)} project(s) would move inside their own project. Show this to the user. After their yes, run the same command with --apply.")


def typo(a, b):
    """"Video" and "Videos" may be a typing mistake. "Client A" and "Client B", or "Part 1" and "Part 2", are not."""
    x, y = a.split(), b.split()
    return len(x) != len(y) or all(p == q or min(len(p), len(q)) > 2 and not re.search(r"\d", p + q) for p, q in zip(x, y))


def cmd_new(a):
    lib = Library.find(a.library)
    if lib.style != "project":
        raise Problem('This library has no "Works" folder. A new project folder is made with its first file: add file.png --to "Client A/New project"')
    base = lib.dir("works")
    kinds = list(dict.fromkeys([*(p.name for p in (base.iterdir() if base.is_dir() else ()) if p.is_dir()), *lib.cfg.get("kinds", [])]))
    kind = next((k for k in kinds if k.lower() == a.kind.lower()), None)
    if not kind:
        near = [k for k in difflib.get_close_matches(a.kind.lower(), [k.lower() for k in kinds], 1, .85) if typo(a.kind.lower(), k)]
        if near and not a.new_kind:
            raise Problem(f'"{a.kind}" looks like "{next(k for k in kinds if k.lower() == near[0])}". Use that name, or add --new-kind if it is really a new one.')
        kind = clean(a.kind)
    w = base / kind / clean(f"{a.date or today()} {a.title}" if a.date or lib.cfg.get("names", "date") == "date" else a.title)
    if w.exists():
        raise Problem(f"{w} already exists.")
    w.mkdir(parents=True)  # only ABOUT.md goes in; "add" makes each folder with its first file
    (w / "ABOUT.md").write_text(about_text(a.title, a.what, a.status, a.source, a.next), encoding="utf-8")
    refresh(lib)
    print(f"Work made: {w}")


def place(lib, src, folder, name, action, batch, move=False, apply=True, quiet=False):
    dst, there = free_name(folder, name, src)
    if there:
        if not quiet:
            print(f"  already there: {dst.relative_to(lib.root)}")
        return 0
    if not apply:
        if not quiet:
            print(f"  {src}\n    -> {dst.relative_to(lib.root)} ({'moves' if move else 'copy, the old file stays'})")
        return 1
    if not (lib.root / ".library" / "history.jsonl").exists() or not (lib.root / ".library" / "history.jsonl").stat().st_size:
        lib.remember()
    made = [str(p) for p in (folder, *folder.parents) if not p.exists()]
    folder.mkdir(parents=True, exist_ok=True)
    lib.note(action, batch, {"from": str(src), "to": str(dst), "moved": move, "made": made})
    (shutil.move if move else shutil.copy2)(str(src), str(dst))
    if not dst.exists() or not move and not filecmp.cmp(src, dst, shallow=False):
        raise Problem(f"{dst.name} was not written correctly. The old file is still in {src.parent}.")
    if not quiet:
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


def dated(src, title=None, lib=None):
    if title:
        if src.suffix and title.lower().endswith(src.suffix.lower()):
            title = title[:-len(src.suffix)]  # "--name cover.png" and "--name cover" mean the same
        name = clean(title) + src.suffix.lower()
    else:
        name = clean(src.stem) + src.suffix
    if lib and lib.cfg.get("names", "date") == "keep" or re.match(r"\d{4}-\d{2}(-\d{2})?\b", name):
        return name
    return f"{dt.date.fromtimestamp(src.stat().st_mtime).isoformat()} {name}"


def cmd_add(a):
    lib, n, todo, batch = Library.find(a.library), 0, [], dt.datetime.now().isoformat()
    if a.name and len(a.files) > 1:
        raise Problem("--name works with one file only.")
    if a.work and a.to:
        raise Problem("Use --work or --to, not both.")
    if lib.style in ("inside", "own") and not a.to:
        raise Problem('Say in which folder: --to "Client A/Logo job"')
    work = lib.find_work(a.work) if a.work else inside(lib.root, a.to) if a.to else None
    if work and code_project(work if work.exists() else lib.root):
        raise Problem(f"{work} is a code project. Its files stay where they are.")
    files = []
    for f in a.files:  # "*.pdf" works in every terminal
        p = Path(f).expanduser()
        files += sorted(x for x in p.parent.glob(p.name) if x.is_file()) if re.search(r"[*?]", p.name) and not p.exists() else [p]
    if a.name and len(files) > 1:
        raise Problem("--name works with one file only.")
    files = [f.resolve() for f in files]
    for src in files:
        f = src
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
        name = dated(src, a.name, lib)
        to = [lib.type_dir(kind)] if kind and (not work or a.finished) else []
        if work and a.to and lib.style == "own" and not a.sub:
            to.append(work)  # the user's own way: exactly this folder
        elif work:
            to.append(inside(work, a.sub) if a.sub else work / (lib.word(kind) if kind else SCRATCH))
        # A file that already lies in the place that is being sorted moves with the last step. Everything else is copied.
        base = lib.root if lib.style in ("inside", "own") else lib.dir("inbox")
        moves = base in src.parents
        hold = keeps(base, src.parent, lib.style in ("inside", "own")) if moves else None
        if hold and (hold[1] == "code" or not a.also_linked):
            print(f"  {src.name}: " + SAY[hold[1]].format(hold[2]))
            continue
        if moves:
            left = [q.name for q in src.parent.iterdir() if q not in files and q != src and (q.stem.lower() == src.stem.lower() or q.stem.lower().startswith(src.stem.lower() + "."))
                    and (q.suffix.lower() in BESIDE or src.suffix.lower() in BESIDE)]
            if left:
                print(f"  {src.name} belongs together with {', '.join(left)}. Move them in one step.")
        todo += [(src, t, name, t == to[-1] and moves) for t in to]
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
    whole = {}
    for src in inbox_files(lib):
        hold = keeps(lib.dir("inbox"), src.parent, False)
        if hold:  # a project was dropped here: it is never taken apart
            stay += hold[0] not in whole
            whole[hold[0]] = hold
            continue
        kind = lib.type_of(src)
        if looks_secret(src) or not kind:
            print(f"  stays, {'unknown kind of file' if kind is None and not looks_secret(src) else 'may hold a password, key or ID'}: {src.name}")
            stay += 1
            continue
        n += place(lib, src, lib.type_dir(kind), dated(src, lib=lib), "sort", batch, move=True, apply=a.apply)
        if a.apply:
            drop_empty(lib, src.parent)
    for p, kind, name in whole.values():
        print(f"  stays whole, {p.name}: " + SAY[kind].format(name))
    if a.apply:
        refresh(lib)
        print(f"{n} moved, {stay} need a decision.")
    else:
        print(f"PLAN ONLY, nothing was changed. {n} can be sorted, {stay} need a decision. Show this to the user. After their yes, run it again with --apply.")


def cmd_learn(a):
    """Teach the library kinds of files it does not know: ".pes=Sewing patterns"."""
    lib = Library.find(a.library)
    cfg = json.loads(read_text(lib.root / CONFIG))
    for pair in a.pairs:
        e, _, w = pair.partition("=")
        e = "." + e.strip().lower().lstrip(".*")
        if len(e) < 2 or not w.strip():
            raise Problem(f'"{pair}" is not clear. Write for example ".pes=Sewing patterns".')
        w = clean(w)
        kind = next((k for k, v in cfg["types"].items() if w.lower() in (k.lower(), v.get("word", k).lower())), None)
        for v in cfg["types"].values():
            v["extensions"] = [x for x in v["extensions"] if x != e]
        if not kind:
            kind = w
            cfg["types"][w] = {"folder": ("Finished/" if lib.style == "project" else "") + w, "word": w, "extensions": []}
        cfg["types"][kind]["extensions"].append(e)
        print(f"{e} belongs to {cfg['types'][kind].get('word', kind)} now.")
    (lib.root / CONFIG).write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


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
    if not old and not (a.all and lib.moved_since()):
        raise Problem("Nothing to undo.")
    steps = old if a.all else [i for i in old if i["batch"] == old[-1]["batch"]]
    show, back, made = a.all and not a.apply, 0, []
    sure = {Path(i["to"]).relative_to(lib.root).as_posix() for i in old if i["moved"] and lib.root in Path(i["to"]).parents and Path(i["to"]).exists()}
    known = {str(lib.root / p): lib.root / q for p, q in lib.moved_since(sure) if q} if a.all else {}
    gone, went = set(), defaultdict(list)
    for i in reversed(steps):
        src, dst = Path(i["from"]), Path(i["to"])
        if not dst.exists():
            if i["moved"] and str(src) in known:
                continue  # was renamed or moved by hand later; the structure from before knows it, see below
            if not (i["moved"] and src.exists()):
                print(f"  not in its place any more, left alone: {dst.name}")
            continue
        # A moved file goes back to its old folder. A copy is put aside, never deleted; its original never left.
        target, _ = free_name(*((src.parent, src.name) if i["moved"] else (lib.root / ".library" / "undone", dst.name)))
        went[target.parent].append(dst.name)
        back += 1
        gone.add(dst)
        if not show:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(target))
        made += i.get("made", [str(dst.parent)])
    for src, dst in known.items():
        src = Path(src)
        if dst in gone or not dst.exists() or src.exists():
            continue
        went[src.parent].append(f"{dst.name} (was {src.name}, found with the structure from before)")
        back += 1
        if not show:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
    for d, names in went.items():
        print(f"  back to {'this folder' if d == lib.root else d.relative_to(lib.root) if lib.root in d.parents else d} ({len(names)}): {few(names, 6)}")
    made += [i_made for i in steps for i_made in i.get("made", [])]
    if show:
        print(f"PLAN ONLY, nothing was changed. {back} file(s) would go back. Show this to the user. After their yes, run it again with --apply.")
        return
    for d in sorted(set(made), key=len, reverse=True):  # only folders that this program made, and only when they are empty
        try:
            Path(d).rmdir()
        except OSError:
            pass
    with open(lib.root / ".library" / "history-undone.jsonl", "a", encoding="utf-8") as f:
        f.writelines(json.dumps(i, ensure_ascii=False) + "\n" for i in steps)
    keep = [] if a.all else [i for i in old if i["batch"] != old[-1]["batch"]]
    f = lib.root / ".library" / "history.jsonl"
    f.write_text("".join(x + "\n" for x in [x for x in (read_text(f) if f.exists() else "").splitlines() if x.strip()][:len(keep)]), encoding="utf-8")
    refresh(lib)
    if a.all and lib.saved("before"):
        before, now = lib.saved("before"), lib.structure()
        for d in before["folders"]:
            (lib.root / d).mkdir(parents=True, exist_ok=True)  # also a folder that was empty before
        lost = [p for p in before["files"] if p not in now["files"]]
        other = [p for p, m in before["files"].items() if p in now["files"] and now["files"][p] != m]
        new = [p for p in now["files"] if p not in before["files"]]
        print(f"Compared with the structure from before: {len(before['files']) - len(lost)} of {len(before['files'])} files are in their old place."
              + ("" if lost or other or new else " Everything is exactly as it was."))
        for title, rows in (("NOT in the old place, tell the user", lost), ("Changed since then", other), ("Did not exist before", new)):
            if rows:
                print(f"{title}:\n" + "\n".join(f"  - {x}" for x in rows[:20]) + (f"\n  - and {len(rows) - 20} more" if len(rows) > 20 else ""))
    print(f"Undone: {'everything' if a.all or not old else 'the last step, ' + old[-1]['action'] + ' from ' + old[-1]['when']}, {back} file(s).")
    if a.all:
        print("Still there: the library folder and the job folders with their ABOUT.md notes. Copies are in .library/undone." if lib.style == "project"
              else "Still there: library.json and the hidden .library folder with the notes.")


def cmd_structure(a):
    """Show the folders from before the first change and the folders now."""
    lib = Library.find(a.library)
    before = lib.saved("before")
    if not before:
        raise Problem("Nothing was changed yet, so there is no structure from before.")
    for title, s in ((f"Before ({before['when'][:16].replace('T', ' ')})", before), ("Now", lib.structure())):
        rows = sorted([(tuple(p.split("/")), True) for p in s["folders"]] + [(tuple(p.split("/")), False) for p in s["files"]], key=lambda r: [x.lower() for x in r[0]])
        print(f"\n{title}: {len(s['files'])} files\n" + "\n".join("  " * len(p) + p[-1] + ("/" if d else "") for p, d in rows[:a.limit]) + (f"\n  and {len(rows) - a.limit} more lines, use --limit" if len(rows) > a.limit else ""))


def size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else "less than 1 MB"


def cmd_scan(a):
    root = Path(a.folder).expanduser().resolve()
    if not root.is_dir():
        raise Problem(f"{root} is not a folder.")
    ext = {e: t for t, es in json.loads(read_text(ASSETS / "examples.json"))["types"].items() for e in es}
    per, sizes, secrets, same, equal, seq, projects, big, found, odd = defaultdict(Counter), Counter(), [], defaultdict(list), defaultdict(list), [], [], [], [], Counter()
    for d, dirs, files in os.walk(root):
        here = Path(d)
        rel = here.relative_to(root)
        w = what_is(here)
        if w and w[0] == "code" and not any(x in here.parents for x in found):
            found.append(here)
            projects.append(f"{'THIS WHOLE FOLDER' if here == root else rel} ({w[1]})")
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
            if p.suffix.lower() not in ext and p.suffix.lower() not in CODE and found[-1:] != [here] and not any(x in here.parents for x in found):
                odd[p.suffix.lower() or "(no ending)"] += 1
            if SECRET_NAME.search(f):
                secrets.append(str(rel / f))
            if 0 < s < 50_000_000 and not online_only(p):
                equal[s].append(p)
            else:
                same[s, f.lower()].append(str(rel / f))
            if s > 200_000_000:
                big.append((s, str(rel / f)))
    print(f"# {root}\nRead only, nothing was changed. {sum(sum(c.values()) for c in per.values())} files, {size(sum(sizes.values()))}. Free on this drive: {size(shutil.disk_usage(root).free)}\n\n## Folders, with the files that lie directly in them")
    lines = []
    for d, dirs, files in os.walk(root):
        here = Path(d)
        rel = here.relative_to(root)
        dirs[:] = sorted(x for x in dirs if x not in SKIP and not x.startswith(".") and not (here / x).is_symlink())
        loose = [f for f in sorted(files) if not f.startswith(".") and not (rel == Path(".") and f in (CONFIG, FILE_LIST))]
        w, note, text = what_is(here), "", ""
        if w:
            note = {"code": f" [code project ({w[1]}), nothing in it moves]", "program": f" [belongs to a program ({w[1]}), its files and folders stay]",
                    "scripts": f" [has code or scripts ({w[1]}), ask what it is]"}[w[0]]
            if w[0] == "code" and rel.parts:
                dirs[:] = []
        if len(rel.parts) >= a.depth and dirs:
            note += f" [{len(dirs)} more folder(s) inside]"
            dirs[:] = []
        if loose and not (w and w[0] == "code"):
            shown = [f for f in loose if not SECRET_NAME.search(f)]
            step = max(1, len(shown) // a.names) if len(shown) > a.names else 1
            text = f" {len(loose)} files: " + "; ".join(shown[::step][:a.names]) + (" ... (examples)" if len(shown) > a.names else "")
        elif not loose and not dirs and not w:
            text = " empty"
        lines.append("  " * len(rel.parts) + f"- {here.name}/{note}{text}")
    print("\n".join(lines[:a.limit * 6]) + (f"\n- and {len(lines) - a.limit * 6} more folders, use --limit" if len(lines) > a.limit * 6 else ""))
    def part(title, rows):
        if rows:
            print(f"\n## {title}")
            print("\n".join(f"- {r}" for r in rows[:a.limit]) + (f"\n- and {len(rows) - a.limit} more" if len(rows) > a.limit else ""))
    if len(lines) > a.limit * 6:
        part("Code projects: do not move anything in these", projects)
    part("Kinds of files the script does not know: name them with --into, or ask what they are", [f"{k}: {n}" for k, n in odd.most_common()])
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
    if loose and lib.style not in ("inside", "own"):
        notes.append("Loose files at the top: " + ", ".join(loose[:8]))
    n = len(inbox_files(lib))
    if n:
        notes.append(f"Inbox: {n} file(s) to sort")
    for d, dirs, files in os.walk(lib.root):
        if not dirs and not files and Path(d) != lib.dir("inbox") and lib.style not in ("inside", "own"):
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
    if lib.saved("before"):
        lib.save("after")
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
    s.add_argument("folder"); s.add_argument("--names", type=int, default=15, help="how many file names to show for each folder"); s.add_argument("--limit", type=int, default=15); s.add_argument("--depth", type=int, default=5, help="how many folders deep the tree goes")
    s = sub("safe", cmd_safe, "look for secrets before publishing a folder", False)
    s.add_argument("folder"); s.add_argument("--words", help="file with private words, one on each line"); s.add_argument("--allow-personal", action="store_true", help="do not report email addresses and personal folders")
    s = sub("init", cmd_init, "make a new library", False)
    s.add_argument("folder"); s.add_argument("--style", required=True, choices=["inside", "project", "type", "own"], help="ASK THE USER FIRST. inside: tidy up inside each project; project: a new library by project; type: a new library by file type; own: the user's own way")
    s.add_argument("--inbox", action="store_true", help="also make an Inbox folder, where new files wait until they are sorted (project and type)")
    s.add_argument("--again", action="store_true", help="choose another style; only when nothing is filed or everything was put back")
    s.add_argument("--names", default="keep", choices=["keep", "date"], help="keep the file names, or put the date in front"); s.add_argument("--call", help='own words for the type folders: "Images=Photos,Videos=Films"')
    s.add_argument("--example", help="start with the kinds of work of an example"); s.add_argument("--name")
    s.add_argument("--kinds", help="own kinds of work, separated by commas")
    s = sub("new", cmd_new, "make the folder for a new job")
    s.add_argument("title"); s.add_argument("--kind", required=True); s.add_argument("--new-kind", action="store_true"); s.add_argument("--what", default="")
    s.add_argument("--status", default="Idea", choices=STATUSES); s.add_argument("--source", default=""); s.add_argument("--next", default=""); s.add_argument("--date")
    s = sub("add", cmd_add, "show where files would go; --apply copies them")
    s.add_argument("files", nargs="+"); s.add_argument("--work"); s.add_argument("--sub", help="folder inside the work"); s.add_argument("--type"); s.add_argument("--name")
    s.add_argument("--finished", action="store_true", help="also copy to the file type folder"); s.add_argument("--not-secret", action="store_true", help="only after the user said the file is not private"); s.add_argument("--apply", action="store_true", help="do it; without this only the plan is shown")
    s.add_argument("--to", help='any folder in the library, also nested: "Client A/Logo job"'); s.add_argument("--also-linked", action="store_true", help="only after the user knows that a program may lose its files")
    s = sub("tidy", cmd_tidy, "sort loose files inside their own project; --apply moves them"); s.add_argument("folders", nargs="+", help="the folder with the projects, or one project")
    s.add_argument("--for", dest="for", action=InOrder, metavar="PROJECT", help="the project that the next --into are for; more than one --for in a row share the same folders")
    s.add_argument("--full", action="store_true", help="show every file name"); s.set_defaults(steps=None)
    s.add_argument("--into", dest="into", action=InOrder, metavar="FOLDER=NAMES", help='the folders that fit this project, use it once for each: "Invoices=invoice*,bill*". The first one that fits counts')
    s.add_argument("--by-type", action="store_true", help="folders by kind of file, only where that is what matters, for example a film or a photo job")
    s.add_argument("--nested", action="store_true", help="also every project inside these folders"); s.add_argument("--one-type", action="store_true", help="also folders that hold one type of file only")
    s.add_argument("--also-linked", action="store_true", help="only after the user knows that a program may lose its files"); s.add_argument("--apply", action="store_true")
    s = sub("sort", cmd_sort, "show where inbox files go; --apply moves them"); s.add_argument("--apply", action="store_true")
    s = sub("learn", cmd_learn, "teach it a kind of file it does not know"); s.add_argument("pairs", nargs="+", help='".pes=Sewing patterns"')
    s = sub("where", cmd_where, "find a file by its old or new name, or its old folder"); s.add_argument("text")
    s = sub("structure", cmd_structure, "show the folders before the first change and now"); s.add_argument("--limit", type=int, default=200)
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
