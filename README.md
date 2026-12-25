![Pencil drawing that moves: a messy pile of files, a plan with a Yes button, then every file flies into its folder. The passwords stay out. At the end everything goes back into the pile.](docs/work-library.gif)

# Work Library

**A skill that teaches your AI assistant to sort your files, carefully.** It finds out what each folder is for, asks how you like it, shows you a plan, and only then arranges everything. You can find every file again, and you can put everything back.

There is no app to open. You just talk to the AI assistant you already use.

## What it looks like

> **You:** My projects folder is a mess. Can you help me sort it?
>
> **Assistant:** I looked and changed nothing. I see the bookkeeping of a flower shop, a summer film and a website. How would you like it?
>
> **A.** Keep your projects and tidy up inside each one *(I would take this one)*
> **B.** A new library, sorted by project
> **C.** Your own way: tell me, or show me a folder you like
>
> **You:** A
>
> **Assistant:** This is my plan:
>
> | Project | File | Goes to |
> |---|---|---|
> | Flower shop | invoice march.pdf | Flower shop / Invoices |
> | Flower shop | rent agreement.pdf | Flower shop / Contracts |
> | Summer film | boat.mp4 | Summer film / Footage |
>
> `passwords.txt` stays where it is, because it looks private. The website stays as it is, because moving its files would break it. Is this right, or should something change?
>
> **You:** Yes, but call the folder "Bills".

Other things you can say:

- *"This is the final version, file it."*
- *"Where did my logo go?"*
- *"Undo that."* or *"Put everything back as it was."*
- *"New files came into the summer film, tidy them up."*

## It understands before it sorts

It does not throw all PDFs into one folder and all images into another. It first finds out what a folder is for, and then arranges it the way that kind of work needs.

```text
Before                             After
Projects                           Projects
├── Flower shop                    ├── Flower shop
│   ├── invoice march.pdf          │   ├── Invoices
│   ├── invoice march.xlsx         │   │   ├── invoice march.pdf
│   └── rent agreement.pdf         │   │   └── invoice march.xlsx
│                                  │   └── Contracts
│                                  │       └── rent agreement.pdf
├── Summer film                    ├── Summer film
│   ├── boat.mp4                   │   ├── Footage
│   ├── boat.srt                   │   │   ├── boat.mp4
│   └── waves.mp3                  │   │   └── boat.srt
│                                  │   └── Music
│                                  │       └── waves.mp3
└── My website                     └── My website      (a code project,
    ├── package.json                   ├── package.json   nothing moves)
    └── logo.png                       └── logo.png
```

This works for any job: a shop, a course, a building site, a photo studio, a family. If it cannot tell what a folder is, it asks and does not touch it.

You choose how:

- **Inside each project.** Every project keeps its own files, also a project inside a project. Nothing is mixed.
- **A new library by project.** For one big heap of files. Each job gets its own folder.
- **Your own way.** Describe it, or show a folder you like.

It asks once and remembers your answer. It uses your own words and language, keeps your file names, and never makes empty folders.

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
- **You can go back.** It saves what your folders looked like before and after, and compares them, so you know that every file is really back. Undo the last step, or put everything back where it was. Only a small settings file and the list stay.
- **It never deletes and never overwrites.** When you tidy up inside your projects, files move within their own project. For a new library they are copied, and the old ones stay.
- **It knows what must not move.** Code projects of every common kind, folders of editing, 3D and building programs, and picture series stay whole. Subtitles stay with their film.
- **It leaves private files out.** Names and contents that look like passwords, keys or ID papers are stopped.
- **It uses few tokens.** One look, one plan, one yes. Short instructions and short lists, so it also works well with a small plan.
- **It stays on your computer.** The script does not use the internet. Your assistant sees the file names and texts it works with, as in any chat.

## What is inside

| File | What it does |
|---|---|
| [SKILL.md](skills/work-library/SKILL.md) | The instructions your assistant follows |
| [more.md](skills/work-library/references/more.md) | Rare cases, read only when needed |
| [library.py](skills/work-library/scripts/library.py) | A small script that copies, lists and undoes, so nothing is done by guessing |
| [examples.json](skills/work-library/assets/examples.json) | Ideas for creators, photographers, developers, businesses, students and private use |

It can also copy your library to another drive as a backup, and check a project for passwords and keys before you publish it.

## Help make it better

Ideas, examples for other jobs and bug reports are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. If you found a security problem, see [SECURITY.md](SECURITY.md).

If it helped you, give it a star. That way more people with messy files can find it.

Made by [Abytheron](https://abytheron.com). Free to use under the [MIT licence](LICENSE).
