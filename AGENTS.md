# Rules for working on this repository

1. **Never commit, push or print secrets or private data:** no passwords, tokens, API keys, `.env` files, email addresses, personal folder paths or private file names. This comes before every other goal.
2. Before each commit and push run `python skills/work-library/scripts/library.py safe .`. If it reports something, stop and fix it. Never use `--no-verify`.
3. Push, release or change settings on GitHub only after the owner has clearly said yes.
4. Pictures and examples use made-up content only.
5. Python's own library only, no internet, never delete or overwrite a person's file.
6. The user chooses the style. Never mix files of two projects. No empty folders: a folder is made only when its first file arrives. Examples are ideas, never a fixed layout.
7. Nothing about a person's files changes before they saw the plan and said yes. Every change is written down first and can be undone.
8. Run `python tests/test_library.py` after each change.
9. The skill is for every AI assistant. Do not write it for one product.
10. Understand first, then arrange. Never sort by file ending as the default, and never move anything inside a code project.
11. Keep it cheap for people with a small plan: `SKILL.md` below 9 KB, rare cases in `references/more.md`, short script output, few commands.
12. It only arranges files. No calendars, dashboards or other extras.
