# Nonstop mode — file, validate, critique, fix, and start again

**Trigger:** the user asks for it by name: `mode=nonstop`, "run nonstop", "non-stop", "loop the wiki".
It is never inferred.

**It ends only when the user says stop, in words.** Nothing else ends it: not an empty inbox, not a
finished cycle, not a failed check, not a question you would like to ask.

`<skill>` below is the local skill's folder, `.agents/skills/local-wiki`, when you run inside a
vault; in the global `wiki` skill it is that skill's own folder. Every script takes `--vault <vault>`
where it accepts one.

## The cycle

Run these five steps, then start again at step 1, until the user says stop.

### 1. Process input

- **The inbox holds files** → run `references/modes/intake.md` in its one-file-at-a-time scope for
  one piece of work: one file, or one part of at most 1000 lines of it. Every
  intake rule holds: lose nothing, keep articles, move a filed file to the trash at once, only
  business knowledge in the notes.
- **The inbox is empty** → the cycle's work is one note to review: the note the log shows as reviewed
  longest ago, or never reviewed. Steps 2 to 4 run on that note.

### 2. Validate: the checks a script decides

On every note this cycle wrote, or the note it picked:

- **The second pass**, when step 1 filed material: `extract_units.py cover` on the source part
  against the notes it went into (`references/second-pass.md`).
- **Diagrams**: `python3 <skill>/scripts/mermaid_validator.py <note> --quiet`.
- **Tags**: `python3 <skill>/scripts/tags.py --vault <vault> check`.
- **Links**: `python3 <skill>/scripts/graph.py scan --since-manifest --vault <vault>`, then
  `graph.py query --broken --vault <vault>` for the cycle's notes.
- **Ticket numbers and people's names**: the search in `references/ingest-sources.md` → Search every
  note you wrote for ticket numbers and people's names, on each note. A hit is fixed in step 4.
- **Lines about the filing**: the search in `references/ingest-sources.md` → Write only knowledge in a
  note, never what you did with the source, on each note. A hit is fixed in step 4.

### 3. Critic: read the notes against the rules

**Use a fresh critic where your harness can start one.** Give it the note paths, the source part
when there is one, and the checklist below, never your own view of the work. Without one, read each
note again yourself, line by line, against the same checklist.

1. Every fact of the source part is in a note, and no note says what the source does not.
2. Only business knowledge: no story or ticket number, no translation key or translation marker, no line about what the filing kept or left out ("Figure 5 is not kept"), no user-story wording, no person's name, no
   page metadata, no inbox file named as a source (`SKILL.md` → "The wiki holds what is true about the business").
3. The note's shape fits its content (`references/note-shaping.md`): a process has its steps in
   order, and a diagram where note-shaping asks for one.
4. Every term matches the glossary, and a new term has its entry (`references/glossary.md`).
5. Related notes are linked with a type and a reason; a kept article is linked from every note that
   holds its claims (`references/kept-sources.md`).
6. No contradiction with another note.
7. Weak spots: a vague line where the source gives a number, a missing condition or exception, a gap
   in `.wiki/wiki_gaps.md` that this material closes.
8. Every image the source part links was opened and redrawn as mermaid or a formatted block, kept,
   or dropped as not needed, and no note links an image inside `.input/`
   (`references/ingest-sources.md` → Read every image a file links).

The critic's output is a findings list: note, line, what is wrong, the fix.

### 4. Fix and enhance

- **Fix every finding now**, in the note, under the in-place edit rules (`SKILL.md` → Constitution).
- **Enhance**: add the links, glossary entries, diagrams and closed gaps the critic found missing,
  and improve a kept article the material adds to (`references/kept-sources.md` → Improving a kept
  article).
- **Run step 2's checks again** on every note you fixed. A check still failing is an open item.
- **A finding only the user can settle** (two sources that contradict each other) is an open item:
  the note stays as it is, and the cycle goes on.

**Never in this mode:** delete, move, rename, merge or split a note (that is `refactor`), commit or
push, or write anything no source gave.

### 5. Log, then loop

Append one line to `.wiki/nonstop-log.md`, with the time from `date`:

```
- cycle 14 · 2026-11-06 14:02 · .input/confluence/onboarding.md lines 2001–3000 · 4 notes · 6 findings, 5 fixed, 1 open (contradiction: processes/kyc.md vs use-cases/regulatory-check.md)
```

Then start the next cycle at step 1. Never stop to report: the progress is the log line, and at most
one line in the chat.

## It never asks, and it never waits

- **No question to the user.** The validation question is not asked in this mode: material is filed
  as if the answer were "sure", and the first log line of the run says so. A contradiction is an open
  item in the log.
- **Session startup and the git check run once**, when the mode starts (`references/tracking.md`,
  `references/git-safety.md`). When the git check forbids writing, the cycles go on with steps 3 and
  5 only: findings are logged, nothing is written, until the check passes.
- **The once-per-batch steps** (contributors, graph scan, `.rag` update, memory) run every 10 cycles
  and each time the inbox empties, never per cycle.
- **If your harness ends your turn**, arm what wakes you again before it ends (a scheduled prompt, a
  loop command), with the prompt "continue nonstop mode: read `.wiki/nonstop-log.md`".
- **After a compaction or a wake-up**, read this file and the last 20 lines of
  `.wiki/nonstop-log.md`, and go on with the next cycle.
- **Bound the log.** Past 500 lines, move all but the last 100 to `.wiki/nonstop-archive-<year>.md`.

## When the user says stop

Finish the current step so nothing is half-written, then report: cycles run, files filed, notes
reviewed, findings fixed, and every open item with its note. Delete the wake-up you armed.

**Why:** the user asked for one mode that files the inbox, checks it, critiques it, fixes and
improves it, and goes on until they stop it.
