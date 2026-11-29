"""The vault's routing map: which folder claims a subject, and what this vault's own jargon means.

`index.md` is a routing aid, never a source of truth. Everything here reports what the index SAYS,
with the line it said it on, so the agent can check the claim before acting on it. Nothing here
decides a placement, and a subject no folder claims returns nothing rather than the closest fit.
"""

import difflib
import re

from models.server_context import ServerContext
from models.workspace_errors import WorkspaceError

FOLDER_HEADING = re.compile(r"^##\s+(?P<folder>\S+/)\s*$")
PLACE_HERE = re.compile(r"^\s*-?\s*Place here:\s*(?P<rule>.+?)\s*$", re.IGNORECASE)
GLOSSARY_HEADING = "## Business Glossary"
GLOSSARY_SOURCE = re.compile(r"->\s*`([^`]+)`")
GLOSSARY_ALIASES = re.compile(r"^\s*\(aka ([^)]*)\)")
# How alike two spellings must be to be offered, and how many are offered. 0.8 lets one slip through in a
# word of five letters or more and keeps three-letter terms apart unless they differ by one letter.
CLOSE_SPELLING_CUTOFF = 0.8
CLOSEST_ENTRIES_SHOWN = 3
GLOSSARY_ENTRY = re.compile(r"^\s*-\s+\*\*(?P<term>[^*]+)\*\*(?P<rest>.*)$")
WORD = re.compile(r"[a-z0-9][a-z0-9'-]{2,}")
STOPWORDS = frozenset({"the", "and", "for", "with", "this", "that", "from", "into", "are", "was", "were",
                       "has", "have", "had", "its", "it's", "any", "all", "not", "but", "can", "our",
                       "new", "one", "two", "how", "what", "when", "where", "which", "who", "why",
                       "about", "here", "there", "then", "than", "them", "they", "you", "your"})


def _read_index(context: ServerContext) -> list[str]:
    index_path = context.root / context.index_name
    if not index_path.is_file():
        raise WorkspaceError(f"this vault has no {context.index_name}",
                             "build it with the wiki skill's indexing mode before routing anything")

    return index_path.read_text(encoding="utf-8").splitlines()


def _fold_word(word: str) -> str:
    """One word and its plural must match: "disclosure" and "disclosures" are the same subject.

    This is deliberately the crudest possible stemming. Anything cleverer would start matching words
    that are not the same subject, and a routing answer that is confidently wrong is worse than one
    that reports nothing - the caller can act on "no folder claims this", but not on a bad match it
    has no reason to doubt.
    """

    trimmed = word.removesuffix("'s")

    return trimmed[:-1] if len(trimmed) > 3 and trimmed.endswith("s") else trimmed


def _significant_words(text: str) -> set[str]:
    return {_fold_word(word) for word in WORD.findall(text.lower()) if word not in STOPWORDS}


def _collect_folder_sections(lines: list[str]) -> dict[str, dict]:
    sections: dict[str, dict] = {}
    current = None
    for number, line in enumerate(lines, start=1):
        heading = FOLDER_HEADING.match(line)
        if heading:
            current = heading.group("folder")
            sections[current] = {"folder": current, "line": number, "rule": None, "rule_line": None, "body": []}
            continue
        if current is None:
            continue
        if line.startswith("## "):
            current = None
            continue
        rule = PLACE_HERE.match(line)
        if rule and sections[current]["rule"] is None:
            sections[current]["rule"] = rule.group("rule")
            sections[current]["rule_line"] = number
        else:
            sections[current]["body"].append(line.strip("- ").strip())

    return sections


def _score_section(section: dict,
                   wanted: set[str]) -> tuple[int, list[str]]:
    haystack = " ".join([section["folder"], section["rule"] or "", *section["body"]])
    matched = sorted(wanted & _significant_words(haystack))

    return len(matched), matched


def _render_candidate(section: dict,
                      matched: list[str]) -> str:
    rule = section["rule"] or "(this folder has no Place here: line — that is an index defect)"
    where = f"{section['rule_line']}" if section["rule_line"] else f"{section['line']}"

    return (f"{section['folder']}\n"
            f"  Place here: {rule}\n"
            f"  matched: {', '.join(matched) or '(no shared words)'}\n"
            f"  stated at: {section['folder']} section, line {where}")


def _list_glossary_homes(index_lines: list[str],
                          material: str,
                          sections: dict[str, dict]) -> dict[str, str]:
    """Folder to reason, for every glossary term the material names.

    A term the vault defines is a stronger routing signal than any shared word: the glossary says
    which note the term was taken from, and material about the term belongs beside that note.
    """

    if GLOSSARY_HEADING not in index_lines:
        return {}
    homes: dict[str, str] = {}
    for line in index_lines[index_lines.index(GLOSSARY_HEADING) + 1:]:
        if line.startswith("## "):
            break
        entry = GLOSSARY_ENTRY.match(line)
        source = GLOSSARY_SOURCE.search(line)
        if entry is None or source is None:
            continue
        alias_text = GLOSSARY_ALIASES.search(entry.group("rest"))
        names = [entry.group("term").strip()] + ([alias.strip() for alias in alias_text.group(1).split(",")] if alias_text else [])
        named = next((name for name in names if re.search(rf"(?<!\w){re.escape(name)}s?(?!\w)", material, re.IGNORECASE)), None)
        if named is None:
            continue
        # The deepest folder section that holds the source note: its own folder, else the nearest parent the index declares.
        folder = source.group(1).rpartition("/")[0] + "/"
        while folder not in sections and folder.count("/") > 1:
            folder = folder.rstrip("/").rpartition("/")[0] + "/"
        if folder in sections:
            homes.setdefault(folder, f"glossary: **{entry.group('term').strip()}** is this vault's own term, taken from `{source.group(1)}`")

    return homes


