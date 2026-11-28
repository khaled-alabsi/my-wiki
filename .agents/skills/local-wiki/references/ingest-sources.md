# Reading the incoming material

<!-- sync: local-wiki-ingest-sources v1 -->

Before anything can be placed, whatever the user handed over has to become an intake summary:
**topic, key facts, entities, shape.** This file covers how to get there from each source type, and
what must never be added along the way.

## The two rules that outrank the rest

### 1. Transcribe, don't author

**Nothing is added.** The note that lands in the vault contains what the source contained.
Not what it implies, not the surrounding context you happen to know, not the tidy version. If a
screenshot is cut off mid-sentence, the note says so. If a term is ambiguous, it stays ambiguous
and gets marked, not resolved.

Anything genuinely uncertain is marked in the note itself:

```
- Threshold: 15,000 EUR (screenshot cut off — verify)
```

### 2. Lose nothing

**The pass from source to vault is lossless.** Every distinct claim, value, name, step, condition,
exception, qualifier and edge case in the material lands somewhere in the vault. Summarizing,
condensing, "capturing the essence", keeping the highlights and dropping a detail because it looked
minor are all the same failure, and it is the one failure this skill cannot recover from: the
source goes back to the inbox or the bin, and what was dropped is gone.

**Exactly six things may be dropped. The list is exhaustive:**

1. **Chrome** — navigation, cookie banners, "Copy code", repeated page headers, cue timestamps.
2. **Speech artifacts** — filler, false starts, repetition, a sentence the speaker then restated.
   The claim survives; only the noise around it goes.
3. **Formatting the destination replaces** — the source's own heading ladder, its bullet markers,
   its numbering. The structure changes; the facts inside it do not.
4. **A claim the vault already states, verified by opening the note and reading the line.** Not
   assumed from a similar heading, not inferred from the index, not "it's probably covered".
5. **Jira links and story or ticket numbers, from any source** — any link to a Jira ticket or story,
   such as `https://jira.somedomain/browse/WTPN-13683?src=confmacro`, and any bare number such as
   `WTPN-7798`. You remove it and do not follow, read or file it; the fact beside it stays. The words around it stay; when the link is the only text of a line or a table
   cell, the line or cell goes with it. **Why:** a story link carries nothing the vault keeps.
   **Translation bookkeeping goes the same way**: whether a text needs translating or not
   ("translation required: yes", "Übersetzung: nein", "no translation needed"), a translation key
   (`checkout.button.submit`, `i18n.account.title`), a key's status and a translation column or
   ticket. You remove it and keep the fact beside it, including the text the user sees on the
   screen ("the button reads *Konto eröffnen*"). A line or table cell holding only translation
   bookkeeping goes with it. **Why:** whether a label is translated, and under which key, is how
   the work was organised, not what the business does.
6. **The name of any person, from any source, and what a Confluence page holds besides business
   knowledge** — authors, owners, reviewers, contacts, @-mentions, the person a decision or a
   comment is credited to; the frame of a user story ("As a … I want … so that …"); and a Confluence
   page's own metadata, as the section "Confluence pages — read in parts, cleaned while read" below
   lists. A person's role stays when the material gives one ("the product owner approves"); the
   name goes.

Anything else is written, including — especially — the parts that look like detail:

- a number, a threshold, a date, a currency, a percentage, an identifier, a system name
- a condition, an exception, a "except when", a "only if", a "but not for"
- a qualifier: "usually", "since 2024", "for retail clients only"
- a system, product or company name, a role, an owning team, an authority (never a person's
  name: drop 6)
- an example the source gave, and the reason it gave for anything

**"Too long" is never a reason to drop anything.** A 3,600-line transcript that becomes 900 lines of
notes is the correct outcome, not a problem to fix. Material that feels too long for one note
**splits into more notes** (`references/placement-rules.md`), and it never gets compressed to fit.
Length is a structure decision; content is not negotiable.

**A claim that is more specific than what the vault already says is new.** The note says "above a
threshold" and the material says "above 15,000 EUR" — that is not a duplicate, that is the fact the
note was missing.

#### The completeness check — before any unit is reported as filed

