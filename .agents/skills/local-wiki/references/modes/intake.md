# Intake mode — draining a staging folder

<!-- sync: local-wiki-modes v5 -->

A folder of raw material — screenshots, half-written notes, pasted scraps, exports — gets extracted,
restructured, and filed into the vault as one batch.

**The default source is `.input/`** at the vault root. It exists for exactly this, so "process my
inbox" needs no path. Any other folder the user names works the same way.

This is `update` applied to many items at once, plus the thing item-by-item filing cannot do:
**seeing the batch as a whole** before placing anything. Six scraps that are all one new topic become
one coherent note, not six scattered placements.

## Read only what the current step needs

**Trigger:** an intake run starts, and again after every compaction.

**Do:**

1. Before the first file, read in full only `SKILL.md` and this file (the startup gate needs both),
   `.wiki/domain-context.md`, and `.wiki/knowledge-profile.md` when it exists. Nothing else.
2. Then take your file and read its first part of at most 1000 lines. The source comes before any
   reference.
3. Open another reference only at the step that uses it, and only the section that step names: find
   it with `grep -n '^##' <file>`, then read that line range. `ingest-sources.md` is read for the
   one section of your source's kind (a Confluence page, a recording, a chat), never whole.
   `knowledge-organization.md` and `domain-architecture.md` are each over a thousand lines: read
   only the section a step names. **Two sections of `ingest-sources.md` are read for every source
   kind**, once per session, before you write the first part that needs them: "Read every image a
   file links, then redraw it, keep it, or drop it" when the part links an image, and "Diagrams"
   when it holds a diagram or describes a process.
4. Never read `index.md` whole. `grep -n` the folder line or the glossary term you need.
5. A section you read once in a session is not read again for the next file or part.
6. After a compaction, read `SKILL.md` and this file again (the gate), then the last block of
   `.wiki/intake-log.md`, and go on with the file and part it names. Open a reference section again
   only when the step you are on needs it.

**Never:** read a reference ahead of the step that uses it, or treat the list of references this
file names as a reading list for the start.

**Why:** workers read every reference before their first file. The context filled up, a compaction
dropped it, and they read it all again, so they filed nothing.

## A filed file leaves the inbox at once; nothing else in it is touched

**Trigger:** a file in `.input/` is filed: its second pass closed, it was kept if it sat in a
reserved folder, and its unit is marked `[x]` (step 9).

**Do:** in that same step, without asking, move the file to `.wiki/.trash/.input/<its path inside
.input>`. Move its resources too (images it references) once no file still waiting in the inbox
references them. A name already in the trash gets a `-2` suffix, never an overwrite. Say in the
report which files moved.

**Never:**

- edit, rename or delete a file while you work on it, or move one that is not filed yet. A file whose
  second pass is still open, or that failed, stays in the inbox, and the report names it.
- delete a file outright: the trash keeps it recoverable.
- move `.gitkeep`, the reserved folders, or a file the user asked to keep.

**Why:** a file left in the inbox after filing is read again by the next run, and asking once at the
end left the inbox full whenever the question went unanswered.

### `keep-inbox`: process the files and leave them in the inbox

**Trigger:** the user gives `keep-inbox`, `dont-trash`, or says "don't move to trash", "don't clean
the inbox", "don't remove from the inbox".

**Do:** file every file as usual, second pass and keep step included, and move nothing to
`.wiki/.trash/.input/`. Every other step and every scope runs unchanged. In the one-file scopes, take
the next file after the one you just filed, by sort order (One file at a time, below). Say in the
report that the filed files are still in the inbox.

**Never:** move, rename or delete an inbox file in such a run, not even its resources.

## Empty `.wiki/.second-pass/` before the first file of a run

**Trigger:** an intake run starts, in any scope, before you take or read the first file.

**Do:** run `rm -rf .wiki/.second-pass && mkdir -p .wiki/.second-pass` from the vault root. Every
file in it is a working copy rebuilt from its source in one command (a units file, a part cut out of
a big file), so a resumed file simply rebuilds its own.

