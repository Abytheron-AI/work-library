import contextlib, io, json, shutil, subprocess, sys, tempfile, unittest, unittest.mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "work-library" / "scripts"))
import library as L


def run(*a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = L.main([str(x) for x in a])
    return code, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.tmp = Path(self.t.name).resolve()
        self.lib = self.tmp / "My Library & Söhne"
        self.assertEqual(run("init", self.lib, "--style", "project", "--names", "date", "--example", "creator", "--inbox")[0], 0)
        self.src = self.tmp / "old"
        self.src.mkdir()

    def tearDown(self):
        self.t.cleanup()

    def file(self, name, data=b"hello"):
        p = self.src / name
        p.write_bytes(data)
        return p

    def do(self, cmd, *a):
        return run(cmd, *a, *(["--apply"] if cmd == "add" else []), "--library", self.lib)

    def names(self, part):
        return sorted(p.name for p in self.lib.rglob("*") if p.is_file() and part in p.name)


class Tests(Base):
    def empty(self):
        return [p.name for p in self.lib.rglob("*") if p.is_dir() and not any(p.iterdir())]

    def test_no_empty_folders(self):
        self.assertEqual([p.name for p in self.lib.iterdir() if p.is_dir()], ["Inbox"])
        self.do("new", "Song", "--kind", "Music"); w = next((self.lib / "Works" / "Music").iterdir())
        self.assertEqual([p.name for p in w.iterdir()], ["ABOUT.md"])
        self.do("add", self.file("a.mp3"), "--work", "Song", "--finished")
        self.assertEqual(sorted(p.name for p in w.iterdir()), ["ABOUT.md", "Audio"])
        self.assertTrue((self.lib / "Finished" / "Audio").is_dir())
        (self.lib / "Inbox" / "b.png").write_bytes(b"b"); self.do("sort", "--apply")
        self.assertEqual(self.empty(), ["Inbox"])
        self.do("undo"); self.do("undo")
        self.assertFalse((self.lib / "Finished").exists()); self.assertFalse((w / "Audio").exists())
        self.assertEqual(self.empty(), [])
        (w / "Audio").mkdir(); self.assertIn("Empty folder", self.do("check")[1])

    def test_space_warning(self):
        f = self.file("a.mp4", b"x" * 2_000_000); use = lambda free: unittest.mock.patch.object(L.shutil, "disk_usage", lambda p: mock_usage(free))
        mock_usage = lambda free: type("U", (), {"free": free})()
        for free, word in ((100e9, "need 2 MB"), (3e9, "SPACE GETS LOW"), (1e6, "NOT ENOUGH")):
            with use(free):
                self.assertIn(word, run("add", f, "--library", self.lib)[1])
        with use(1e6):
            self.assertEqual(self.do("add", f)[0], 1)
        self.assertEqual(self.names("a.mp4"), [])

    def test_all_examples(self):
        self.assertEqual(run("init", self.tmp / "plain", "--style", "type")[0], 0)
        self.assertFalse([p for p in (self.tmp / "plain").iterdir() if p.is_dir()])  # no inbox unless it was wanted
        self.assertEqual(run("sort", "--library", self.tmp / "plain")[0], 0)
        for p in json.loads((L.ASSETS / "examples.json").read_text("utf-8"))["examples"]:
            self.assertEqual(run("init", self.tmp / p, "--style", "project", "--example", p)[0], 0)

    def test_init_refuses_used_folder(self):
        self.file("mine.txt")
        self.assertEqual(run("init", self.src, "--style", "project")[0], 1)
        self.assertEqual([p.name for p in self.src.iterdir()], ["mine.txt"])
        self.assertEqual(run("init", self.lib, "--style", "own")[0], 1)

    def test_job_and_finished(self):
        self.assertEqual(self.do("new", 'Best: "video"?', "--kind", "videos and reels", "--status", "Making")[0], 0)
        f = self.file("clip.mp4")
        c, o = self.do("add", f, "--work", "best", "--name", "Clip - final", "--finished")
        self.assertEqual(c, 0, o)
        self.assertTrue(f.exists())
        self.assertEqual(len(self.names("Clip - final.mp4")), 2)

    def test_unknown_kind_and_work(self):
        self.assertEqual(self.do("new", "X", "--kind", "Videos and reel")[0], 1)
        self.assertEqual(self.do("new", "X", "--kind", "Videos and reel", "--new-kind")[0], 0)
        self.assertEqual(self.do("new", "Y", "--kind", "Bücher")[0], 0)
        self.assertEqual(self.do("add", self.file("a.png"), "--work", "nothing")[0], 1)

    def test_same_name_never_overwrites(self):
        a = self.file("a.png", b"one"); self.do("add", a, "--name", "Logo")
        a.write_bytes(b"two"); self.do("add", a, "--name", "Logo"); self.do("add", a, "--name", "Logo")
        self.assertEqual(sorted(p.read_bytes() for p in self.lib.rglob("*Logo*.png")), [b"one", b"two"])

    def test_private_files_stay_out(self):
        for n, d in ((".env", b"A=1"), ("client_secret_1.json", b"{}"), ("notes.txt", b"-----BEGIN RSA " + b"PRIVATE KEY-----"), ("passport scan.jpg", b"x"), ("t.txt", b"ghp_" + b"a" * 36)):
            o = self.do("add", self.file(n, d))[1]
            self.assertIn("0 file(s) added", o, n)
        self.assertIn("1 file(s) added", self.do("add", self.file("design tokens.png"))[1])
        self.assertIn("1 file(s) added", self.do("add", self.file("passport stamp art.png"), "--not-secret")[1])

    def test_sort_and_undo(self):
        box = self.lib / "Inbox"
        (box / "sub").mkdir(); (box / "sub" / "photo.JPG").write_bytes(b"p"); (box / "x.weird").write_bytes(b"w"); (box / "password.txt").write_bytes(b"s")
        self.assertIn("1 can be sorted", self.do("sort")[1])
        self.assertTrue((box / "sub" / "photo.JPG").exists())
        self.assertIn("1 moved, 2 need", self.do("sort", "--apply")[1])
        self.assertFalse((box / "sub" / "photo.JPG").exists())
        self.assertEqual(self.do("undo")[0], 0)
        self.assertEqual((box / "sub" / "photo.JPG").read_bytes(), b"p")
        self.assertEqual(self.do("undo")[0], 1)

    def snap(self):
        return {str(p.relative_to(self.tmp)): p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}

    def test_plan_changes_nothing(self):
        self.do("new", "Job", "--kind", "Writing"); f = self.file("a.png"); (self.lib / "Inbox" / "b.pdf").write_bytes(b"b")
        before = self.snap()
        c, o = run("add", f, "--work", "Job", "--finished", "--library", self.lib)
        self.assertEqual(c, 0); self.assertIn("PLAN ONLY", o); self.assertIn(str(f), o)
        self.assertIn("PLAN ONLY", self.do("sort")[1])
        self.assertEqual(before, self.snap())

    def test_everything_goes_back(self):
        self.do("new", "Job", "--kind", "Writing")
        box = self.lib / "Inbox"; (box / "sub").mkdir(); (box / "sub" / "b.pdf").write_bytes(b"b"); (box / "c.txt").write_bytes(b"c"); f = self.file("a.png", b"a")
        self.do("add", f, "--work", "Job", "--finished"); self.do("add", box / "c.txt", "--work", "Job", "--finished"); self.do("sort", "--apply")
        self.assertFalse((box / "c.txt").exists()); self.assertFalse((box / "sub").exists())
        before = self.snap()
        self.assertIn("PLAN ONLY", self.do("undo", "--all")[1]); self.assertEqual(before, self.snap())
        c, o = self.do("undo", "--all", "--apply")
        self.assertEqual(c, 0); self.assertIn("Still there", o)
        self.assertEqual((f.read_bytes(), (box / "sub" / "b.pdf").read_bytes(), (box / "c.txt").read_bytes()), (b"a", b"b", b"c"))
        self.assertFalse((self.lib / "Finished").exists())

    def test_undo_never_overwrites(self):
        box = self.lib / "Inbox"; (box / "b.pdf").write_bytes(b"old"); self.do("sort", "--apply"); (box / "b.pdf").write_bytes(b"new")
        self.do("undo")
        self.assertEqual(sorted(p.read_bytes() for p in box.iterdir()), [b"new", b"old"])

    def test_where_finds_old_and_new_place(self):
        f = self.file("holiday.png"); self.do("add", f, "--name", "Beach")
        for word in ("holiday", "beach", "old"):
            o = self.do("where", word)[1]
            self.assertIn(str(f), o); self.assertIn("Beach.png", o)
        self.assertIn(str(f), (self.lib / L.FILE_LIST).read_text("utf-8-sig"))
        p = next(self.lib.rglob("*Beach.png")); q = self.lib / "Works" / p.name; q.parent.mkdir(); p.rename(q)
        self.assertIn(str(Path("Works") / p.name), self.do("where", "holiday")[1]); self.assertNotIn("Cannot find", self.do("check")[1])
        q.rename(self.tmp / "gone.png")
        self.assertIn("NOT FOUND", self.do("where", "holiday")[1]); self.assertIn("Cannot find", self.do("check")[1])

    def test_stopped_halfway_is_still_known(self):
        box = self.lib / "Inbox"; (box / "a.png").write_bytes(b"a"); (box / "b.png").write_bytes(b"b"); real = shutil.move
        def move(s, d):
            if s.endswith("b.png"):
                raise OSError("disk full")
            return real(s, d)
        with unittest.mock.patch.object(L.shutil, "move", move):
            self.assertEqual(self.do("sort", "--apply")[0], 1)
        self.assertIn("Finished", self.do("where", "a.png")[1]); self.assertTrue((box / "b.png").exists())
        self.do("undo"); self.assertEqual((box / "a.png").read_bytes(), b"a"); self.assertEqual((box / "b.png").read_bytes(), b"b")

    def test_undo_copy_deletes_nothing(self):
        f = self.file("a.png", b"z"); self.do("add", f); self.do("undo")
        self.assertTrue(f.exists())
        self.assertEqual(len(list((self.lib / ".library" / "undone").iterdir())), 1)

    def test_backup(self):
        usb = self.tmp / "usb"; usb.mkdir()
        self.assertEqual(self.do("backup", "--to", usb)[0], 1)
        self.assertEqual(self.do("backup", "--to", self.lib / "Inbox")[0], 1)
        self.assertEqual(self.do("backup", "--to", self.tmp / "missing")[0], 1)
        self.do("add", self.file("a.png", b"v1"), "--name", "2026-01-01 A")
        self.assertEqual(self.do("backup", "--to", usb, "--same-drive")[0], 0)
        next(self.lib.rglob("2026-01-01 A.png")).write_bytes(b"version2")
        self.assertEqual(self.do("backup", "--to", usb, "--same-drive")[0], 0)
        self.assertEqual(sorted(p.read_bytes() for p in usb.rglob("2026-01-01 A.png")), [b"v1", b"version2"])
        self.assertNotIn("Last backup: never", self.do("check")[1])

    def test_scan_changes_nothing(self):
        (self.src / "app").mkdir(); (self.src / "app" / "package.json").write_text("{}"); self.file("client_secret.json"); self.file("a.pdf")
        before = sorted(str(p) for p in self.src.rglob("*"))
        c, o = run("scan", self.src)
        self.assertEqual(c, 0); self.assertIn("app/ [code project (package.json)", o); self.assertIn("client_secret.json", o)
        self.assertEqual(before, sorted(str(p) for p in self.src.rglob("*")))

    def test_scan_finds_same_content(self):
        self.file("a.png", b"same"); self.file("b (1).png", b"same"); self.file("c.png", b"diff")
        o = run("scan", self.src)[1]
        self.assertIn("a.png | b (1).png", o); self.assertNotIn("c.png |", o); self.assertNotIn("| c.png", o)

    def test_name_with_ending(self):
        self.do("add", self.file("x.MD"), "--name", "Chapter 1.md")
        self.assertEqual(len(self.names("Chapter 1.md")), 1); self.assertEqual(self.names("md.md"), [])

    def nest(self):
        """Clients with projects inside, a project in a project, a code project and an editing project."""
        r = self.tmp / "All projects"
        for f in ("Client A/Logo job/logo.png", "Client A/Logo job/offer.pdf", "Client A/Logo job/old/logo.png", "Client A/Website/shot.png", "Client A/Website/package.json", "Client A/Website/docs/a.pdf", "Client A/Website/docs/b.png",
                  "Client B/Film/boat.png", "Client B/Film/cut.mp4", "Client B/Film/images/first.png", "Client B/Film/part 2/boat.png", "Client B/Film/part 2/notes.txt", "Client B/Film/part 2/passwords.txt",
                  "Client B/Edit/film.prproj", "Client B/Edit/a.png", "Client B/Edit/b.mp4", "Client B/empty/Images/.keep"):
            (r / f).parent.mkdir(parents=True, exist_ok=True); (r / f).write_text(f)
        (r / "Client B/empty/Images/.keep").unlink()
        return r

    def everything(self, r):
        return {p.relative_to(r).as_posix(): p.read_bytes() if p.is_file() else None for p in r.rglob("*") if ".library" not in p.parts and p.name not in (L.CONFIG, L.FILE_LIST)}

    def test_tidy_inside_each_project(self):
        r = self.nest(); before = self.everything(r)
        self.assertEqual(run("init", r, "--style", "inside")[0], 0)
        c, o = run("tidy", "--by-type", r, "--nested", "--library", r)
        self.assertEqual(c, 0, o); self.assertIn("PLAN ONLY", o); self.assertEqual(before, self.everything(r))
        self.assertEqual(run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)[0], 0)
        now = self.everything(r)
        for f in ("Client A/Logo job/Images/logo.png", "Client A/Logo job/Documents/offer.pdf", "Client A/Logo job/old/logo.png", "Client A/Website/shot.png", "Client A/Website/docs/a.pdf", "Client B/Film/images/first.png",
                  "Client B/Film/Videos/cut.mp4", "Client B/Film/part 2/Images/boat.png", "Client B/Film/part 2/Text/notes.txt", "Client B/Film/part 2/passwords.txt", "Client B/Edit/a.png"):
            self.assertIn(f, now)
        self.assertTrue((r / "Client B/Film/images/boat.png").exists())  # an existing folder is used, whatever its capital letters
        for f, data in now.items():  # nothing ever leaves its own project
            if data: self.assertEqual(Path(f).parts[:2], Path(data.decode()).parts[:2])
        self.assertIn("0 file(s) in 0", run("tidy", "--by-type", r, "--nested", "--library", r)[1])
        self.assertIn("Film", run("where", "cut.mp4", "--library", r)[1])
        self.assertEqual(run("undo", "--all", "--apply", "--library", r)[0], 0)
        self.assertEqual(before, self.everything(r))  # also the folder that was empty before is still there

    def test_tidy_one_project_only(self):
        r = self.nest(); run("init", r, "--style", "inside", "--call", "Images=Fotos")
        run("tidy", "--by-type", "Client B/Film", "--apply", "--library", r)
        self.assertTrue((r / "Client B/Film/Fotos/boat.png").exists()); self.assertTrue((r / "Client B/Film/part 2/boat.png").exists()); self.assertTrue((r / "Client A/Logo job/logo.png").exists())
        self.assertEqual(run("tidy", "--by-type", "Client A/Website", "--library", r)[0], 1); self.assertEqual(run("tidy", "--by-type", self.src, "--library", r)[0], 1)
        self.assertIn("film.prproj", run("tidy", "--by-type", "Client B/Edit", "--library", r)[1])

    def test_style_must_be_chosen(self):
        with self.assertRaises(SystemExit):
            run("init", self.tmp / "x")
        self.assertFalse((self.tmp / "x").exists())

    def test_own_way(self):
        r = self.nest(); before = self.everything(r); run("init", r, "--style", "own")
        self.assertEqual(run("add", r / "Client B/Film/boat.png", "--to", "Photos/2026", "--apply", "--library", r)[0], 0)
        self.assertTrue((r / "Photos/2026/boat.png").exists()); self.assertFalse((r / "Client B/Film/boat.png").exists())
        f = self.file("new.png"); run("add", f, "--to", "Photos", "--apply", "--library", r); self.assertTrue(f.exists())
        for bad in ("../out", "C:/out", "/out"):
            self.assertEqual(run("add", f, "--to", bad, "--library", r)[0], 1, bad)
        run("undo", "--all", "--apply", "--library", r); self.assertEqual(before, self.everything(r))

    def test_by_type(self):
        r = self.tmp / "By type"; run("init", r, "--style", "type"); run("add", self.file("a.png"), "--apply", "--library", r)
        self.assertTrue((r / "Images" / "a.png").exists()); self.assertEqual(run("new", "X", "--kind", "Y", "--library", r)[0], 1)

    def test_similar_names_are_not_a_typo(self):
        for a, b in (("Client A", "Client B"), ("Part 1", "Part 2"), ("Year 2025", "Year 2026")):
            self.assertEqual(self.do("new", "x" + a, "--kind", a)[0], 0); self.assertEqual(self.do("new", "x" + b, "--kind", b)[0], 0, b)

    def test_files_that_belong_together(self):
        r = self.tmp / "p"; r.mkdir()
        for n in ("film.mp4", "film.en.srt", "IMG_1.heic", "IMG_1.MOV", "shot.cr2", "shot.xmp", "alone.srt", "song.mp3"): (r / n).write_text(n)
        for i in range(60): (r / f"frame_{i:04}.png").write_text(str(i))
        run("init", r, "--style", "inside"); o = run("tidy", "--by-type", r, "--apply", "--library", r)[1]
        for n in ("Videos/film.mp4", "Videos/film.en.srt", "Images/IMG_1.heic", "Images/IMG_1.MOV", "Raw photos/shot.xmp", "Text/alone.srt", "Audio/song.mp3", "frame_0007.png"):
            self.assertTrue((r / n).exists(), n)
        self.assertIn("numbered", o)

    def make(self, r, *names):
        for n in names:
            (r / n).parent.mkdir(parents=True, exist_ok=True); (r / n).write_text(n)

    def test_every_kind_of_code_project_stays_whole(self):
        r = self.tmp / "dev"
        marks = {"Android": "build.gradle", "Csharp": "App.csproj", "Make": "Makefile", "PHP": "wp-config.php", "Flutter": "pubspec.yaml", "Docker": "Dockerfile", "Extension": "manifest.json", "Game": "project.godot",
                 "Unity": "ProjectSettings/x.asset", "Arduino": "blink.ino", "Old git": ".git/HEAD", "Mono": "apps/web/index.js", "Platform": "services/web/index.js", "Web": "index.html", "Python": "main.py", "Notebook": "a.ipynb", "Latex": "thesis.tex",
                 "Premiere": "cut.prproj", "House": "house.dwg", "Macros": "report.xlsm", "Go": "GO.MOD"}
        for n, m in marks.items():
            self.make(r, f"{n}/{m}", f"{n}/a.png", f"{n}/b.pdf", f"{n}/assets/c.png", f"{n}/assets/d.wav")
        self.make(r, "Holiday/a.png", "Holiday/b.pdf"); before = self.everything(r); run("init", r, "--style", "inside")
        o = run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)[1]; now = self.everything(r)
        self.assertEqual({k: v for k, v in before.items() if not k.startswith("Holiday")}, {k: v for k, v in now.items() if not k.startswith("Holiday")})
        self.assertTrue((r / "Holiday/Images/a.png").exists())
        for n in marks:
            self.assertIn(f"- {n}: ", o); run("tidy", "--by-type", f"{n}/assets", "--apply", "--library", r); run("add", r / n / "assets/c.png", "--to", "Holiday", "--apply", "--library", r)
            self.assertTrue((r / n / "assets/c.png").exists(), n); self.assertTrue((r / n / "assets/d.wav").exists(), n)
        scan = run("scan", r, "--limit", "50")[1]; self.assertIn("[code project (build.gradle)", scan); self.assertIn("ask what it is", scan)
        # "also linked" is for programs and loose scripts, never for a code project
        run("tidy", "--by-type", "Android", "--also-linked", "--apply", "--library", r); self.assertTrue((r / "Android/a.png").exists())
        run("tidy", "--by-type", "Python", "--also-linked", "--apply", "--library", r); self.assertTrue((r / "Python/Images/a.png").exists())

    def test_project_in_the_inbox_is_not_taken_apart(self):
        self.make(self.lib / "Inbox", "Site/index.html", "Site/img/a.png", "App/package.json", "App/b.png", "loose.png")
        o = self.do("sort", "--apply")[1]
        for f in ("Site/img/a.png", "App/b.png"): self.assertTrue((self.lib / "Inbox" / f).exists(), o)
        self.assertFalse((self.lib / "Inbox/loose.png").exists()); self.assertIn("1 moved, 2 need", o)

    def test_sort_by_meaning(self):
        r = self.tmp / "books"; self.make(r, "Shop/invoice 1.pdf", "Shop/invoice 2.pdf", "Shop/contract.pdf", "Shop/list.xlsx", "Cafe/invoice 1.pdf"); before = self.everything(r)
        run("init", r, "--style", "inside"); c, o = run("add", r / "Shop/invoice*.pdf", "--to", "Shop", "--sub", "Invoices", "--apply", "--library", r); self.assertEqual(c, 0, o)
        self.assertTrue((r / "Shop/Invoices/invoice 2.pdf").exists()); self.assertTrue((r / "Cafe/invoice 1.pdf").exists())
        (r / "Shop/Invoices/table.xlsx").write_text("later"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        self.assertTrue((r / "Shop/Invoices/table.xlsx").exists()); (r / "Shop/Invoices/table.xlsx").unlink()  # a folder that was made by meaning is not sorted again
        run("undo", "--all", "--apply", "--library", r); self.assertEqual(before, self.everything(r))

    def test_never_by_type_unless_asked(self):
        r = self.tmp / "acc"; self.make(r, "Shop/Invoice 1.pdf", "Shop/invoice 1.xlsx", "Shop/contract.pdf", "Shop/passwords.txt", "Shop/IMG_4.jpg", "Shop/film.mp4", "Shop/film.srt", "Shop/site/package.json")
        before = self.everything(r); run("init", r, "--style", "inside")
        c, o = run("tidy", "Shop", "--apply", "--library", r); self.assertEqual(c, 1); self.assertIn("what each folder is for", o); self.assertEqual(before, self.everything(r))
        self.assertEqual(run("tidy", "Shop", "--nested", "--into", "A=*", "--library", r)[0], 1); self.assertEqual(run("tidy", "Shop", "--into", "../A=*", "--library", r)[0], 1)
        c, o = run("tidy", "Shop", "--into", "2026/Invoices=invoice*", "--into", "Contracts=contract*,passwords*", "--into", "Clips=*.mp4", "--apply", "--library", r); self.assertEqual(c, 0, o)
        for f in ("2026/Invoices/Invoice 1.pdf", "2026/Invoices/invoice 1.xlsx", "Contracts/contract.pdf", "Clips/film.mp4", "Clips/film.srt", "IMG_4.jpg", "passwords.txt", "site/package.json"): self.assertTrue((r / "Shop" / f).exists(), f)
        self.assertIn("not in the plan: IMG_4.jpg", o); self.assertIn("Invoice 1.pdf", run("scan", r)[1])
        run("undo", "--all", "--apply", "--library", r); self.assertEqual(before, self.everything(r))

    def test_many_projects_in_one_short_command(self):
        r = self.tmp / "office"; self.make(r, *(f"{c}/{n}" for c in ("Rose", "Tim") for n in ("invoice 1.pdf", "invoice 1.xlsx", "rent contract.pdf", "scan7.pdf")), "Film/a.mp4", "Film/a.srt", "Film/b.mp3", "App/package.json", "App/a.png"); before = self.everything(r)
        cmd = ["tidy", r, "--for", "Rose", "--for", "Tim", "--into", "Invoices=invoice*", "--into", "Contracts=*contract*", "--for", "Film", "--into", "Footage=*.mp4", "--into", "Music=*.mp3"]
        c, o = run(*cmd); self.assertEqual(c, 0, o); self.assertIn("PLAN ONLY", o); self.assertEqual(sorted(p.name for p in r.iterdir()), ["App", "Film", "Rose", "Tim"])  # a plan leaves nothing behind
        self.assertIn("Invoices (2): invoice 1.pdf; invoice 1.xlsx", o); self.assertIn("not in the plan: scan7.pdf", o)
        c, o = run(*cmd, "--apply"); self.assertEqual(c, 0, o); self.assertIn("9 file(s) moved", o); self.assertIn("nothing is lost", o)
        for f in ("Rose/Invoices/invoice 1.xlsx", "Tim/Contracts/rent contract.pdf", "Film/Footage/a.srt", "Film/Music/b.mp3", "Tim/scan7.pdf"): self.assertTrue((r / f).exists(), f)
        for bad in (["--for", "App", "--into", "A=*"], ["--for", "Rose"], ["--for", "Nobody", "--into", "A=*"], ["--for", "Rose", "--into", "A=*", "--for", "Tim", "--into", "B=*", "--for", "Rose", "--into", "C=*"]): self.assertEqual(run("tidy", r, *bad, "--apply")[0], 1, bad)
        self.assertIn("exactly as it was", run("undo", "--all", "--apply", "--library", r)[1]); self.assertEqual(before, self.everything(r))

    def test_long_lists_are_short(self):
        r = self.tmp / "many"; self.make(r, *(f"Shop/invoice {i}.pdf" for i in range(400))); o = run("tidy", r, "--for", "Shop", "--into", "Invoices=invoice*")[1]
        self.assertIn("and 388 more", o); self.assertLess(len(o), 900); self.assertLess(len(run("scan", r)[1]), 900); self.assertIn("invoice 399.pdf", run("tidy", r, "--for", "Shop", "--into", "Invoices=invoice*", "--full")[1])

    def test_structure_before_and_after(self):
        r = self.nest(); before = self.everything(r); run("init", r, "--style", "inside"); self.assertEqual(run("structure", "--library", r)[0], 1)
        o = run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)[1]; self.assertIn("nothing is lost", o)
        o = run("structure", "--library", r)[1]; self.assertIn("Before (", o); self.assertIn("Now: ", o)
        lib = L.Library(r); self.assertEqual(set(lib.saved("before")["files"]), {k for k, v in before.items() if v is not None}); self.assertIn("Client B/Film/Videos/cut.mp4", lib.saved("after")["files"])
        # later the user renames one file and moves another one by hand: both still find their way home
        (r / "Client B/Film/Videos/cut.mp4").rename(r / "Client B/Film/Videos/best cut.mp4"); (r / "Else").mkdir(); (r / "Client A/Logo job/Documents/offer.pdf").rename(r / "Else/offer.pdf")
        o = run("undo", "--all", "--library", r)[1]; self.assertIn("best cut.mp4", o); self.assertIn("PLAN ONLY", o)
        o = run("undo", "--all", "--apply", "--library", r)[1]; self.assertIn("exactly as it was", o)
        self.assertEqual({**before, "Else": None}, self.everything(r))

    def test_going_back_without_the_history(self):
        r = self.nest(); before = self.everything(r); run("init", r, "--style", "inside"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        (r / ".library/history.jsonl").unlink(); o = run("undo", "--all", "--apply", "--library", r)[1]; self.assertIn("exactly as it was", o)
        self.assertEqual({k: v for k, v in before.items() if v is not None}, {k: v for k, v in self.everything(r).items() if v is not None})

    def test_going_back_says_what_is_missing(self):
        r = self.nest(); run("init", r, "--style", "inside"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        (r / "Client B/Film/Videos/cut.mp4").unlink(); (r / "new.txt").write_text("new"); o = run("undo", "--all", "--apply", "--library", r)[1]
        self.assertIn("NOT in the old place", o); self.assertIn("Client B/Film/cut.mp4", o); self.assertIn("Did not exist before", o); self.assertNotIn("exactly as it was", o)
        run("tidy", "--by-type", r, "--nested", "--apply", "--library", r); self.assertIn("new.txt", L.Library(r).saved("before")["files"])  # a fresh start saves a fresh structure

    def test_learn_a_kind_of_file(self):
        r = self.tmp / "sew"; self.make(r, "Dress/a.pes", "Dress/b.png", "Dress/a.pes2"); self.assertIn(".pes: 1", run("scan", r)[1]); run("init", r, "--style", "inside")
        self.assertEqual(run("learn", ".PES=Sewing patterns", "pes2=images", "--library", r)[0], 0); self.assertEqual(run("learn", "x", "--library", r)[0], 1)
        run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        self.assertTrue((r / "Dress/Sewing patterns/a.pes").exists()); self.assertTrue((r / "Dress/Images/a.pes2").exists())

    def test_folder_was_renamed(self):
        r = self.nest(); before = self.everything(r); run("init", r, "--style", "inside"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        q = self.tmp / "New name"; r.rename(q)
        self.assertIn("cut.mp4", run("where", "cut", "--library", q)[1]); self.assertNotIn("Cannot find", run("check", "--library", q)[1])
        self.assertEqual(run("undo", "--all", "--apply", "--library", q)[0], 0); self.assertEqual(before, self.everything(q))

    def test_user_keeps_working_then_goes_back(self):
        r = self.nest(); run("init", r, "--style", "inside"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        (r / "Client A/Logo job/Images/later.png").write_text("later"); (r / "Client A/Logo job/logo.png").write_text("another")
        run("undo", "--all", "--apply", "--library", r)
        self.assertEqual((r / "Client A/Logo job/Images/later.png").read_text(), "later"); self.assertEqual((r / "Client A/Logo job/logo.png").read_text(), "another")
        self.assertEqual((r / "Client A/Logo job/logo (2).png").read_text(), "Client A/Logo job/logo.png")

    def test_open_file_does_not_stop_the_rest(self):
        r = self.nest(); run("init", r, "--style", "inside"); real = shutil.move
        def move(s, d):
            if s.endswith("boat.png"): raise PermissionError(13, "in use")
            return real(s, d)
        with unittest.mock.patch.object(L.shutil, "move", move):
            c, o = run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        self.assertEqual(c, 0); self.assertIn("maybe it is open", o); self.assertTrue((r / "Client B/Film/boat.png").exists()); self.assertTrue((r / "Client A/Logo job/Images/logo.png").exists())
        self.assertNotIn("Cannot find", run("check", "--library", r)[1])

    def test_change_the_style(self):
        r = self.nest(); before = self.everything(r); run("init", r, "--style", "inside"); run("tidy", "--by-type", r, "--nested", "--apply", "--library", r)
        self.assertEqual(run("init", r, "--style", "own", "--again")[0], 1); run("undo", "--all", "--apply", "--library", r)
        self.assertEqual(run("init", r, "--style", "own", "--again")[0], 0); self.assertEqual(before, self.everything(r))

    def test_no_library_in_a_library_or_code(self):
        r = self.nest(); run("init", r, "--style", "inside")
        self.assertEqual(run("init", r / "Client B", "--style", "inside")[0], 1); self.assertFalse((r / "Client B" / L.CONFIG).exists())
        self.assertEqual(run("init", Path.home(), "--style", "inside")[0], 1)
        q = self.tmp / "code"; q.mkdir(); (q / "package.json").write_text("{}"); self.assertEqual(run("init", q, "--style", "inside")[0], 1)

    def test_library_is_ignored_by_git(self):
        self.assertIn("\n*\n", (self.lib / ".gitignore").read_text("utf-8"))

    def test_safe_finds_every_kind_and_shows_none(self):
        # Fake values, put together here so that no line of this file looks like a secret.
        fakes = ["gh" + "p_" + "a" * 36, "AK" + "IA" + "B" * 16, "sk" + "-" + "c" * 30, "xox" + "b-" + "1" * 12, "AI" + "za" + "d" * 35, "sk" + "_live_" + "e" * 20,
                 "123456789" + ":" + "f" * 35, "https://me:" + "hunter22" + "@host.test/x", "pass" + "word = '" + "g" * 14 + "'", "-----BEGIN " + "PRIVATE KEY-----",
                 "EA" + "A" + "h" * 45, "me" + "@" + "mail.test", "my.noreply" + "@" + "mail.test", "C:" + "\\Users\\" + "anna\\x"]
        for i, x in enumerate(fakes):
            d = self.tmp / f"s{i}"; d.mkdir(); (d / "a.txt").write_text("one\n" + x, "utf-8")
            c, o = run("safe", d)
            self.assertEqual(c, 1, i); self.assertIn("a.txt line 2", o); self.assertNotIn(x, o)
        d = self.tmp / "names"; d.mkdir(); (d / ".env").write_text("A=1")
        self.assertEqual(run("safe", d)[0], 1)
        d = self.tmp / "fine"; d.mkdir(); (d / "a.txt").write_text("The password is in your password manager. token = get()"); (d / ".env.example").write_text("KEY=")
        self.assertEqual(run("safe", d)[0], 0)
        w = self.tmp / "words"; w.write_text("Manager\n")
        self.assertEqual(run("safe", d, "--words", w)[0], 1)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_safe_checks_staged_and_history(self):
        d = self.tmp / "repo"; d.mkdir()
        def g(*a):
            subprocess.run(["git", "-C", str(d), "-c", "user.name=T", "-c", "user.email=t" + "@users.noreply.github.com", "-c", "core.hooksPath=none", *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        g("init"); (d / "a.txt").write_text("fine"); g("add", "."); g("commit", "-m", "one\n\nCo-Authored-By: Helper <noreply" + "@mail.test>")
        self.assertEqual(run("safe", d)[0], 0)
        (d / "a.txt").write_text("gh" + "p_" + "a" * 36); g("add", "."); (d / "a.txt").write_text("fine")
        self.assertIn("ready to commit", run("safe", d)[1])
        g("commit", "-m", "two"); g("add", "."); g("commit", "-m", "three")
        c, o = run("safe", d)
        self.assertEqual(c, 1); self.assertIn("in the history", o)

    def test_check(self):
        self.do("new", "Job", "--kind", "Writing", "--status", "Making"); (self.lib / "loose.txt").write_text("x")
        o = self.do("check")[1]
        self.assertIn("no next step", o); self.assertIn("loose.txt", o)


if __name__ == "__main__":
    unittest.main()
