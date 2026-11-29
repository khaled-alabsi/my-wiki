from dataclasses import dataclass


@dataclass(frozen=True)
class TransportContext:
    """How the server process talks to its clients: stdio for a client-spawned server, http for a long-running one."""

    transport: str                      # "stdio" or "http"
    host: str                           # http only: interface to bind
    port: int | None                    # http only: required, never defaulted, so two boot services cannot collide