**Never:** keep a file there from an earlier run, or read one to decide whether to keep it.

**Why:** units files and part files that earlier runs left behind piled up in the folder, because
the only cleanup ran when a file closed, and an interrupted run never reached it.

## Pick the scope: one file at a time, the whole inbox, or one path only

**The argument the user gives with `intake` decides how much of the inbox the run sees.** With no
argument, the run files one file at a time.

| What the user gives | Scope | What you process |
|---|---|---|
| Nothing: `intake`, "process my inbox", `scope=one` | **One file at a time** (the default) | Every file in `.input/`, one after another, each as if it were the only one |
| "all files", "the whole inbox", "as one batch", several files named, `scope=all` | **The whole inbox as one batch** | The Workflow below as written: one inventory, one grouping, one plan, then one unit at a time |
| One path with "process this", "process this only", `only=<path>` | **That path only** | The file, or the files of the folder, the user named; then the run stops |

### One file at a time: the default

- **Take the next file with this one command, and look at nothing else in the inbox:**

  ```bash
  find .input -type f ! -name '.*' ! -path '*/resources/*' ! -path '*/attachments/*' \
       ! -path '*/images/*' ! -path '*/assets/*' | sort | head -1
  ```

  It prints one path. That file is the whole inbox until it is filed. Run `wc -l` on that file only.
  Never list, count, measure or open another inbox file: no `wc -l` over the inbox, no table of
  files, no count of images, no one-line reads. Files under `resources/`, `attachments/`, `images/`
  or `assets/` are a document's resources, never files to take.
- **Skip what surveys the whole inbox.** Step 3's inventory does not run, the edge case "Batch is
  huge (50+ items)" does not apply, and the big-file protocol's "take the biggest file" does not
  apply: you never learn how big the inbox is.
- **The file's own resources go with it**: the images it links. Nothing else is grouped with it, not
  the next screenshot of a sequence, not a file on the same subject. When a later file says more on
  the same subject, its own placement finds the note the earlier file wrote
  (`references/placement-rules.md` → Rule 0).
- **Run the Workflow on that file alone.** In steps 3 to 9, "the batch" means this file. Run session
  startup, the git check and the domain-context read once per run, never per file. Terms and tag
  nodes are decided for this file. A file over 1000 lines is read and filed in parts, as the big-file
  protocol says, and stays the current file until its last part is filed.
- **The validation question of step 8 is never asked.** Every unit goes on the validation list, as
  the "Not sure" answer does, so nothing filed unasked looks confirmed.
- **The intake log gets one line per file, written when you take the file**, under one block header
  for the run, `## Intake <date> one file at a time   [open]`. The line becomes `[x]` when the file is
  filed. It is the resume record, never a plan.
- **When the file is filed and moved out of the inbox, run the same command again and take the file
  it prints.** Go on until it prints nothing. Between files, say one line: "3 filed, next: <path>".
  With `keep-inbox` the filed file is still there, so add `| awk -v last='<path just filed>' '$0 > last'`
  before `| head -1`: the command then prints the file after it.
- **Never stop and never ask until the inbox is empty.** No plan to approve, no validation question,
  no scoping question for a large inbox, no report between files. A contradiction is listed for the
  end report and the note is left as it is. A file whose second pass will not close stays in the
  inbox with its line `[ ]`, is not taken again in this run, and the next file is taken.
- **Step 10 runs once, when the inbox is empty**, and step 11 gives one report for the whole run.

### The whole inbox as one batch

The Workflow below as written, with both protocols of Read at most 1000 lines of a file. Only this
scope groups across files: five screenshots of one whiteboard become one unit here, and five
separate files in the other two scopes.

### That path only

- **Process only the path the user named, then stop.** Nothing else in the inbox is listed, opened,
  planned or moved. A path is taken from the vault root, or as given when absolute; one that does
  not exist is said in one line, and the run ends.