Walk the unit's own `Key facts` list and name, for each one, the file and section it landed in. Any
claim with no destination is written now, or it is listed in the report as deliberately dropped,
with which of the six allowed drops applies. A unit reported as filed while one of its claims is
unaccounted for is a failed filing, whatever else the run did well.

**This check is necessary and not sufficient, because the list it walks is your own.** A pass that
thinned the material while extracting it produces a `Key facts` list that is already thin, and
walking that list confirms the thinning. Measuring against the **source** is the second pass, and in
`intake` it is a gate rather than a suggestion: `references/second-pass.md`, run per source file
before that file is marked filed.

#### Search every note you wrote for ticket numbers and people's names

**Trigger:** you wrote or changed a note, from any source, in any mode.

**Do:** before the note counts as written, search it:

```bash
grep -niE '\b[A-Z][A-Z0-9]{1,9}-[0-9]+\b|jira|/browse/|@[A-Za-z]|translat|übersetz|i18n|\b[a-z]+(\.[a-zA-Z0-9_]+){2,}\b' <the note you wrote>
```

- Every translation marker and translation key it finds ("translation required: no",
  `checkout.button.submit`) is removed; the fact on that line stays. A dotted hit that is a file
  name, a host or a Java package the material describes stays.

- Every Jira link and every story or ticket number it finds (`WTPN-7798`) is removed; the fact on
  that line stays. A hit that is a business identifier the material defines as one (a norm such as
  `ISO-20022`) stays.
- Then read the note's lines once more for a person's name the search cannot see ("agreed with
  Anna Schmidt", "contact: M. Weber"). Each one is removed, or replaced by the role the material
  gives.

**Never:** report a note as written while the search still finds a ticket number or a person's
name in it.

**Why:** notes were filed with story numbers and names in them although the rules banned both; no
step checked the written note, so a number copied with its fact stayed in the vault.

#### Write only knowledge in a note, never what you did with the source

**Trigger:** you write or change a note, from any source, in any mode.

**Do:**

- Write in the note only what is true about the subject: the facts, steps, rules and pictures the
  source holds.
- Put every decision about the source in the run's report or the intake log, never in the note:
  what you dropped, what you kept, which figure you left out and why, what the source did not say,
  which page something came from.
- Before the note counts as written, search it and remove every hit that tells how the filing went:

```bash
grep -niE 'not kept|was dropped|dropped|omitted|skipped|left out|in the source|the source (says|shows|has|gives)|no caption|\b(figure|fig\.|page|slide|image) [0-9]+\b' <the note you wrote>
```

  A hit that is part of the subject stays ("the form has no caption field").

**Never:** write a line such as "**Figure 5 (page 10).** A screenshot with no caption text in the
source. The entry point it shows is already in step 1, so the picture is not kept." That line belongs
in the report. In the note it is noise a reader has to skip, and it names a file the vault does not
keep.

**Why:** notes were filed with lines that reported the filing itself (a figure left out, a page
number, what the source lacked), because the reason for a drop was written where the knowledge goes.


## Screenshots and images

1. Read the image and transcribe its **informational content** — text, values, labels, table
   contents, the structure of a diagram. Not its visual appearance.
2. Tables become markdown tables or bullet lists, whichever the vault uses.
3. Diagrams, flowcharts, whiteboards become a step list — and a mermaid block (see Diagrams below).
4. UI screenshots: capture what the screen *says* (field names, values, states), not the layout,
   unless the layout is the point.
5. Unreadable regions are stated as such. Never fill them from context.
6. If the vault stores attachments and the image itself carries value beyond its text (a real
   diagram, a chart), save it to the vault's attachments location and embed it alongside the
   transcription. Pure text screenshots don't need saving.

Multiple screenshots of one continuous thing (a scrolled page, a sequence of steps) are one intake,
assembled in order — not several placements. In a batch, this grouping is decided up front
(`references/modes/intake.md` → Group related items) from filename sequence, mtime clustering, and
content continuity.

### Read every image a file links, then redraw it, keep it, or drop it

**Trigger:** a file you are filing links an image: `![Figure on page 1](resources/figure-01.png)`,
`<img src="…">` or `![[diagram.png]]`.

**Do:**

1. **Open each linked image with your file-reading tool**, in the part of the file where its link
   stands, before you file that part. The link text and the file name ("Figure on page 1",
   `figure-01.png`) say nothing about what the image shows.
2. **Decide for each image which of four it is**, from what you saw in it:
   - **Redraw as mermaid**: a process, a flow, a sequence between systems or roles, a status
     lifecycle, a decision tree, systems connected by arrows. Write it per Diagrams below and
     validate it.
   - **Redraw as a formatted block**: a table becomes a markdown table; a form or a screen becomes a
     list of its fields with their values and states; a slide of text becomes bullets; a picture of
     code or configuration becomes a fenced code block.
   - **Keep the image**: a redraw would lose what it shows: a chart with plotted values, a photo, a
     map, a layout whose look is the point. Write what it says as text too, and keep the image per
     item 6 above, or in the kept source's folder for `.input/articles/` and `.input/code-analysis/`
     (`references/kept-sources.md`).
   - **Not needed**: a logo, an icon, a decoration, a page header, or an image that only repeats the
     text beside it. Compare it fact by fact with that text before you drop it; a fact only the image
     holds makes it one of the three above.
3. **Every fact in the image is written, whatever you chose**: each label, value, arrow, condition
   and step. An unreadable region is marked as unreadable.
4. **List each image's choice in the run's report**, one line each:
   `resources/figure-01.png → mermaid flowchart in processes/account-opening.md ## Steps`.
5. **A linked image that is not there is reported** in the run's report and in `.wiki/wiki_gaps.md`.
   You never guess what it showed.

**Never:** file a part whose images you have not opened; judge an image by its link text or file
name; copy a link to an inbox image (`.input/…/resources/…`) into a note, because it breaks when the
inbox file moves to the trash.

**Why:** an exported page often holds its process diagrams only as images. A link left unread drops
that process from the vault, and a link copied unread into a note points at a file that is about to
be deleted.

## Pasted text

- Preserve the author's structure — headings, lists, numbering — since it's evidence of the shape.
- Strip only chrome: navigation text, cookie banners, "Copy code" buttons, repeated headers.
- Keep code blocks fenced and language-tagged.
- Long paste that's really several topics → split it (see `references/placement-rules.md` →
  Splitting incoming material).

