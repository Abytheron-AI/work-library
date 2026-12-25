# More: other ways to sort, publishing, backup

Read only the part you need.

## B. A new library by project

1. `init "<new folder>" --style project --kinds "Clients,Films"`. Add `--call "Images=Photos"` for their own words, and `--names date` only if they want a date in front of each name.
2. `new "Summer film" --kind "Films" --what "..." --next "..."` for each job.
3. `add <files> --work "Summer film" --sub "Footage"`, with folders that fit the job. `*` works in file names. It shows the plan, `--apply` copies. The old files stay.
4. Say how much space the copies need when it is more than a few hundred MB, or when the plan warns.

- Code and program projects are not copied piece by piece. Leave them, and write their place into the job with `new ... --source "<place>"`.
- `examples` gives ideas for kinds of work. `--finished` also puts a copy into a second collection by type, only if the user wants one.
- When the status of a job changes, update the lines `- **Status:**` and `- **Next step:**` in its `ABOUT.md`. Status is one of: Idea, Making, Check, Paused, Finished, Published.

## C. Their own way

`init "<folder>" --style own`, then `add <files> --to "Any folder/Inside it"`. Files that lie in the folder are moved, files from elsewhere are copied. Let the user describe it or look at a folder they like, repeat it back as a small tree, then show the plan.

## All files of a kind in one folder

Only when the user asks for it: `init "<new folder>" --style type`, then `add <files>`. They are copied. Inside a project where the kind of file is what people look for, such as a small video job: `tidy "<project>" --by-type`. Add `--nested` only if all projects below are such jobs.

## Adding and changing

- One new file for a project in A: `add bill.pdf --to "Shop" --sub "Invoices"`.
- A better name for one file: `add ... --name "Summer film - final"`.
- An "Inbox" folder for new files (B): only if the user wants one, `init ... --inbox`. Look what each file is for and use `add`. `sort` files them by type.
- Kinds of files the script does not know: ask once what they are, then `learn ".pes=Sewing patterns"`.
- Another style later: `undo --all --apply`, then `init` with `--again`.
- `check` lists what needs attention.
- `--not-secret` only after the user has looked at the file and said it is fine.

## Before anything is published

1. Run `safe "<folder>"`. It checks the files, the prepared commit and the whole git history, names the place and never shows the secret.
2. If it reports something, stop. Do not go around it. Remove the secret, and if it was ever online, even for a minute, have the user cancel it at the service.
3. "Nothing found" is no proof. Look through the file list too, and publish only after the user has said yes.

## Backup

`backup --library "<folder>" --to <other drive>`, best every week. It keeps older versions and never deletes. A second folder on the same disk is not a backup, and two drive letters can be one disk, so ask when unsure.
