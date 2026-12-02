# Follow mode — filing code analysis that stays in its repository

<!-- sync: local-wiki-follow-mode v1 -->

A code analysis of a repository lives beside that repository's code and changes whenever the code
changes. Follow mode files it into the vault exactly as a file from `.input/code-analysis/` is filed,
with two differences: the analysis is **never copied or moved** into the vault, and after the first
run you file **only what changed** since the last one.

`scripts/follow_source.py` does the bookkeeping. It keeps, per repository, a copy of every followed
file's sections as they were when you last filed them, and its `next` command hands you one file at a
time, across every repository and module, with only its new and changed sections written into a
delta file. You never compare versions yourself, and you never read the followed folder directly.

**Inputs**: the repositories to follow (a name and the analysis folder on this machine), the resolved
vault root. **Reads**: everything intake reads for one file (`references/modes/intake.md` → Read only
what the current step needs), on the delta file instead of an inbox file.

## Follow a repository once, then work from `next`

**Trigger:** the user asks to follow a repository's analysis ("follow the analysis of wpfe-orders in
~/projects/wpfe-orders/analysis"), or a followed repository has no folder on this machine.

**Do:**

```bash
python3 scripts/follow_source.py --vault <vault> add <repository> --path <analysis folder>
```

- `<repository>` is the name the notes will carry, so use the repository's own name.
- Each top folder of the analysis folder is one module (`orders/trace.md` is module `orders`); a file
  at the top is its own module. Give `--module-from file` when every file is its own module, and
  `done --module <name>` when a folder's name is not the module's.
- The folder's path is written to `.wiki/followed-paths.local.json`, which git ignores, because it
  differs per machine. On another machine, run the same `add` with that machine's path: the record of
  what was filed is committed, so nothing is filed twice.
- `list` shows every followed repository and its folder on this machine.

**This is the one place a wiki run reads outside the vault**: the folder the user named in `add`, and
only through `follow_source.py`. Never list, search or open anything else outside the vault.

## Take one file at a time, until `next` says nothing is left

**Trigger:** the user asks to process followed analysis ("follow", "process the analysis updates",
"follow wpfe-orders"), and again after every compaction.

**Do:**

1. Before the first file, read in full only `SKILL.md`, this file, `.wiki/domain-context.md` and
   `.wiki/knowledge-profile.md` when it exists. Run the git check once for the run, and empty the
   working folder: `rm -rf .wiki/.second-pass && mkdir -p .wiki/.second-pass`.
2. Run `python3 scripts/follow_source.py --vault <vault> next` (add a repository name to stay in one).
   It prints one file and its status, the delta to read, and the sections that are new, changed and
   removed. Look at nothing else: no listing of the followed folders, no count of their files.
3. File that file with intake's one-file steps (`references/modes/intake.md` → One file at a time:
   steps 4 to 8 of its Workflow, the second pass included), with these differences:
   - **The source is the delta file** `next` named, under `.wiki/.second-pass/follow/`. Run
     `extract_units.py extract` and `cover` on it, so the second pass counts only what changed. A
     delta over 1000 lines runs the big-file protocol, with `progress.py start <delta>`.
   - **Apply the knowledge profile's code rule**: classes, methods, services and modules go into
     `technical/` notes, never into business notes; every must, must not and only if goes into
     `business-rules/` (`.wiki/knowledge-profile.md` → Hard constraints).
   - **Nothing is kept and nothing is moved.** No `keep_source.py keep`, no trash step, no
     `derived-from ::` link: the analysis stays where it is.
   - **A changed section replaces what the old one said.** Run `follow_source.py old <repository>
     <file> --section "<key>"` for each changed section, set the old text beside the new, and treat
     every fact the new text no longer states as a contradiction (`references/conflict-detection.md`):
     the note is corrected when the owner chooses override, never quietly.
   - **A removed section or a removed file** is handed over with the notes it fed. Read the old text
     with `old`, and check each of those notes for facts that came only from it; treat each one as a
     contradiction, as above.
4. Record the file as filed, only once its second pass closed:

   ```bash
   python3 scripts/follow_source.py --vault <vault> done <repository> <file> --derived <note> <note>
   ```

   `--derived` names every note that holds a fact of the file: the notes you wrote into and the notes
   whose lines made a fact `present`. It writes `code-sources: [<repository> / <module>]` into each
   note's frontmatter and touches no other byte; never write that line yourself. For a removed file,
   run `done` without `--derived`: it drops the file's record.
5. Run `next` again and take the file it prints. Between files, say one line: "3 filed, next:
   <repository> <file>". Go on until it prints "nothing to file".

**Never:** stop or ask between files; read a followed file whole when `next` gave a delta; write the
analysis file's path into a note.

**Why:** an analysis of many repositories and modules never fits one worker's context. `next` and
`done` make the followed folders themselves the plan, so a worker that lost its context runs `next`
and is handed exactly the file it had not finished.

## Leave a file out, or file it again whole

- **A file whose second pass will not close**, or that holds nothing to file (a table of contents):
  `skip <repository> <file> --reason "<why>"`. It stays out until its text changes, and the report
  names it with the reason.
- **To file recorded files again whole** (the vault's rules changed, a filing was wrong):
  `redo <repository> [<file>]`, then work from `next` as usual. `next --full` hands one changed file
  over whole instead of its changed sections.

## Show where the work stands in `.wiki/follow-progress.md`

The script rewrites `.wiki/follow-progress.md` after every `add`, `next`, `done`, `skip` and `redo`:
one table per repository, one row per module with its done, pending and skipped files, and the file
`next` gives. Give the user its path when a run starts; `status` rewrites and prints it. Never edit it.

## Where each file lives, and how big it gets

| File | Holds | Git | Growth |
|---|---|---|---|
| `.wiki/followed-sources/<repository>/source.json` | the repository's name and module rule | committed | one per repository |
| `.wiki/followed-sources/<repository>/files/*.json` | per file: its sections' text and fingerprints when last filed, its module, the notes it fed | committed | the size of the analysis itself: `done` replaces a file's record, and a removed file's record is dropped |
| `.wiki/followed-paths.local.json` | each repository's folder on this machine | ignored | one line per repository |
| `.wiki/follow-progress.md` | the progress page | committed | one row per module, rewritten whole |
| `.wiki/.second-pass/follow/` | the delta files | ignored | emptied at the start of every intake or follow run |

Read all of them only through `follow_source.py`; never open a record file.

## Report

```
Followed: 3 files filed from 2 repositories (wpfe-orders: orders, payments; wpfe-summary: summary)
  wpfe-orders orders/trace.md      changed: 1 section -> technical/order-service.md, business-rules/order-depot.md
  wpfe-orders payments/trace.md    removed -> 2 notes checked, 1 contradiction raised
Skipped: wpfe-summary toc.md (only a table of contents)
Progress: .wiki/follow-progress.md — 41 of 44 files done
```

Then the second-pass line and the blocks every filing run reports (`references/modes/intake.md` → 9.
Report).

## Closeout lines

```
  [x] followed files ........... 3 filed, 1 skipped, 0 left (next: nothing to file)
  [x] code-sources check ....... follow_source.py check: 0 problems
  [-] kept source .............. n/a, a followed analysis is never kept
```
