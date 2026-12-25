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
        self.assertEqual(run("init", self.lib, "--example", "creator")[0], 0)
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
        self.assertEqual(run("init", self.tmp / "plain")[0], 0)
        for p in json.loads((L.ASSETS / "examples.json").read_text("utf-8"))["examples"]:
            self.assertEqual(run("init", self.tmp / p, "--example", p)[0], 0)

    def test_init_refuses_used_folder(self):
        self.file("mine.txt")
        self.assertEqual(run("init", self.src)[0], 1)
        self.assertEqual([p.name for p in self.src.iterdir()], ["mine.txt"])
        self.assertEqual(run("init", self.lib)[0], 1)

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
        self.assertEqual(c, 0); self.assertIn("app (package.json)", o); self.assertIn("client_secret.json", o)
        self.assertEqual(before, sorted(str(p) for p in self.src.rglob("*")))

    def test_scan_finds_same_content(self):
        self.file("a.png", b"same"); self.file("b (1).png", b"same"); self.file("c.png", b"diff")
        o = run("scan", self.src)[1]
        self.assertIn("a.png | b (1).png", o); self.assertNotIn("c.png |", o); self.assertNotIn("| c.png", o)

    def test_name_with_ending(self):
        self.do("add", self.file("x.MD"), "--name", "Chapter 1.md")
        self.assertEqual(len(self.names("Chapter 1.md")), 1); self.assertEqual(self.names("md.md"), [])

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
