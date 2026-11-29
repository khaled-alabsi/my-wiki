# Integrate mode — make a file copied into the vault part of the wiki, where it sits

**Trigger:** the user asks for it by word: `mode=integrate`, "integrate this", "integrate
<path>". The path is a file or a folder the user copied straight into the vault tree, outside
`.input/`, with no filing.

**What it does:** the file stays where the user put it, with its text. You add to it what a filed
note has (tags, links, a `## Related` section, answers to its open questions, the vault's own
terms), and you add to the rest of the wiki what the file brings (facts written into the notes that
own their subject, links back, an index line, glossary terms).

`<skill>` below is the local skill's folder, `.agents/skills/local-wiki`, when you run inside a
vault; in the global `wiki` skill it is that skill's own folder. Every script takes `--vault <vault>`
where it accepts one.

## Take the right path, or hand it to the mode that owns it

| The path | What you do |
|---|---|
| Inside `.input/` | Run `references/modes/intake.md` in its that-path-only scope instead, and say so in one line |
| Under `articles/` or `code-analysis/` | Leave it: a kept source is written only by `keep_source.py`. Say so in one line |
| Under `.wiki/`, `.agents/`, `.rag/`, `.obsidian/`, `.git/`, or the vault's `index.md` | Refuse in one line: that is machinery, never a note |
| Does not exist | Say so in one line and stop |
| A markdown file anywhere else | Integrate it (below) |
| A folder anywhere else | Integrate its markdown files one at a time (Integrate a folder one file at a time, below) |

A non-markdown file a markdown file links (an image, a PDF) is that note's resource: it stays, and
the note keeps linking it. A non-markdown file nothing links is listed in the report as not
integrated, with its path; it is never deleted or moved.

## Never move, rename or merge the file

**The user chose the place.** You never move, rename, split into new files or merge the file, not
even when another folder fits better or a note on the same subject already exists. Run the placement
ladder (`references/placement-rules.md`) on the file as `where` would, and when it names another
place, or a near-duplicate note, write that in the report with the reason. Changing the place is a
`refactor` the user asks for.

## Keep the original before the first edit

Before you change one byte of the file, copy it to `.wiki/.trash/<its path>` (a name already there
gets a `-2` suffix, never an overwrite). That copy is what step 6 checks against, and how the user
gets the old version back.

## Change the file's own text only in these ways

The file keeps its text. Everything you do to it is an addition, except these changes:

1. **The vault's term for a variant**, at `certain` confidence (`references/glossary.md` →
   Normalization).
2. **A link around words already in a sentence** (`references/linking.md`). The words stay.
3. **An open question closed** with an answer from the vault, cited (`references/open-questions.md`).
4. **The tags line**, through `tags.py` only (`references/tagging.md`).
5. **Project bookkeeping removed**: ticket and story numbers, Jira links, translation keys and
   markers, and people's names (`references/ingest-sources.md` → Lose nothing, the list of what may
   be dropped). The fact on the same line stays: "WTPN-7798: the account opens after the identity
   check" keeps "The account opens after the identity check".
6. **Raw material rewritten into a note**, only when the file is one of the forms the wiki never
   holds as written: a transcript, a chat, a user story, a Confluence export with its page chrome,
   or a report of a filing. Then you rewrite it at the same path into the form intake would give it
   (`references/ingest-sources.md`, the section for that kind; `references/note-shaping.md`),
   losing no claim, and step 6 proves it with the second pass.

**Never:** reword, shorten, reorder or drop anything else. A diagram missing for a process the file
describes is added under its steps, never in place of them (`references/ingest-sources.md` →
Diagrams).

## Integrate one file

Run the git check once per run (`references/git-safety.md`), and read `.wiki/domain-context.md` and
`.wiki/knowledge-profile.md` (when it exists) once per run, before the first file.

### 1. Read the file

Run `wc -l` on it. Read it whole when it is 1000 lines or less; otherwise read and integrate it in
parts of at most 1000 lines, each ending at a heading (`references/modes/intake.md` → Read at most
1000 lines of a file). Run `scripts/progress.py start <file>` first: for a file over 1000 lines
or 20 images it cuts the parts and keeps the resume record exactly as intake's big-file protocol
says: `part`, `image` for every image opened, `unit`, `decide`, `report` and `part-done` per part,
`show` first after a compaction, and `done` as the file's last step, after its log line is `[x]`. Open every image it links. Decide whether it is a note or raw material
(change 6 above).

### 2. Find what it relates to

For each subject the file covers, search the vault: `.rag/bin/rag` (`references/rag.md`), the
index (`grep -n` the folder line or term, never the whole `index.md`), and
`python3 <skill>/scripts/graph.py --vault <vault> suggest --path <the file>`. Open every candidate note
before you write anything from it.

