# Kept sources — the vault holds the original as well as the knowledge

<!-- sync: kept-sources v1 -->

Normally a file dropped in the inbox is read, its knowledge is filed into notes, and the file itself
is not kept: the vault holds what the material *said*, not the material. For two kinds of input that
is a loss the owner notices — a published article and a code-analysis report are artifacts in their
own right, with an author, a layout, figures and wording worth having verbatim.

So the inbox has **reserved folders**. A file dropped in one is filed exactly as any other file, and
then **the source is kept in the vault too**, with its resources, wired to the notes derived from it.

The guarantee, and it is the acceptance test:

> For every file dropped in a reserved inbox folder, the vault afterwards holds **both** the original
> file and the knowledge from it, and each can be reached from the other.

## The reserved folders

A **reserved inbox folder** is a subfolder of `.input/` whose name is registered in
`.wiki/wiki-config.json` under `kept_sources`. Two ship by default:

| Inbox folder | Vault folder | Holds |
|---|---|---|
| `.input/articles/` | `<vault>/articles/` | a published article, paper, post, spec or report |
| `.input/code-analysis/` | `<vault>/code-analysis/` | the output of a code-analysis run — a trace, a module report, a call-graph write-up |

```json
"kept_sources": {
  "articles": "articles",
  "code-analysis": "code-analysis"
}
```

- **The mechanism is general; the two entries are defaults.** A vault that wants a third kind adds
  the pair to its own config — the same deliberate act as extending `relation_types`. An agent never
  adds one mid-run.
- **The folder name is `code-analysis`**, lowercase kebab-case, like every other machine-read path in
  a vault.
- `init` and `adopt` create all four folders. Intake recreates a missing inbox folder rather than
  reporting it, per `SKILL.md` → "A guard nobody asked for is never built".
- **A file anywhere else in `.input/` is unaffected.** Its behaviour is exactly today's: filed, and
  the source is not kept. This feature adds a step for two folders; it changes nothing else.

## What processing is shared, and what is added

**Shared — unchanged, all of it.** Inventory, grouping, the whole-batch structure decision, the
per-claim delta check, extraction, placement, shaping, the losslessness second pass, tags, links,
index, graph, episode, `.rag`. How knowledge is extracted and where notes land does not change for a
reserved-folder file.

**Added — one step**, after that source file is marked filed by `references/second-pass.md`'s gate
and before the file moves out of the inbox: the source and its resources are copied into the vault
and wired up. `scripts/keep_source.py` performs it; the agent never copies by hand.

The order matters. A source that failed its second pass is **not** kept: keeping it would leave an
archived artifact in the vault whose knowledge is not actually in the notes, which is the opposite of
the guarantee.

## The copy: one folder per source

A kept source is never a loose file, because an article has resources. Each one gets **its own
folder**, named for the source's own slug:

```
<vault>/articles/commerzbank-identity-model/
    commerzbank-identity-model.md        the source, body byte-identical
    images/figure-1.png                  every resource it references
    images/figure-2.png
```

- **The folder is named from the source filename**, slugified. A source that was already a folder in
  the inbox (`.input/articles/x/x.md`) keeps that folder's name.
- **The article sits at the folder root**, under its original filename.
- **Every resource the article references is copied at the relative path the link already uses**, so
  the body needs no rewriting and every image resolves. `![](images/a.png)` works because
  `images/a.png` was copied to exactly there.
- **A link that escapes the article's folder keeps resolving too.** `../shared/a.png` is copied to
  `<vault>/articles/shared/a.png` — the same relative position, one level up — rather than being
  rewritten. The body stays untouched; the path stays correct.
- **A resource that cannot be found is reported, never invented.** The copy proceeds, the article is
  kept, and the missing resource goes in the run's report and in `.wiki/wiki_gaps.md`.
- **Non-markdown sources are kept too** — a `.pdf`, `.vtt`, `.docx`, `.png`, `.sql` dropped in a
  reserved folder gets its folder and its copy. Only markdown ones get the frontmatter of the next
  section; for the rest the provenance lives in the sidecar `.wiki/kept-sources.json` entry alone.

### Byte-identical means the body

The source's **body is copied byte for byte** — not reflowed, not re-fenced, not summarised, not
re-headed. The one thing added is frontmatter:

- A source with no frontmatter gets a block prepended.
- A source that already has frontmatter gets keys added to it; **no existing key is touched.**

`keep_source.py` records `source_sha256` over the **original file's bytes** and verifies the body it
wrote matches, so the claim is checked rather than asserted.

### Improving a kept article

**Trigger:** a file outside the article's own inbox folder (another inbox folder, pasted text, a
later drop) adds to or fixes what a kept article covers.

**Do:**

1. File the material into the notes as always. The notes still carry every claim.
2. Copy the article's current version to `.wiki/.trash/<its path>` first, as every edit of a vault
   file does, so the earlier version can be put back.
3. Write the addition or fix into the article itself, with the edit tool, at the place it belongs and
   in the article's own style and terms. A fix that contradicts the article goes through
   `references/conflict-detection.md` first: the owner decides, as for a note.
4. Run `python3 scripts/keep_source.py --vault <vault> enhanced <kept path> --from <material path>`.
   It adds the material to the article's `enhanced_from` frontmatter list, keeps the original body's
   hash in the ledger as `original_body_sha256`, and makes `check` compare the new body.
5. Name every improved article in the run's report, with what was added or fixed.

**Never:** file other material into an article that is not about the article's own subject, change an
article without running `enhanced` (its next `check` fails with `body changed`), or drop the claim
from the notes because the article now holds it.

**Why:** an article kept frozen stays wrong or incomplete when the vault later learns more about its
subject, and the owner reads the article as well as the notes.

## Integration — five things, or it is a file in a folder