- **A file** runs as one file at a time does, for that file alone. **A folder** runs one file at a
  time inside that folder only, until the folder is empty; "process this folder as one batch" runs
  the whole-inbox scope on that folder instead.
- **No question and no stop until the path is done**, as in one file at a time: the validation
  question is not asked, and every unit goes on the validation list.
- A file inside `.input/` moves to the trash once filed; a file outside it stays where it is.

**Why:** a plan for the whole inbox reads every file before the first one is filed, and on a large
inbox the plan is the work that never ends. One file taken alone is filed completely, and the next
one starts from a clean context.

## Read at most 1000 lines of a file, then file them before you read more

**A hard rule for every file in the inbox, whatever its folder or format, Confluence or not.** In the
whole-inbox scope, run `wc -l` on every text file first, and the result picks one of two protocols.
In the other two scopes, run `wc -l` on the current file only: a file over 1000 lines is read in
parts as the big-file protocol says.

### Big-file protocol: the inbox holds a file over 1000 lines

- **Take the biggest such file alone, as if the inbox held nothing else.** Open no other inbox file,
  and make no plan for the whole inbox. Every workflow step after the inventory runs on the current
  part of this file only. In those steps "the batch" means this part, and the steps that write or
  show a plan are skipped: the intake log holds only the one line per part below.
- **No plan, no question, no stop.** Never write or show a plan for the file, never ask the user to
  approve one, and never stop between parts to report. Go straight from one part to the next until
  the last part is filed. The intake log gets one line per part once it is filed (`[x] lines
  1–1000`), as the resume record only.
- **Ask the validation question once, before the first part, where this workflow has one**; never
  per part. A contradiction found in a part never stops the file: leave the note as it is, list the
  contradiction for the end report, and go on with the next unit.
- **Read one part, the one `progress.py part` began, and file it at once**: extract, place, write,
  link, run the second pass on that part, mark the part `[x]`. Only then begin the next part.
- **Run the second pass on the part alone.** `part-done` does it for you: it cuts the part into
  `.wiki/.second-pass/`, runs `extract_units.py extract` and `cover` on it against the notes the part
  wrote, and deletes both files once every flagged unit has an answer. Lines not read yet are never
  counted as gaps.
- **Let `scripts/progress.py` cut the file and keep its resume record, so a compaction loses
  nothing.** Run `start <source>` (every command takes `--vault <vault>`) on any file you are about to
  file: it says "no record needed" for a file of 1000 lines or less with 20 images or less, which
  then runs as usual. For a bigger one it cuts the parts itself: at most 1000 lines and at most 20
  images still to read each, at headings when it can, never inside a code block, a diagram or a
  table's row, and never between an image and its paragraphs. Never choose part ranges yourself, and
  never read the source whole: read each part with the command `part` prints.
  - `part <source>`: begins the next part, and prints its read command and the images to open
  - every image is opened and read, none is skipped: run `image <source> <id> --reading "<what it
    shows>" --outcome redrawn|kept|text --note <note>` after opening it (`text` also takes
    `--sentence "<the note's sentence that already says it>"`). An identical picture used in many
    places has one id: it is opened once and its reading serves every place. Small images are listed
    together, so open them in one look. A missing or remote image cannot be opened and goes to the
    report by itself
  - after each piece is written: `unit <source> "<what the piece is>" --note <note path>`
  - a decision later parts must keep (a term choice, a new folder): `decide <source> "<decision>"`
  - a contradiction or a gap for the end report: `report <source> "<item>"`
  - `part-done <source>` runs the part's gates and marks it checked only when all pass: every image
    has a reading and its outcome shows in the note (a mermaid diagram or a table for `redrawn`, a
    link for `kept`, the named sentence for `text`), every diagram became mermaid that the validator
    passes, no note holds a ticket number, and every unit the coverage check flags has an answer. For
    a flagged unit, write what is missing, or run `gap <source> <unit> --answer "<where it is now, or
    why it is covered>"`. It lists exactly what fails; fix it and run it again. It cannot check
    people's names: search the notes for them yourself before it
