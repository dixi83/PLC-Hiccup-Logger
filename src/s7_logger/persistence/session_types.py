"""Persistence lifecycle values not supplied by the PLC domain."""

from enum import StrEnum


class LogSessionStatus(StrEnum):
    """State of a global logging session."""

    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    INTERRUPTED = "INTERRUPTED"
    ERROR = "ERROR"
