from dataclasses import dataclass


Position = tuple[int, int]


@dataclass(frozen=True)
class Agent:
    """Một UAV với trạm xuất phát và trạm đích trên lưới."""

    start: Position
    goal: Position
