import atexit
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from services import background_command_service
from tools import wiki_tools


def main() -> None:
    """Parse the arguments and serve one vault's tools until the client disconnects (stdio) or the process is stopped (http)."""

    server_context, transport_context = config.parse_contexts(sys.argv[1:])
    server = wiki_tools.build_server(server_context)
    # background commands must not outlive the server that started them
    atexit.register(background_command_service.stop_all_commands, server_context)
    if transport_context.transport == "http":
        server.run("streamable-http", host=transport_context.host, port=transport_context.port)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