### 3. Check for contradiction

Per `references/conflict-detection.md`, every claim of the file against the notes you opened. A
contradiction never stops the run: leave both notes as they are, and list each contradiction in the
report with the two lines side by side, so the user decides.

### 4. Enrich the file

In this order, each by its own reference: the bookkeeping removed (change 5); terms normalized
(change 1); open questions answered (change 3); inline links (change 2); a `## Related` section with
a typed relation and a one-line reason per related note (`references/linking.md`); its tags set
with `tags.py set` (adding the nodes the tree lacks with `tags.py add`, parents first); a diagram
added where a process has none, checked with `python3 <skill>/scripts/mermaid_validator.py <file>
--quiet`. Follow the vault's own link style and frontmatter.

### 5. Enrich the rest of the wiki

- **Facts into the notes that own them.** For each claim of the file, take the note whose subject
  is exactly that claim's subject, and give the claim a verdict against it
  (`references/placement-rules.md` → Rule 0). `new` or `sharper` is written into that note, in its
  own style, with a link to the integrated file. `present` writes nothing. A claim no note owns
  stays only in the file.
- **A link back from every related note**: a `## Related` line in each note you linked from the
  file, with the reason (`references/linking.md`).
- **Kept articles**: for each note you wrote into, run `python3 <skill>/scripts/keep_source.py
  --vault <vault> derived <note>`, and improve each article it lists as `references/kept-sources.md`
  → Improving a kept article says.
- **The index**: the file's line under its folder; for a folder the index has no section for (a
  folder the user copied in), the folder's section with its `Place here:` line first
  (`references/index-format.md`); every term the file defines into the `## Business Glossary`
  (`references/glossary.md`).

### 6. Prove nothing was lost

- **A note**: run `diff .wiki/.trash/<its path> <file>`. Every line the diff shows as removed must be
  one of changes 1, 2, 3 or 5. Any other removed line is put back, now.
- **Raw material** (change 6): run the second pass on the trash copy as the source, against the file
  and every note step 5 wrote into (`references/second-pass.md`). A file whose second pass does not
  close is not integrated: its log line stays `[ ]` and the report names its open claims.
- **Every note you wrote**: search it for ticket numbers and people's names
  (`references/ingest-sources.md` → Search every note you wrote for ticket numbers and people's
  names).

### 7. Log it

The intake log gets one line per file, under one block header for the run,
`## Integrate <date> <path>   [open]`, written when you take the file and marked `[x]` when step 6
passed. The header becomes `[done]` when every line is `[x]`. Before appending, apply the log's size
rule: the section of `references/modes/intake.md` whose heading starts "Register the plan".

## Integrate a folder one file at a time

Take the next file with this one command, and look at nothing else in the folder:

```bash
find "<folder>" -type f -name '*.md' | sort | awk -v last='<path just integrated>' '$0 > last' | head -1
```

Leave out the `awk` part for the first file. Integrate that file completely (steps 1 to 7), say one
line ("3 integrated, next: <path>"), then run the command again, until it prints nothing. Never
list, count or open the folder's other files ahead of their turn, and never stop or ask until the
folder is done. A file whose step 6 fails keeps its `[ ]` line, and the next file is taken.

After a compaction, read `SKILL.md` and this file again, then the last `## Integrate` block of
`.wiki/intake-log.md`, and go on after its last `[x]` line.

## Once, at the end of the run

`python3 <skill>/scripts/tags.py --vault <vault> check` (a non-zero exit is cleared in this run),
`graph.py scan --since-manifest`, `contributors.py record` for every file written,
`memory.py record --mode integrate` for each link or placement decision that could have gone
another way, then `memory.py promote`, then `.rag/bin/rag update --quiet`.

## Report

```
Integrated 3 files from billing/imported/:

billing/imported/fees.md
  - 4 tags, 3 inline links, ## Related with 3 notes, 1 question answered, 2 terms normalized
  - 2 ticket numbers and 1 name removed; diff check OK
  - facts added to: billing/fee-schedule.md (2 new, 1 sharper)
  - fits better in billing/fees/ (its Place here line covers fee rules): left in place

Not integrated (1): billing/imported/scan.pdf (no note links it)
Contradictions (1):
  billing/imported/fees.md: "The fee is charged monthly."
  billing/fee-schedule.md:  "The fee is charged every quarter."
```

Then the closeout (`SKILL.md` → Closeout checklist), with these lines: skill read, git safety,
original kept, conflict check, file enriched, other notes enriched, links, tags, index updated,
loss check (diff or second pass), bookkeeping search, graph rescanned, episode recorded, search,
search index refreshed.
