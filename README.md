![Pencil drawing that moves: a messy pile of files, a plan with a Yes button, then every file flies into its folder. The passwords stay out. At the end everything goes back into the pile.](docs/work-library.gif)

# Work Library

**A skill that teaches your AI assistant to sort your files, carefully.** It looks at the mess, shows you a plan, asks, and then files everything by job. You can find every file again, and you can put everything back.

There is no app to open. You just talk to the AI assistant you already use.

## What it looks like

> **You:** My files are a mess. Can you help me sort them?
>
> **Assistant:** I looked at your Downloads folder and changed nothing. I see two jobs, a summer video and a cookbook. This is my plan:
>
> | File | Goes to | New name |
> |---|---|---|
> | IMG_4471.png | Summer video / Images | Summer video cover |
> | final final 2.mp4 | Summer video / Videos | Summer video - final |
> | cover new new.png | Family cookbook / Images | Cookbook cover |
>
> `passwords.txt` stays out, because it looks private. Your old files stay where they are. Is this right, or should something go to a different place?
>
> **You:** Yes, but call the last one "Front page".

Other things you can say:

- *"This is the final version, file it."*
- *"Where did my logo go?"*
- *"Undo that."* or *"Put everything back as it was."*
- *"Start a new job for the winter video."*

## Before and after

```text
Downloads                          My Library
├── IMG_4471.png                   ├── Works
├── final final 2.mp4              │   ├── Videos
├── cover new new.png              │   │   └── 2026-06-01 Summer video
└── passwords.txt                  │   │       ├── ABOUT.md
                                   │   │       ├── Images
                                   │   │       └── Videos
                                   │   └── Books
                                   │       └── 2026-06-01 Family cookbook
                                   │           ├── ABOUT.md
                                   │           └── Images
                                   ├── Finished
                                   │   └── Videos
                                   ├── Inbox
                                   └── Where files went.csv
```

This is only an example. **Your library will look different, because it grows with your work.** The assistant uses your own words and language, and there are no empty folders: "Audio" appears with your first audio file.

Everything for one job is together in `Works`. Finished files of all jobs are also in `Finished`, sorted by type.

## Install

Work Library is a normal skill folder in the open [Agent Skills](https://agentskills.io) format. It works with AI assistants that can read skills and run a small script on your computer, for example Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and OpenCode.

**With one command** (needs Node.js). It asks which assistant you use:

```text
npx skills add Abytheron-AI/work-library
```

**In Claude Code, as a plugin:**

```text
/plugin marketplace add Abytheron-AI/work-library
/plugin install work-library@abytheron
```

**By hand, for any assistant:** download this repository and copy the folder `skills/work-library` into the skills folder of your assistant. Its help page shows where that is.

You need Python 3.9 or newer. There is nothing else to install. Then tell your assistant: *"Help me sort my files."*

## It is careful with your files

- **It asks first.** You see where each file is now and where it will go, and how much space it needs. You can correct it. Nothing happens before your yes.
- **You can always find a file.** A list shows the old and the new place of every file.
- **You can go back.** Undo the last step, or put everything back as it was before.
- **It never deletes and never overwrites.** Files are copied. Only files in the library's own inbox are moved, and only when you agree.
- **It leaves private files out.** Names and contents that look like passwords, keys or ID papers are stopped.
- **It stays on your computer.** The script does not use the internet. Your assistant sees the file names and texts it works with, as in any chat.

## What is inside

| File | What it does |
|---|---|
| [SKILL.md](skills/work-library/SKILL.md) | The instructions your assistant follows |
| [library.py](skills/work-library/scripts/library.py) | A small script that copies, lists and undoes, so nothing is done by guessing |
| [examples.json](skills/work-library/assets/examples.json) | Ideas for creators, photographers, developers, businesses, students and private use |

It can also copy your library to another drive as a backup, and check a project for passwords and keys before you publish it.

## Help make it better

Ideas, examples for other jobs and bug reports are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. If you found a security problem, see [SECURITY.md](SECURITY.md).

If it helped you, give it a star. That way more people with messy files can find it.

Made by [Abytheron](https://abytheron.com). Free to use under the [MIT licence](LICENSE).
