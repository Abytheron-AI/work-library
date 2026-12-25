# Contributing

## Rule 1: no secrets, ever

Passwords, tokens, API keys, `.env` files, recovery codes and private data are never committed, not even for a test. Fake keys in tests are put together from pieces, so no line looks like a real one.

Turn on the guard once after you clone the repository:

```text
git config core.hooksPath .githooks
```

It checks every commit and every push. Do not skip it with `--no-verify`. Use GitHub's private `noreply` address as your git email.

If a secret was committed: cancel it at its service first, then tell us privately as described in [SECURITY.md](SECURITY.md).

## Making a change

1. Keep it simple. The program uses only Python's own library and never the internet.
2. It must never delete or overwrite a person's file.
3. Add a test, then run `python tests/test_library.py`.
4. No empty folders: a folder is made with its first file.
5. Write for people who are not technical.

Examples for other jobs go into `skills/work-library/assets/examples.json`.