- **After a compaction, run `progress.py --vault <vault> show` before anything else**, and go on from
  its `NEXT:` line: never redo a piece it lists, and never trust your memory of what was done.
- **When its last part is filed, move the file out of the inbox (or leave it, with `keep-inbox`) and
  run `wc -l` again.** The next file over 1000 lines gets the same protocol; when none is left, the
  small-file protocol takes the rest.
- **The file's last step is `progress.py --vault <vault> done <source>`**, which deletes its record
  once every part is checked, and prints the report items it kept.
  The closeout's `progress file cleared` line is `[x]` only when `show` prints `no source in
  progress`.

### Small-file protocol: every file is 1000 lines or less

The workflow below runs as written: one plan for the whole inbox, then one unit at a time. No read
of one file takes more than 1000 lines.

**Why:** a worker given two large files read one, said it was too big and needed a plan, read it
again, said the same, and filed nothing.

## Workflow

### 1. Session startup and git safety

`references/tracking.md` → Session startup, then `references/git-safety.md` **once for the whole
batch** — not per unit.

### 2. Read the domain context — before you look at a single file

```bash
cat .wiki/domain-context.md
```

**This is the most consequential read in the whole mode, and it comes first.** It carries the vault
owner's standing knowledge about this domain: canonical terminology, which identifier is
authoritative, rules that are always true here, how material in this domain should be handled.

A batch is where getting it wrong compounds. Every decision downstream depends on it:

- **Grouping** (step 4) — whether two scraps are the same concept is a domain question. Without the
  context you group by wording; with it you group by meaning.
- **Terminology** — the batch resolves each term once, for the whole batch. Resolving them against
  the wrong canonical form mislabels every unit at once.
- **Structure** (step 6) — whether a cluster deserves a folder depends on what the domain considers
  a real category.
- **Contradictions** (step 7) — a domain rule is often exactly what makes incoming material wrong.

Getting this wrong on a single note is one misplaced note. Getting it wrong on a batch of forty is
forty, all consistently wrong in the same direction, and consistent wrongness is the hardest kind to
spot afterwards.

Empty or absent → carry on, that is the normal state of a young vault.

### 3. Inventory the batch — before extracting anything

**Whole-inbox scope only.** In the default scope and in the that-path-only scope, skip this step: you
took your file with the one command in Pick the scope, and you list nothing else.

List every file (recursively, skipping the usual ignores). For each: name, extension, size, mtime,
and for text files a one-line read of what it appears to be. Report the count and the apparent mix,
and go on: you do not wait for an answer. Only a batch of 50 files or more waits (Edge cases, below).

**List and measure first, read later, and never read the whole inbox at once.** An inbox can be very
large, so your first step only lists the files and their sizes (`find … -type f` with `wc -l` for
text, `du -h` for the rest). For the one-line read, open only the first lines of a file (about 40),
never all of it. Under the big-file protocol you skip these one-line reads: `wc -l` alone picks the
file, and no other file is opened. You then read one file at a time, while you file it. A file over 1000 lines switches the run to the big-file protocol
(Read at most 1000 lines of a file, above).
**Why:** read whole, a large inbox fills the context before the first unit is filed.

**Flag every file under a reserved inbox folder.** `.input/articles/` and `.input/code-analysis/`
(and anything else in `wiki-config.json` → `kept_sources`) are filed exactly like the rest and then
**kept in this vault as well**, with their images, in `articles/<slug>/` and
`code-analysis/<slug>/` (`references/kept-sources.md`). Run
`python3 scripts/keep_source.py --vault . folders` first, so a missing reserved folder is created
rather than reported, and say in the inventory how many files are destined to be kept.

**Flag every transcript in the inventory.** A `.vtt`, an `.srt`, or any export full of timestamps
and speaker tags is one file and many units, and it is the item most likely to be miscounted as one
small placement (`references/ingest-sources.md` → Recordings, presentations and discussions).

**Flag every Confluence page in the inventory**: every file under `.input/confluence/`, and every
markdown file that shows Confluence signs. Give its line count. You read, clean and file it in parts,
never whole (`references/ingest-sources.md` → Confluence pages — read in parts, cleaned while read).

**Between runs, the vault is the record**: nothing tracks what an earlier run consumed. Within a run,
the intake log is the resume record (step 6).
Step 6b checks each unit against what is already there, and material already filed verbatim is
reported as a duplicate and skipped. A kept copy in `articles/` or `code-analysis/` is not filed
material: its claims count only where a note states them. A filed file has already left the inbox, so a re-run of a drained inbox finds nothing to do.

If you want to know who filed what and when, that is `contributors.py query` — it records every
written path with its author and timestamp, and it is queried rather than read.

### 4. Group related items

The step that makes a batch different from a loop. Signals: filename sequence and shared prefixes,
mtime clustering, content continuity, shared entities.

Output: a list of **intake units**, each with its member files. Everything downstream operates on
units, never raw files.

A transcript is the one file that always splits: one recording is many units, segmented by topic
rather than by the order things were said (`references/ingest-sources.md` → The passes).

### 5. Extract each unit

<!-- profile-hook: intake-decompose -->

Per `references/ingest-sources.md`, produce an intake summary per unit. Extraction only — no vault
writes yet, nothing added the source didn't contain.

**Open every image the part links, and give every process its diagram.** For each link such as
`![Figure 1](resources/figure-01.png)`, open the image with your file-reading tool before you file
the part, and redraw it as mermaid, as a table or code block, keep it, or drop it
(`references/ingest-sources.md` → Read every image a file links). A process, a flow or a status
lifecycle in the text gets a mermaid diagram under its steps. A diagram the source already has is
copied into the note (`references/ingest-sources.md` → Diagrams). A part whose images you have not
opened is not filed.

**Nothing is dropped, and a batch is where dropping happens.** Grouping several scraps into one unit
merges their *placement*, never their content: every claim from every member file survives into the
unit. The six things that may be dropped are listed in `references/ingest-sources.md` → Lose
nothing, and that list is exhaustive. A unit is not extracted until every fact in its sources has a
line in its summary.

**Tag nodes are decided across the whole batch too.** Resolve the batch's subjects against this
vault's tag tree once, by the ladder in `references/tagging.md`, and list every new node in one
pass (`python3 .agents/skills/local-wiki/scripts/tags.py --vault <vault> add <node> --meaning "..."`, parents first) before anything is filed. Each unit then
sets its own tags as it is filed.

**Terms are resolved across the whole batch**, once per term, not per unit.

**Extract before deciding what the material is about.** A structure chosen first becomes the sieve
that drops everything not shaped like it, and a heading is a container, not content. For every
source file with extractable text, take the mechanical baseline now — it is what step 9's second
pass measures the notes against, and it is the only count in this mode that is not the agent's own
opinion of its work:

```bash
python3 .agents/skills/local-wiki/scripts/extract_units.py extract <source> \
  --out .wiki/.second-pass/<source>.units.txt