## A folder the user points at

A staging/inbox/dump folder is a **batch**, and batches are handled by
`references/modes/intake.md` — inventory and group first, extract second, decide the whole batch's
structure third. Everything in this file still applies, but per **intake unit** (a group of files
that are one piece of material) rather than per file.

Nothing in the folder is edited. A file in the vault's `.input/` moves to the trash once it is filed
(`references/modes/intake.md` → A filed file leaves the inbox at once).

## A file the user points at

Read it fully before deciding anything. If it's already markdown and already well-structured, the
placement decision may be "move this file into the right folder and index it" rather than merging
its content into another note — but the user's own file naming and structure survive intact.

**Unless it is a transcript.** A recording's transcript is never moved into the vault as a file,
however tidy it looks — see Recordings, presentations and discussions below.

## Web content and links

Only usable if the content is actually available — fetched, pasted, or otherwise in hand. A bare URL
with no content is not intake material: file the link itself under the right note with a one-line
description of what it is, and say that's what happened.

Always record the source URL in the note, in the vault's own citation style if it has one.

## Recordings, presentations and discussions — a transcript

A transcript is **raw knowledge, not a note.** What lands in the vault is what the recording taught;
the transcript itself never lands — not as a note, not as an appendix, not "kept for reference".
Copying a transcript out of the staging folder into a file and calling it filed is the worst
outcome this mode can produce: it moves bytes, indexes dialogue nobody will read, and leaves the
knowledge exactly as unfindable as it was in the inbox.

**Detect one before deciding anything else.** Any of these makes the material a transcript:

- a `.vtt`, `.srt`, `.sbv` or `.ttml` extension, or a `WEBVTT` first line
- cue timestamps — `00:00:08.059 --> 00:00:08.459`
- speaker tags — `<v Coric, Kristofor>`, or `Name:` opening most lines
- a wall of attributed spoken sentences, however it was exported — Teams, Zoom, Otter, or a
  recording somebody typed up by hand

An agenda, a slide export or a written meeting summary is **not** a transcript; it is pasted text or
a file, and the sections above cover it. A transcript *plus* the slides it goes with is one intake
unit, read together.

