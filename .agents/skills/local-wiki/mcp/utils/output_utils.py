"""Keep every answer small enough to read, and say what was left out.

A vault grows without limit and an answer may not. Two shapes are handled: text, cut at a whole line,
and JSON, whose lists are shortened so that it still parses. Both say how much is missing and name the
way to ask for less. A bare "..." where the middle used to be tells the reader nothing, and a JSON
answer cut at a character is not an answer at all.
"""

import json

# No list in a JSON answer is shortened below this, so a cut answer still shows what its rows look like.
KEPT_ITEMS_MIN = 1
JSON_SEPARATORS = (",", ":")


def _cut_one_line(line: str,
                  max_chars: int,
                  narrow_hint: str) -> str:
    note = f"\n(this line is {len(line)} characters and was cut to fit; {narrow_hint})"
    kept_chars = max(0, max_chars - len(note))

    return line[:kept_chars] + note[:max_chars - kept_chars]


def fit_lines(lines: list[str],
              max_chars: int,
              narrow_hint: str) -> str:
    """As many whole leading lines as fit, then one line saying how many were left out and how to ask for less."""

    text = "\n".join(lines)
    if len(text) <= max_chars:
        return text
    footer_room = len(f"\n({len(lines)} more lines not shown; {narrow_hint})")
    kept, used = [], 0
    for line in lines:
        if used + len(line) + 1 > max_chars - footer_room:
            break
        kept.append(line)
        used += len(line) + 1
    if not kept:
        return _cut_one_line(lines[0], max_chars, narrow_hint)

    return "\n".join(kept) + f"\n({len(lines) - len(kept)} more lines not shown; {narrow_hint})"


def _list_long_lists(node,
                     path: str,
                     found: dict[str, list]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            _list_long_lists(value, f"{path}.{key}" if path else key, found)
    elif isinstance(node, list):
        if len(node) > KEPT_ITEMS_MIN:
            found[path] = node
        for item in node[:KEPT_ITEMS_MIN]:
            _list_long_lists(item, f"{path}[]", found)


def _shorten_lists(answer,
                   long_lists: dict[str, list],
                   kept_share: float):
    """A copy of the answer with every long list cut to the same share of its length."""

    if isinstance(answer, dict):
        return {key: _shorten_lists(value, long_lists, kept_share) for key, value in answer.items()}
    if isinstance(answer, list):
        is_long = any(answer is long_list for long_list in long_lists.values())
        kept_count = max(KEPT_ITEMS_MIN, int(len(answer) * kept_share)) if is_long else len(answer)
        return [_shorten_lists(item, long_lists, kept_share) for item in answer[:kept_count]]

    return answer


def _fit_json(answer,
              max_chars: int,
              narrow_hint: str) -> str | None:
    """The JSON answer with its long lists shortened until it fits, or None when shortening lists cannot make it fit."""

    long_lists: dict[str, list] = {}
    _list_long_lists(answer, "", long_lists)
    if not long_lists:
        return None
    wrapped = answer if isinstance(answer, dict) else {"items": answer}
    if wrapped is not answer:
        long_lists = {"items" + path: long_list for path, long_list in long_lists.items()}
    low_share, high_share, best = 0.0, 1.0, None
    for _attempt in range(24):
        kept_share = (low_share + high_share) / 2
        shortened = _shorten_lists(wrapped, long_lists, kept_share)
        shortened["answer_cut"] = {path: {"shown": max(KEPT_ITEMS_MIN, int(len(long_list) * kept_share)), "of": len(long_list)}
                                   for path, long_list in long_lists.items()}
        shortened["answer_cut"]["narrow"] = narrow_hint
        rendered = json.dumps(shortened, ensure_ascii=False, separators=JSON_SEPARATORS)
        if len(rendered) <= max_chars:
            low_share, best = kept_share, rendered
        else:
            high_share = kept_share

    return best


def fit_answer(text: str,
               max_chars: int,
               narrow_hint: str) -> str:
    """The answer as it is when it fits. Otherwise JSON with shorter lists, or text cut at a whole line, each saying what is missing."""

    if len(text) <= max_chars:
        return text
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, (dict, list)):
        fitted = _fit_json(parsed, max_chars, narrow_hint)
        if fitted is not None:
            return fitted

    return fit_lines(text.splitlines(), max_chars, narrow_hint)


def clamp_count(requested: int,
                maximum: int) -> int:
    """A count a caller asked for, held to the most this server will ever return for it."""

    return min(requested, maximum)


def truncate_output(text: str,
                    max_chars: int) -> str:
    """Keep the head and the tail of a LOG longer than max_chars around a "..." line, since errors and results end a log.

    For command output only. An answer about the vault goes through fit_answer, which never drops the middle in silence.
    """

    if len(text) <= max_chars:
        return text
    head_chars = max_chars // 2
    tail_chars = max_chars - head_chars - len("\n...\n")
    truncated = text[:head_chars] + "\n...\n" + text[-tail_chars:]

    return truncated