```

### 6. Decide the shape of the whole batch — before any write

**Run `references/knowledge-organization.md` over the batch as a whole.** A batch is where its
reasoning pays off most: several scraps are often one knowledge object, one long export is often
several, and a cluster of three or more related units is the strongest evidence a folder has
actually been earned rather than invented.

For the batch, that file decides: what the real knowledge units are (which is **not** the same as
the file boundaries the inbox happened to have), which of them a canonical note already owns, where
primary ownership sits, and whether the cluster justifies a folder under its "folders emerge from
clusters" rule.

Which units merge into existing notes, which become new notes, which cluster into a new topic, which
are too thin to stand alone, and which terms the batch adds to the glossary.

Three or more units on a topic the vault has no home for is a **new folder**, not three loose notes.
Two units on one topic is usually one note with two sections. A single unit is just `update`.

Write the plan down before the first vault write — to `.wiki/intake-log.md` in step 6, never only
in the conversation. It is the resume record.

**`intake` combined with `where`** stops here: report the plan and write nothing at all, not even the
intake log.

#### Register the plan in a file, not in the conversation

**Write it to `.wiki/intake-log.md`** before the first vault write. A plan that exists only in the
running conversation is lost the moment the run is interrupted, and the next run re-derives it from
the folder — which is how material gets filed twice, or filed thinner the second time.

```
## Intake 2026-08-02 from .input/   [open]
- screenshot_01..03.png -> processes/onboarding.md ## Compliance checks  [merge]    [ ]
- notes-scratch.md      -> regulatory/target-market.md                   [new note] [ ]
```

- One line per unit: sources → destination and section → the rule that fired → a `[ ]` ticked in
  step 9, once that unit is written **and its second pass has closed**.
- The header carries `[open]`, and becomes `[done]` when every line is ticked.
- **This is the resume record.** An interrupted run reads the last block and continues from the
  unticked lines; it never re-inventories `.input/`.
- Before appending, check `wc -l .wiki/intake-log.md` and move every `[done]` block to
  `.wiki/intake-archive-<year>.md`, leaving at most the previous batch and this one. The archive is
  written and never read; the live file is read whole only when resuming.

### 6b. Delta pass — what of this batch is actually new

Per unit, with its destination open, run `references/placement-rules.md` → Rule 0. This is what
makes a re-dropped inbox a no-op: the check is per claim and by substance, so it holds however
the material was renamed, reformatted or re-exported. Report the batch totals
(`47 claims — 31 present, 12 new, 3 sharper, 1 conflicting`), and skip a unit whose every claim
came back `present`.

**A unit from `.input/articles/` or `.input/code-analysis/` is never skipped here**, even when every
claim came back `present`. It still goes through filing: its new claims into the notes, its keep
step, its `derived-from ::` back-edges on every note that holds its claims, and a `relates-to ::`
link from every other note whose subject it explains (`references/kept-sources.md`). Skipping it
here skips the keep step, and the article never reaches `articles/`.

### 7. Check the batch for contradictions

Per `references/conflict-detection.md`, per unit, against what the vault already says. A batch is
where contradictions cluster — an export that restates an old process, a scrap that supersedes a
note. Collect them in **one list** and present it once, before the first write; never one interruption
per unit. Under the big-file protocol, and in the one-file and one-path scopes, the list goes into
the end report and the run is never stopped.

### 8. Ask the validation question — before a single unit is written

**A required step, not a formality.** Ask once for the whole batch:

> Are you 100% sure this material is correct, or should it go on the validation list for someone to
> confirm?

- **Sure** → file normally, nothing else happens.
- **Not sure** → every unit in the batch gets a checkbox in `.wiki/todos_validations.md` and blank
  `validated from:` / `validated at:` fields on the note or section it lands in.

Once per batch, never once per unit — twelve identical confirmations is a prompt people stop
reading. But **never skipped**: material filed without anyone confirming it looks exactly as
authoritative as material someone checked, and that is what the validation list exists to prevent.

Full rules in `references/tracking.md` → Validation gate.

### 9. File one unit at a time — and prove each one landed before starting the next

In the whole-inbox scope, plan the whole inbox in steps 3–8; **file it one unit at a time.** In the
other two scopes the unit is the current file (Pick the scope, above). With a file over 1000 lines in the inbox, the
big-file protocol above applies instead (Read at most 1000 lines of a file). A unit is one piece of material,
so it is usually one source file and sometimes several (five screenshots of one whiteboard). Nothing
about the next unit is read until the current one is written **and verified**.

| | Why |
|---|---|
| **One unit at a time** | Each unit means reading the destination, deciding, writing, linking, indexing, and proving the source landed. Three of those interleaved is how the verification degrades into agreeing with the notes |
| **Verified before the next starts** | `references/second-pass.md` re-reads the *source*. A source filed three units ago is out of context, and re-reading it then costs more and finds less |
| **Each unit finishes completely** | Written, tagged (`tags.py set`), linked, index updated, second pass closed, intake log marked — a point the run can stop at with nothing half-done |
| **The next unit reads the plan, not the folder** | The step-6 plan is what is left. Re-inventorying `.input/` mid-run re-reads material already filed |
| **Say where you are between units** | "4 of 14 filed, next: the MiFID scraps." A silent ten-minute run looks identical to a hung one |

Per unit, in this order:

1. Run `references/modes/update.md` steps 5–9 — read candidates, conflict check, validation gate,
   place, write, link, index.
2. Run the **second pass** on every source file in the unit, per `references/second-pass.md`:
   extract the baseline, `cover` the notes against it, double check both directions, self-critique,
   collect the open questions. Write the gaps it finds **now**.
3. **Keep the source, if it came from a reserved inbox folder** — only now, after its second pass
   closed:

   ```bash
   python3 scripts/keep_source.py --vault . keep <source> --derived <note> --derived <note>
   ```

   `--derived` names every note that holds a claim of the source: the notes you wrote into **and**
   the notes whose lines made a claim `present`.

   Then `tags.py set` on the kept path, the `derived-from ::` back-edge in each derived note's
   `## Related` section, and the kept source's index line. A source that failed its second pass is
   **not** kept: archiving an artifact whose knowledge never reached the notes is the opposite of
   what keeping it is for. A copy that fails is a reported warning and never reverses the filing
   (`references/kept-sources.md`).

   **Improve the kept articles the unit touches, whatever folder the unit came from.** Run
   `python3 scripts/keep_source.py --vault . derived <note>` for each note you wrote into. Each kept
   article it lists covers the unit's subject: write the unit's addition or fix into that article as
   well, and record it with `enhanced` (`references/kept-sources.md` → Improving a kept article).