### Extraction is not summarization

A summary keeps the gist and drops the detail, which is exactly backwards: the recording is worth
processing *because* of the detail. Extraction keeps **every distinct claim** and throws away only
the speech — the filler, the repetition, the false starts, and the order somebody happened to say
things in.

A four-line "key takeaways" list out of a ninety-minute recording is a failed extraction, and so is
a verbatim copy. The right output is usually several notes' worth of structured knowledge: a process
with its steps, two or three definitions, a comparison table, a decision, and a short list of what
was left open.

### The passes, in order

1. **Reconstruct the prose.** Drop cue ids and timestamps, fold speaker tags into plain attribution,
   and stitch sentences that a cue boundary cut in half. Mechanical only — nothing is interpreted
   yet, and this reconstruction is never written to the vault.
2. **Keep the discussion; it is the most valuable part.** The presented half is the speaker's
   prepared model of the domain. The Q&A, the interruptions and the side arguments are where that
   model gets bounded, corrected and made concrete — the exceptions, the real thresholds, the "well,
   except when". Treat questions and answers as first-class source material, never as noise around
   the presentation.
3. **Segment by topic, not by time.** The recording's order is the order somebody spoke in, not the
   structure of the knowledge. Gather everything said about one topic into one place, wherever in
   the recording it was said: an answer at minute 70 belongs with the statement at minute 12 that it
   corrects.
4. **Turn each topic into an intake unit**, and run the normal summary on it — topic, key facts,
   entities, terms, open questions, shape. **One recording is many units.** A recording that yields
   exactly one note almost always means the segmentation never happened.
5. **Convert speech into statements.** "so basically what we do is, we, yeah, we take the Depot and
   then the manager kind of decides" becomes "The portfolio manager decides which securities the
   Depot holds." The claim survives, in the vault's vocabulary; the speech does not.
6. **Classify every claim by what kind of claim it is**, because speech mixes them freely and a note
   that flattens them is wrong in a way nobody can detect afterwards:

   | What was said | What lands in the vault |
   |---|---|
   | How something works, stated as fact | A plain claim |
   | A plan or an intention — "we'll probably add that next year" | Marked as planned, dated, attributed |
   | A hedge — "I think", "not sure", "roughly" | The claim, marked uncertain, keeping the speaker's own qualifier |
   | A question that got an answer | The resolved statement, never the Q&A form |
   | A question nobody answered | An open question (`references/open-questions.md`) |
   | A correction of something said earlier | Only the corrected version |
   | Two speakers disagreeing | Both positions, attributed, flagged unresolved |
   | A number, threshold, name or identifier | Verbatim, marked `(heard, verify)` when the export garbled it |
   | Greetings, scheduling, "can you see my screen", demo narration | Dropped |

7. **Attribute only where it carries weight** — who owns a thing, who decided, who disagreed, who is
   the authority for a claim the vault cannot otherwise check. Everything else loses the name: a note
   reading "Kristofor said the Depot holds securities" has turned a fact into a quote.
8. **Mark the gaps; never fill them.** A speaker points at a slide you do not have, or says "the
   usual process" and moves on. That is a hole in the material: state it as one, and put it in the
   vault's gaps log if it has one. Filling it from general knowledge is the failure this whole file
   exists to prevent.
9. **Cite the recording once per note it fed** — its title and date, in the vault's citation style.
   Timestamps are not reproduced; they point into a file the vault does not keep.

### Where the raw file ends up

Nowhere in the notes tree. Once it is filed, it moves from the inbox to `.wiki/.trash/.input/`, like
every filed file (`references/modes/intake.md`). A user who explicitly asks to
keep the recording gets it saved to the vault's attachments location, never as a note and never
indexed as knowledge.

### Reading a long one

An hour of speech is a few thousand lines. Read it **once**, in order, in as few passes as the
reconstruction needs, then work from the segmented units rather than the file. Re-opening the
transcript per unit is how one recording costs more context than the entire vault it is being filed
into.

### Meeting and conversation notes that are not transcripts

Somebody's written-up notes of a meeting follow the same doctrine at much lower cost: decisions and
the reasoning behind them are the durable part and belong in the note, action items go wherever the
vault already tracks them, and attributions stay only where they carry weight.

### Chats between people or with an AI — converted before filing

