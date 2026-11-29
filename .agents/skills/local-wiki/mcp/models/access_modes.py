READ = "read"                           # note_read, note_list, vault_status, index_route, glossary_lookup
SEARCH = "search"                       # vault_search, text_search, find_notes, graph_query, graph_suggest, tag_search, tag_tree
INTAKE = "intake"                       # inbox_list, units_extract, units_cover: read the staging folder, never write to it
WRITE = "write"                         # note_append, note_create, note_edit, answer_write: change the notes
TAGS = "tags"                           # tag_set, tag_add_node, tag_move, tag_drop: the only writers of a tags: line
MEMORY = "memory"                       # memory_record, memory_close, memory_query, memory_rules: the agent's own history
MAINTAIN = "maintain"                   # vault_scan, rag_update, tag_check, tag_pending, audit_report, contributors_query, report_gap
SHELL = "shell"                         # run_command, command_status, stop_command: guarded shell commands inside the vault

CAPABILITIES = (READ, SEARCH, INTAKE, WRITE, TAGS, MEMORY, MAINTAIN, SHELL)

# TAGS is its own capability rather than part of WRITE because tagging rewrites one line in hundreds
# of notes in a single run; a client granted ordinary write access must not inherit that by accident.
MODES = {
    "read": frozenset({READ, SEARCH}),
    "assist": frozenset({READ, SEARCH, MEMORY}),
    "file": frozenset({READ, SEARCH, INTAKE, WRITE, MEMORY}),
    "full": frozenset({READ, SEARCH, INTAKE, WRITE, TAGS, MEMORY, MAINTAIN}),
    "unrestricted": frozenset(CAPABILITIES),
}

MODE_DESCRIPTIONS = {
    "read": "read and search the notes, and answer from them; nothing is written",
    "assist": "read, search, and record what was decided; still writes no note",
    "file": "assist, plus drain the inbox and file material into the notes",
    "full": "file, plus tag the notes and run the vault's maintenance",
    "unrestricted": "everything, including guarded shell commands inside the vault",
}

# Shown wherever a model looks first on a server that holds no WRITE capability. One client never
# passes the server instructions to the model, so the instructions alone are not enough.
NO_WRITE_NOTICE = ("This server cannot write notes: no tool here creates or changes a note, and no read tool has a "
                   "side effect. Asked to add or change one, say so in one sentence and offer what you can read.")
