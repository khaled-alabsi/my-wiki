import json

from models.server_context import ServerContext

REPEAT_THRESHOLD = 3


def record_call_outcome(context: ServerContext,
                        tool_name: str,
                        arguments: dict,
                        result_text: str,
                        is_error: bool) -> str:
    """Remember this call and return advice to append when the same call has come out the same way 3 times in a row."""

    state = context.session_state
    call_key = f"{tool_name}|{is_error}|{json.dumps(arguments, sort_keys=True, default=str)}"
    # a failure repeats when its message repeats; a success repeats when the call does (its text may carry notes)
    outcome = result_text if is_error else ""
    if call_key == state.last_call_key and outcome == state.last_call_result:
        state.repeat_count += 1
    else:
        state.last_call_key = call_key
        state.last_call_result = outcome
        state.repeat_count = 1
    if state.repeat_count < REPEAT_THRESHOLD:
        return ""
    if is_error:
        return (f"\n\nSTOP - you have called {tool_name} with these exact arguments {state.repeat_count} times and it failed "
                "the same way every time. Do NOT call it with these arguments again. Instead: read the error and its fix "
                "line again, change the arguments, use a different tool, or tell the user what is blocking you.")

    return (f"\n\nNOTE - {tool_name} returned the same result {state.repeat_count} times in a row for these arguments. "
            "You already have it. If your work is finished, stop calling tools and answer.")