A copy nobody can reach is not integration. Each kept markdown source gets:

**1. Frontmatter that marks it and traces it.**

```yaml
---
kept_source: articles
source_file: .input/articles/commerzbank-identity-model.md
source_sha256: 3f1c…
kept_at: 2026-10-06
derived_notes:
  - banking/identity/identity-model.md
  - banking/identity/kyc-refresh.md
tags: [banking/identity, regulation/aml]
---
```

- `kept_source` is the reserved folder's name. Its presence is what every other surface tests.
- `derived_notes` is the forward edge. `scan_vault.py` turns each entry into a `source-of` edge, so
  the relations live in the frontmatter and the body stays untouched.
- `tags` is set by `scripts/tags.py set` on the kept path, exactly as for a note. `keep_source.py`
  writes no tags: the vault has one tag writer, and a second one is how an inventory drifts.

**2. The back-edge on every derived note**, as an ordinary typed relation in its `## Related`
section, written by the normal `references/linking.md` machinery. A derived note is every note that
holds a claim of the article: the notes you wrote its new claims into **and** the notes whose lines
made a claim `present`. Pass each one as `--derived`:

```markdown
## Related
- derived-from :: [commerzbank-identity-model.md](../../articles/commerzbank-identity-model/commerzbank-identity-model.md) — the article this note's claims were extracted from
```

`source-of` and `derived-from` are the reciprocal pair, both in the closed vocabulary
(`references/graph.md`). The reason line is still required, like every relation.

**Link the article wherever its subject comes up.** Every other note whose subject the article
explains (a note that names the IBAN, where the article shows how its check digits are computed)
gets a `relates-to ::` line to the article, with the reason. A kept article that only its own index
line points at is knowledge nobody finds.

**3. An index line**, under an `## articles/` and a `## code-analysis/` section whose routing line
says what the folder is and that it is not a destination:

```
Place here: nothing. Kept verbatim sources, copied by intake from .input/articles/.
            New material about these topics is filed into the knowledge folders.
```

**4. Searchability.** Indexed into `.rag` by the existing `rag update`, served by the UI with a
visible kept-source marker, and filterable so a search can exclude kept sources.

**5. Resources addressable from anywhere in the vault.** A kept image is a first-class vault file: any
note may link `../articles/<slug>/images/figure-1.png`, and `refactor` treats such a link like any
other inbound link — it is rewritten when something moves, never broken.

## What a kept source is not

- **Never a filing destination.** `update`, `intake` and `refactor` never file other material into a
  kept source, and never split, merge or reshape it. Its only writes are `tags`, `derived_notes`,
  and an addition or fix about its own subject (Improving a kept article, above).
- **Never counted as a note.** Note totals, tag coverage and orphan checks count kept sources
  separately, so coverage of the vault's real notes stays honest.
- **Never evidence of coverage.** The per-claim delta check in `references/placement-rules.md` → Rule
  0 ignores kept sources: a claim present only in a kept source is **not** in the notes, and treating
  it as present is how material gets silently dropped.
- **Never a duplicate.** A kept source and its derived notes say the same things by construction.
  `audit` must not report that pair, and must not report a kept source as an orphan.
- **Never cited as the vault's own statement** when a derived note says the same thing. An `ask`
  answer cites the note; it cites the kept source for provenance, wording or a figure.

## The notes still carry everything

Keeping the source changes nothing about losslessness. Every claim, value, condition, exception and
qualifier still lands in the notes, exactly as `SKILL.md` → "Nothing is dropped on the way in"
requires. The notes must stay complete and answerable if `<vault>/articles/` were deleted; the kept
source adds provenance, original wording, figures and layout — never the knowledge itself.

A reference is never a substitute for the content. "It is in the article" is not a filed note.

## Growth and access

**Growth class: owner-fed archive.** `<vault>/articles/` and `<vault>/code-analysis/` are unbounded,
and that is a declared, accepted decision — the owner is choosing to keep originals, so there is no
eviction rule and no cap. What makes it safe is that nothing ever reads the folder as prose: it is
listed by name, queried through its sidecar, and opened only when the person or a citation asks for
one specific file.

`.wiki/kept-sources.json` is a **ledger**: one record per kept source, appended by
`keep_source.py`, never opened as prose — read through `keep_source.py list --json` or
`scan_vault.py`, bounded by the caller's limit.

**Access.** The source is fully read once, at intake, before it is copied, and re-read only to
improve it, in the part the improvement touches. Verification is `shasum`, not a read-and-compare in context. The mirror folder is listed
by name; a kept file is opened only on an explicit citation or an owner request.

## Edge cases

- **A reserved inbox folder is empty** — nothing to do, and not worth a line in the report.
- **A name collision in the vault folder** — an existing kept folder of the same slug whose source
  hash differs is kept untouched; the new one lands as `<slug>-2`, and the report names both. Never
  an overwrite; the additive-only rule holds here as everywhere.
- **The same source dropped twice, unchanged** — the hash matches an existing record, so nothing is
  copied and nothing is re-filed. The report says it was already kept.
- **A source updated and re-dropped** — the hash differs. The new version is kept as its own folder
  and the two are linked `supersedes` / `superseded-by`, so the vault can still answer what the
  earlier version said. The old one is never deleted.
- **The copy fails** — out of space, an unreadable resource, a permission error. The filing stands,
  the failure is a **reported warning**, and the gap goes in `.wiki/wiki_gaps.md`. A failed copy
  never blocks or reverses an intake.
- **A file in a reserved folder fails its second pass** — it is not filed and it is not kept. Both
  facts go in the report.
- **A reserved folder nested in another** (`.input/articles/code-analysis/`) — the outer folder wins;
  the inner name is just a folder name, and the report says which reserved folder claimed the file.
