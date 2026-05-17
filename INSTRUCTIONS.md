# Agent instructions for marbles

`marbles` is the issue tracker for this project. Use it for ALL task tracking.
Do NOT use TodoWrite, TaskCreate, markdown TODO lists, or any other tracker.

## Quick reference

```bash
marbles ready                 # find available work (open + all blockers closed)
marbles show <id>             # view a marble's full state
marbles claim <id>            # atomic open -> in_progress
marbles close <id>            # complete work
marbles create "..."          # new marble (see "Writing good marbles" below)
marbles improve "..."         # log friction or an improvement idea
marbles raise "..."           # escalate something the human needs to see
```

Marble IDs are `<project>-<n>` (e.g. `my-app-3`). Improvements are
`imp-<n>`, escalations are `esc-<n>`. The current project is resolved
automatically from `.marbles/config` walking up from cwd — you never need
to pass a project name.

## Workflow

1. **Find work**: `marbles ready` lists open marbles whose blockers are
   all closed.
2. **Claim**: `marbles claim <id>`. Atomic, so two agents can't both grab
   the same marble.
3. **Work**: implement, test, verify.
4. **Discover follow-up work?** File a new marble immediately (see "Rules").
5. **Discover friction?** Log it with `marbles improve` while it's fresh.
6. **Need a human?** `marbles raise` it and move on to other work.
7. **Close**: `marbles close <id>`.

## Writing good marbles

Marble descriptions must give a fresh agent everything they need to start
working immediately. Lead with relevant context — files, classes,
interfaces — before explaining what needs to change. Assume the next agent
has never seen this code.

**Good:**

> `DefaultParser` (`src/parser/default.py`) currently calls
> `legacy_tokenize()` from `src/parser/legacy.py`. It should call
> `Tokenizer.tokenize()` (`src/parser/tokenizer.py`) instead. The public
> `Parser.parse()` interface must not change.

**Bad:**

> Refactor the parser to use the new tokenizer.

**Template:**

```
[Class/function that needs changing] ([path]) currently [what it does wrong].
It should instead [desired behavior] using [specific classes/methods] ([their paths]).
[Constraints: interfaces not to change, patterns to follow, etc.]
```

Use `--filepath` flags on `create` to attach paths the marble touches, so
they're queryable later with `marbles filepaths-grep`:

```bash
marbles create "Replace legacy_tokenize with Tokenizer" \
    --description="DefaultParser (src/parser/default.py) ..." \
    --filepath src/parser/default.py \
    --filepath src/parser/tokenizer.py
```

To express ordering between marbles, set blockers inline at create time:

```bash
marbles create "<title>" --description="..." --blocked-by my-app-3 --blocked-by my-app-5
```

## Rules

- **Use marbles for ALL task tracking.** No markdown TODOs. No TodoWrite.
  No external trackers.
- **Check `marbles ready` before asking "what should I work on?"**
- **Claim before you start work** so other agents see what's in flight.
- **MANDATORY — file follow-up work IMMEDIATELY.** If you encounter a bug,
  missing feature, TODO comment, flaky test, code smell, or anything that
  needs work outside the scope of your current marble, you MUST create a
  new marble (or `improve`/`raise` as appropriate — see the table below).
  Do NOT defer it. Do NOT ask the lead "should I file this?" Just file it
  and keep going. The file paths and context belong in the marble, not in
  a chat reply that gets lost.
- **Log improvements as you notice them.** If something is annoying,
  confusing, brittle, or just feels off — `marbles improve` it on the spot.
  These are cheap to file and easy to discard later, so file freely. If
  you don't write the friction down in the moment, the signal is gone by
  the next session. Link to the marble you were working on with `--marble`
  when applicable, but improvements can also stand alone.
- **Escalate, don't block.** If something needs the human (a decision, a
  credential, a design tradeoff), `marbles raise` it and move on to other
  work. Open escalations surface at the top of every `marbles list` until
  closed, so they won't be missed.
- **Cross-project access is forbidden by default.** Every command is scoped
  to the current project (resolved from `.marbles/config`). Reviewing
  improvements or escalations across projects requires `--all-projects` on
  those commands specifically; there is no equivalent for marbles.

## Discovered work — three flavors

| You found... | Use |
|---|---|
| Real follow-up work (a bug, missing feature, refactor) | `marbles create "<title>" --description="<context+paths>"` (add `--blocked-by <current-id>` if it's gated by your in-flight work) |
| Friction worth remembering but not actionable on its own (confusing code, bad pattern, slow test, awkward API) | `marbles improve "<what was annoying / what could be better>" [--marble <current-id>]` |
| Something only the human can resolve (a decision, a credential, external coordination) | `marbles raise "<what's needed and why>" [--marble <current-id>]` |

When in doubt: file as an improvement. It's far easier to promote a noted
improvement to a real marble later than it is to recover the context after
the session ends.

## Output

There is one output mode: compact text designed for agents reading
transcripts. There is no `--json` flag. Errors go to stderr with non-zero
exit codes; confirmations go to stdout. Empty results print `(none)`.
Open escalations are prefixed above the marble list in `marbles list` — if
you see an `Open escalations:` block, those are things the human needs to
see before more work happens on related marbles.