def route_material(context: ServerContext,
                   material: str,
                   limit: int) -> str:
    """Which folders the index says could claim this material, with the Place here: line each claim rests on."""

    if not material.strip():
        raise WorkspaceError("material is empty", "index_route(material='<the text you want to file>')")
    wanted = _significant_words(material)
    if not wanted:
        raise WorkspaceError("the material has no words to route on", "index_route(material='<a sentence, not punctuation>')")

    # STEP 1: score every folder section against the material's own vocabulary
    index_lines = _read_index(context)
    sections = _collect_folder_sections(index_lines)
    if not sections:
        raise WorkspaceError(f"{context.index_name} declares no folder sections",
                             "run the wiki skill's indexing mode to rebuild the routing map")
    scored = []
    for section in sections.values():
        score, matched = _score_section(section, wanted)
        if score:
            scored.append((score, section, matched))

    # STEP 2: a folder that holds the home note of a glossary term the material names comes first
    glossary_homes = _list_glossary_homes(index_lines, material, sections)
    matched_by_folder = {section["folder"]: matched for _, section, matched in scored}
    home_candidates = [_render_candidate(sections[folder], matched_by_folder.get(folder, [])) + f"\n  {reason}"
                       for folder, reason in glossary_homes.items()]
    scored = [row for row in scored if row[1]["folder"] not in glossary_homes]

    # STEP 3: report the candidates, or report honestly that nothing fits
    if home_candidates:
        scored.sort(key=lambda row: (-row[0], row[1]["folder"]))
        word_candidates = [_render_candidate(section, matched) for _, section, matched in scored]

        return "\n\n".join((home_candidates + word_candidates)[:limit])
    if not scored:
        return ("no folder in the index claims this subject.\n"
                "That is a signal a new folder is needed, not a reason to force the closest one.\n"
                f"the folders are: {', '.join(sorted(sections))}")
    scored.sort(key=lambda row: (-row[0], row[1]["folder"]))
    rendered = [_render_candidate(section, matched) for _, section, matched in scored[:limit]]

    return "\n\n".join(rendered)


def _list_closest_entries(wanted: str,
                          glossary_lines: list[str]) -> list[str]:
    """The glossary lines whose term or alias is spelled nearly like the word asked for."""

    lines_by_name: dict[str, str] = {}
    for line in glossary_lines:
        if line.startswith("## "):
            break
        entry = GLOSSARY_ENTRY.match(line)
        if entry is None:
            continue
        alias_text = GLOSSARY_ALIASES.search(entry.group("rest"))
        names = [entry.group("term")] + (alias_text.group(1).split(",") if alias_text else [])
        for name in names:
            lines_by_name[name.strip().lower()] = line.strip()
    close_names = difflib.get_close_matches(wanted, list(lines_by_name), n=CLOSEST_ENTRIES_SHOWN, cutoff=CLOSE_SPELLING_CUTOFF)
    closest_entries = list(dict.fromkeys(lines_by_name[name] for name in close_names))

    return closest_entries


def look_up_term(context: ServerContext,
                 term: str) -> str:
    """What this vault means by a term, from its own glossary. Never a definition from general knowledge."""

    if not term.strip():
        raise WorkspaceError("term is empty", "glossary_lookup(term='PIP')")
    lines = _read_index(context)
    try:
        start = lines.index(GLOSSARY_HEADING) + 1
    except ValueError:
        raise WorkspaceError(f"{context.index_name} has no {GLOSSARY_HEADING} section",
                             "run the wiki skill's indexing mode to build the glossary") from None
    wanted = term.strip().lower()
    hits = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        entry = GLOSSARY_ENTRY.match(line)
        if entry and (wanted == entry.group("term").strip().lower() or wanted in entry.group("rest").lower()):
            hits.append(line.strip())
    if not hits:
        not_found = (f"'{term}' is not in this vault's glossary.\n"
                     "Do not define it or expand it from general knowledge, not even in passing: search the notes for how the vault uses it, "
                     "and mark any definition you derive as (inferred).")
        closest_entries = _list_closest_entries(wanted, lines[start:])
        if closest_entries:
            # Offered, never resolved: two terms one letter apart can be different things.
            not_found += ("\nClosest entries, in case of a spelling slip. Read the meaning before you use one, "
                          "because terms a letter apart can be different things:\n" + "\n".join(closest_entries))

        return not_found

    return "\n".join(hits)