4. Mark the unit's line in the intake log `[x]` — **only once its second pass closed.** A unit whose
   second pass is still `open` keeps its `[ ]`, and the run says so.
5. **Move the unit's source files out of the inbox, now**, to `.wiki/.trash/.input/<path>`, without
   asking (A filed file leaves the inbox at once, above), unless the run has `keep-inbox`. Then start
   the next unit.
   **A file from `.input/articles/` or `.input/code-analysis/` moves only after its kept copy exists.**
   Run `python3 scripts/keep_source.py --vault . list --kind <folder>` and find the file's
   `source_file` in it. Not there → run item 3's `keep` now, then move it. An article moved to the
   trash without its kept copy is an article the vault lost.

The intake log is what makes the run resumable — a unit written but not logged gets filed twice, and
a unit logged before its second pass carries a mark that says "verified" about work nobody checked.

The open-question cap is **per unit** (5), and a question already answered for one unit is not
re-researched for the next.

One unit per write operation, under ~200 lines.

Order across units: merges into existing notes first, then new notes in existing folders, then new
folders. If the run is interrupted, the vault is left with the least structural churn — and the
early units are the cheap, low-risk ones.

**A unit that produced a correction slows the rest down, not speeds them up.** If the second pass on
one unit found a real loss, the next unit's first pass is the one that produced it — extract before
deciding the structure, and expect to find the same loss again.