A chat is a conversation: turns that alternate between two or more parties, or between a person and an AI.
Detect it by that alternation, not by a label. Some chats carry labels (`User:` / `Assistant:`, `Human:` /
`AI:`, a chat app's name-and-time headers). Others carry none at all: copied sentences where one party's
statements are answered by another's. It matches the transcript detection above, so the transcript passes
apply to its content. Before those passes, the chat
is converted into one of the formats below, chosen by what the chat is. The converted document is what
gets filed; the raw chat never lands, as with a transcript.

Choose the format by the chat's shape:

- **Tutorial** — one party teaches or walks the other through a task, process or concept. Output:
  prerequisites, numbered steps in the order taught, each step's example and its result, the pitfalls
  raised, and any open questions.
- **Topic report** — people discuss a subject, compare options or decide something. Output: one section
  per topic, the positions stated, the decision with who reached it where one was reached, unresolved
  disagreements marked unresolved, and open questions.
- **Q&A** — a sequence of questions and answers that stand on their own. Output: one entry per question,
  phrased as a question, with its resolved answer. A question with no answer stays open.
- **Others** — when the chat fits none of these (a negotiation log, a brainstorm, a support thread), name
  the shape that fits and write the sections that shape needs. Never force it into the three above.

A mixed chat takes the format of its dominant part, and a part of another shape becomes a section of that
format. Segment by topic before choosing a format, as the passes above do.

Rules that hold in every format:

- **Every claim in the chat is kept**, as the lossless rule above requires. Only chat chrome (greetings,
  "brb", typing notices, timestamps) and speech artifacts are dropped.
- **A party the material does not name is never given a name.** It is called by its order in the chat:
  `first party`, `second party`. Its role (person or AI) is written only when the material states it.
- **An AI turn's claims are marked as the AI's, unverified**: `(AI-stated, unverified)`. When the material
  does not say which party is the AI, its turns are marked `(unattributed, unverified)` instead. An AI's
  statement is not a source of fact about the domain. It becomes one only when a person in the chat confirms
  it, and the note then says who confirmed it.
- **A correction made in the chat replaces the wrong version.** The correction is kept with its source;
  the wrong statement is dropped.
- **A person's turn is attributed only where it carries weight**, as the transcript rule says.
- The converted document is written in its own words, in the vault's vocabulary, and never from general
  knowledge.

## Confluence pages — read in parts, cleaned while read

**Trigger:** a file sits in `.input/confluence/` (any case of the name), or a markdown file shows it
was exported from Confluence: `confmacro` or `/wiki/spaces/` in its links, `/display/` or
`pageId=` URLs, "Created by", "Last updated", "Page tree" or macro leftovers such as `{toc}`,
`{expand}`, `{jira}`. A file in that folder is a Confluence page whatever it looks like.

**Do:**

1. **Read it in parts, never whole.** Check its line count first (`wc -l`). Read at most 1000
   lines per part (`references/modes/intake.md` → Read at most 1000 lines of a file), ending each part at a heading where one is near. Clean, extract and file each part
   before you read the next. Keep a short running list of the units filed so far, so the next part
   continues the same notes instead of starting new ones.
2. **Clean each part before you extract from it.** Remove:
   - the name of every person: authors, owners, reviewers, contacts, @-mentions, "assigned to",
     "agreed with". A role stays when the material gives one ("the product owner approves") — the
     name goes.
   - story, ticket, epic, sprint and release numbers (`WTPN-13683`, "Sprint 42"), and every Jira link
     (drop 5 above).
   - the page's metadata: author, dates of creation or edit, version, watchers, labels, comments,
     likes, page history, breadcrumbs, the page tree, table-of-contents and other macro leftovers.
   - status and meeting bookkeeping: "in review", "TODO @name", decision logs that only say who
     decided and when.
3. **Turn every user story into business knowledge; never file the story.** A story ("As an advisor
   I want to …, so that …"), its acceptance criteria and its examples are read for the business they
   hold: the rule, the condition, the step, the data field, the reason. Those go into the notes as
   plain statements ("An account is opened only after the customer's identity is verified"). The
   story's frame goes: "As a …", "I want", "so that", the story title, its number, its status and
   who wrote it. Every acceptance criterion that states a rule becomes a rule in the note.
4. **Keep every business fact, every process and every diagram**: rules, conditions, thresholds,
   system and product names, data fields, steps, roles, decisions with their reasons, and every
   diagram the page holds or describes, redrawn as mermaid per Diagrams below. Open every image the
   part links and decide it per "Read every image a file links" above. Lose nothing of these
   (rule 2 above).
5. **Run the second pass on the cleaned part** (`references/second-pass.md`). A unit removed in
   step 2 or 3 is declined with drop 6, never left uncovered.

**Never:** read a whole Confluence file in one call, file a person's name, a story number or a user story, or keep
a fact out because it sat next to one: you remove the name and keep the fact.

**Why:** Confluence exports are long and full of names, ticket numbers and page history. Read
whole, one file fills the context before any of it is filed, and what is filed carries people and
stories the vault does not want.

## Diagrams

When the material describes a **multi-step process, workflow, state machine, or decision tree**,
write an inline mermaid block into the note, directly under the step list it visualizes:

````
```mermaid
flowchart TD
  A[Client submits form] --> B{Compliance check}
  B -->|pass| C[Open account]
  B -->|fail| D[Escalate to advisor]
```
````

- `flowchart TD` for processes and decision trees
- `sequenceDiagram` when the material is an exchange between actors or systems
- `stateDiagram-v2` for lifecycle or status transitions

Rules:

- Inline fenced block, in the note. Obsidian and GitHub render these natively — no separate file,
  no link to break.
- The diagram carries **only what the material stated**. No invented branches, no plausible-looking
  error paths that weren't described.
- Keep node labels short; the note's prose carries the detail.
- Past roughly 25 nodes, the process is too big for one diagram — split it by phase, one diagram per
  section, rather than producing something unreadable.
- Adding to a process that already has a diagram means **updating that diagram** in the same edit.
  A step list and its diagram disagreeing is worse than having no diagram.
- Don't add a diagram to material that isn't a process. A list of definitions, a reference table, or
  an observation gets no diagram.
- **A diagram already in the source is copied, never turned into prose.** A mermaid block goes into
  the note it belongs to as it stands, its terms changed only to the vault's canonical ones. A
  diagram in another language (PlantUML, a draw.io export, an ASCII drawing) is redrawn as mermaid
  with every node, arrow and label it had. Validate it like any diagram you write.


### Validate every diagram you write

**A mermaid block is not finished until the validator passes on it.** Run it on the note you just
wrote, every time, before the run reports success:

```bash
python3 .agents/skills/local-wiki/scripts/mermaid_validator.py <the note you wrote>
```

Exit 0 means clean. Exit 1 prints the file, the line, and what is wrong — **fix it and re-run**;
never leave a broken diagram in the vault and never report the note as filed with the validator
failing.

This is not optional and not a style check. Every rule it enforces is a diagram that silently
failed to render, and the two that fire most often are produced by ordinary content:

- **an unquoted `{` in a label** — every REST path template has one, and `A([GET /v1/{id}/x])`
  opens a diamond mid-label and kills the whole block;
- **unquoted parentheses in a square label** — `E[fetchX()]` has balanced parens and still dies,
  because `(` is a shape token everywhere in an unquoted label.

Both are invisible when you re-read the diagram, which is exactly why this runs mechanically rather
than by eye.

## The intake summary

What steps 2 onward of `references/modes/update.md` actually consume:

- **Topic** — one line, using the vault's vocabulary where it has one
- **Key facts** — the claims, values, names, steps, verbatim in substance
- **Entities** — people, systems, terms, acronyms that may already have notes; these drive the
  duplicate search
- **Terms** — the domain vocabulary in the material, each resolved against the index's
  `## Business Glossary` as known, a known variant, or new (`references/glossary.md`)
- **Open questions** — what the material leaves unanswered: its `?`s, its `TBD`s, and the
  uncertainty markers transcription added above (`references/open-questions.md` → Detect)
- **Shape** — process / reference / definition / decision / observation. Shape decides whether a
  diagram applies and which structure the material becomes
  (`references/note-shaping.md` → Shape → structure).

The last two are why an uncertainty marker is worth writing carefully: it is not a shrug, it is the
input to the pass that tries to resolve it from the vault.
