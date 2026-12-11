# Agent instructions for marbles

`marbles` is the issue tracker for this project. Use it for ALL task tracking.
Do NOT use TodoWrite, TaskCreate, markdown TODO lists, or any other tracker.

## Quick reference

```bash
marbles ready                 # find available work (open + all blockers closed)
marbles show <id>             # view a marble (and the stream step it counts towards)
marbles claim <id>            # atomic open -> in_progress
marbles close <id>            # complete work
marbles create "..."          # new marble (see "Writing good marbles" below)
marbles update <id> [--title ...] [--description ...] [--step ...] [--needs-you ...]
marbles dep add <id> <blocked-by-id>  # add a blocker after creation (dep rm to remove)

marbles stream list           # the human's big streams of work
marbles stream show <key>     # a stream's stations, steps, marbles, needs and ideas
marbles create "..." --step <step-id>                 # work that delivers a stream step
marbles create "..." --needs-you "<plain line>"       # something only the human can do
marbles idea add "<plain idea>" --stream <key>        # an idea for the human to decide
marbles needs                 # what waits on the human
```

Marble IDs are `<project>-<n>` (e.g. `my-app-3`). Stations are `stn-<n>`,
steps `step-<n>`, ideas `idea-<n>`. The current project is resolved
automatically from `.marbles/config` walking up from cwd: you never need
to pass a project name.

## The human reads streams, not marbles

The human does not read marbles. They follow a few big **streams** of work
on one page, the board (`marbles board`). A stream has a goal, a line of
**stations** (the stages to the goal) and at each station a few **steps**
in plain words. Each step names the marbles that deliver it, and its state
(done, being worked on, next, waiting, needs you) is worked out from those
marbles. Nobody types progress: keeping marbles true keeps the board true.

Keep it that way:

- **File work under its step.** Creating a marble for a stream, pass
  `--step <step-id>`. `marbles show <id>` names the step of the marble you
  are working on; `marbles stream show <key>` lists them all. A marble that
  only blocks a step's marble counts towards that step on its own.
- **Steps are what the human would recognise** ("Paper trading for a
  week"), not tasks ("Fix the lane restart"). Most new marbles go under an
  existing step. Add or reword steps freely when the plan changes.
- **Stations and a stream's goal are agreed with the human.** Don't add,
  remove or rename a station, or start a stream, without their say.
- **"Where we are" is the lead's.** The agent leading a stream rewrites it
  (`marbles stream now <key> "..."`, at most 45 words) when the stream
  reaches a new station and at every handover. The board shows how old it
  is.

**Plain English is checked.** Everything the board shows (stream name,
goal, where we are; station names; steps and notes; needs-you lines;
ideas and their reasons) is checked on write: short, everyday words, no
task ids, file paths, code names, hashes or abbreviations. A refused line
gets rewritten, not worked around. `marbles words add <word>` is only for a
word the human uses (an acronym, a name). Marble titles and descriptions
are for agents and stay technical.

## Workflow

1. **Find work**: `marbles ready` lists open marbles whose blockers are
   all closed.
2. **Claim**: `marbles claim <id>`. Atomic, so two agents can't both grab
   the same marble.
3. **Work**: implement, test, verify. If you learn something mid-task that
   refines the marble's scope, use `marbles update <id> --description "..."`
   to rewrite it so the next reader has the latest framing. Notes,
   gotchas and friction about the work go in its description too.
4. **Discover follow-up work?** File a new marble immediately, under the
   right step (see "Rules").
5. **Need the human?** File a marble with `--needs-you` and move on to
   other work.
6. **Close**: `marbles close <id>`.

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

To express ordering between marbles, set blockers inline at create time:

```bash
marbles create "<title>" --description="..." --blocked-by my-app-3 --blocked-by my-app-5
```

or add one afterwards with `marbles dep add <marble> <blocked-by>`.

## Rules

- **Use marbles for ALL task tracking.** No markdown TODOs. No TodoWrite.
  No external trackers.
- **Check `marbles ready` before asking "what should I work on?"**
- **Claim before you start work** so other agents see what's in flight.
- **MANDATORY — file follow-up work IMMEDIATELY.** If you encounter a bug,
  missing feature, TODO comment, flaky test, code smell, or anything that
  needs work outside the scope of your current marble, you MUST create a
  new marble. Do NOT defer it. Do NOT ask the lead "should I file this?"
  Just file it and keep going. The file paths and context belong in the
  marble, not in a chat reply that gets lost.
- **Needs the human: file it, don't block.** If something needs the human
  (a decision, a credential, a click in a console), create a marble whose
  description holds the full context, with `--needs-you "<what they must
  do, at most 15 plain words>"` and `--step` if it belongs to a stream. It
  appears under "Needs you" on the board (as "later" while other work
  blocks it). Move on to other work; close the marble when it's done.
- **Ideas get a fate.** An idea the human should decide on (a direction,
  an option, an experiment), as opposed to work you will do, goes in
  `marbles idea add "<at most 15 plain words>" --stream <key>`. When it is
  decided: `marbles idea take|park|drop <id> --why "<plain reason>"`.
- **Cross-project access is forbidden.** Every command is scoped to the
  current project (resolved from `.marbles/config`).

## Discovered something?

| You found... | Use |
|---|---|
| Follow-up work (a bug, missing feature, refactor) | `marbles create "<title>" --description="<context+paths>" [--step <step-id>]` (add `--blocked-by <current-id>` if it's gated by your in-flight work) |
| Something only the human can do or decide | `marbles create "<title>" --description="<context>" --needs-you "<plain line>" [--step <step-id>]` |
| An idea for the human to decide on | `marbles idea add "<plain idea>" --stream <key>` |
| A note, gotcha or friction about the work | `marbles update <id> --description "..."` on the marble it concerns |

Improvements and escalations are retired: `marbles improve` and
`marbles raise` print what to do instead.