The validation answer from step 8 applies to every unit — do not re-ask per unit.

### 10. Once, at the end, for the whole batch

```bash
python3 .agents/skills/local-wiki/scripts/contributors.py record \
  --user-id <user_id> --path <each file> --type added|edited --vault <vault>
python3 .agents/skills/local-wiki/scripts/graph.py scan --since-manifest --vault <vault>
python3 .agents/skills/local-wiki/scripts/memory.py --vault <vault> record --mode intake \
  --decision place --target <the batch's main destination> --rationale "<why>" --user-id <user_id>
python3 .agents/skills/local-wiki/scripts/memory.py --vault <vault> promote --json
.rag/bin/rag update --quiet
```

Never per unit. One episode for the batch's shape, not one per file — and any
promotion `promote` reports goes in the report, by id (`references/agent-memory.md`).

### 11. Report

Grouped by destination, not by source file — the user wants to see what their vault gained:

```
Filed 14 items from .input/ into 6 notes:

processes/onboarding.md
  - merged 5 screenshots into ## Compliance checks, added a mermaid flowchart
regulatory/  (new folder)
  - target-market.md (new) - from 3 scraps
  - suitability.md (new) - from 2 scraps

Not filed (2):
  - invoice-scan.pdf - unrelated to anything in the vault
  - IMG_4471.png - no readable content
```

Then the second-pass line, which is never omitted — a batch with nothing to report there is a batch
whose verification did not run:

```
Second pass: 14/14 files closed, 41 units recovered, 3 invented claims removed, 2 files still open
```

Then the standard blocks (`references/modes/update.md` → Report) for questions, normalizations,
links, glossary, index repairs, validation, and the `.rag`/graph line.

End by listing the files moved out of the inbox, and every file left in it with the reason it
stayed. Never ask whether to clear the inbox: each filed file already left it in step 9.

## Deciding a new folder

Rule 4 of `references/placement-rules.md`, with the batch as evidence. Justified when 3+ units share
a topic, **and** no existing folder's `Place here:` line covers it without becoming untrue, **and**
the topic sits at the same conceptual level as the vault's existing folders.

The new folder gets its `Place here:` line in the index immediately, before its notes are written.

A new top-level folder in a vault whose structure was deliberately accepted at `init` deserves a loud
flag in the report — the accepted structure is recorded in `.wiki/structure-accepted.md`, and this is
a departure from it.

## Closeout

End with the checklist (`SKILL.md` → Closeout checklist). For `intake` the mandatory lines are:

session startup (READY token) · git safety · **domain context read** · units filed (count) ·
**second pass closed (files closed / files in batch)** · conflict check · validation gate ·
links · index updated · intake log updated · **kept sources (count, or `[-]` when the batch had
none)** · contributors recorded · graph rescanned ·
**search stated** · search index refreshed · **filed files moved out of the inbox (count, and files left with their reason)** ·
**progress file cleared (`[-]` when no file was over 1000 lines)**

The last one is the one most often missed: a filed file still in the inbox makes the line `[ ]`, never absent.

## Edge cases

- **Batch is huge (50+ items)** — report the inventory and propose a scoping cut before filing
  everything blind. This is the one place asking is cheaper than guessing. It applies only in the
  whole-inbox scope, and never under the big-file protocol.
- **An item is already in the vault verbatim** — skip it, list it under "already filed". A kept
  copy under `articles/` or `code-analysis/` does not count: the item is checked claim by claim
  against the notes (`references/placement-rules.md` → Rule 0).
- **Two units duplicate each other** — merge them into one unit at step 4.
- **A file can't be read** — list it as not filed, with the reason. Never guess contents from a
  filename.
- **A whole subfolder in the staging area is one topic** — treat it as a unit boundary; the user's
  own grouping is evidence.
- **A unit's second pass will not close** — its uncovered units stay listed, its intake-log line
  stays `[ ]`, and the batch continues with the next unit. Never mark it filed to keep the report
  tidy.
- **`.input/` is empty** — say so and stop. That's the normal state of a drained inbox.
- **Run interrupted** — resume from the last block of `.wiki/intake-log.md`, never from `.input/`:
  continue at the first unticked line. Every filed unit is already ticked and its file already moved
  out, so nothing is filed twice.
