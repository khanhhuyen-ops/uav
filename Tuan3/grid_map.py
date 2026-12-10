import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__:
    from .agent import Agent, Position
else:
    from agent import Agent, Position


OBSTACLE, EMPTY, TASK, STATION = -1, 0, 1, 2
CELL_CODES = (OBSTACLE, EMPTY, TASK, STATION)


class GridMap:
    """Bản đồ tổng hợp. Tọa độ (hàng, cột) bắt đầu từ 0."""

    def __init__(self, cells, *, cell_size=1.0, restricted=()):
        if not isinstance(cells, (list, tuple)) or not cells:
            raise ValueError("Bản đồ cần ít nhất một hàng.")
        first = cells[0]
        if not isinstance(first, (list, tuple)) or not first:
            raise ValueError("Bản đồ cần ít nhất một cột.")
        self.shape = len(cells), len(first)
        matrix = []
        for row in cells:
            if not isinstance(row, (list, tuple)) or len(row) != self.shape[1]:
                raise ValueError("Các hàng của bản đồ phải có cùng số cột.")
            if any(type(value) is not int or value not in CELL_CODES for value in row):
                raise ValueError("Ô bản đồ chỉ nhận số nguyên -1, 0, 1 hoặc 2.")
            matrix.append(list(row))

        if type(cell_size) not in (int, float) or not 0 < cell_size < float("inf"):
            raise ValueError("Cạnh ô (cell_size) phải là số hữu hạn lớn hơn 0.")
        if not isinstance(restricted, (list, tuple, set, frozenset)):
            raise ValueError("Trường restricted phải là một danh sách tọa độ.")
        self.cell_size = float(cell_size)
        self.restricted = frozenset(self.coordinate(point, "Ô loại trừ") for point in restricted)
        for row, col in self.restricted:
            if matrix[row][col] in (TASK, STATION):
                raise ValueError(f"Ô loại trừ {(row, col)} trùng với nhiệm vụ hoặc trạm.")
            matrix[row][col] = OBSTACLE

        self.cells = tuple(tuple(row) for row in matrix)
        self.tasks = frozenset((row, col) for row, line in enumerate(self.cells)
                               for col, value in enumerate(line) if value == TASK)
        self.stations = frozenset((row, col) for row, line in enumerate(self.cells)
                                  for col, value in enumerate(line) if value == STATION)

    @property
    def area(self) -> float:
        rows, cols = self.shape
        return rows * cols * self.cell_size * self.cell_size

    def coordinate(self, point, label: str) -> Position:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(f"{label} phải có dạng [hàng, cột].")
        row, col = point
        rows, cols = self.shape
        if type(row) is not int or type(col) is not int or not (0 <= row < rows and 0 <= col < cols):
            raise ValueError(f"{label} {point} nằm ngoài lưới hoặc có tọa độ không nguyên.")
        return row, col

    def require_station(self, point, label: str) -> Position:
        point = self.coordinate(point, label)
        if point not in self.stations:
            raise ValueError(f"{label} {point} phải là ô trạm (2).")
        return point

    def neighbors(self, point: Position):
        row, col = point
        rows, cols = self.shape
        for next_row, next_col in ((row - 1, col), (row, col + 1), (row + 1, col), (row, col - 1)):
            if (0 <= next_row < rows and 0 <= next_col < cols
                    and self.cells[next_row][next_col] != OBSTACLE):
                yield next_row, next_col


@dataclass(frozen=True)
class Scenario:
    grid: GridMap
    start: Position | None = None
    goal: Position | None = None

    def __post_init__(self):
        if self.start is not None:
            object.__setattr__(self, "start", self.grid.require_station(self.start, "Xuất phát"))
        if self.goal is not None:
            object.__setattr__(self, "goal", self.grid.require_station(self.goal, "Đích"))

    def agent(self) -> Agent:
        if self.start is None or self.goal is None:
            raise ValueError("Hãy chọn trạm xuất phát và trạm đích trước khi chạy A*.")
        return Agent(self.start, self.goal)

    def paint(self, point: Position, value: int, *, excluded=False):
        point = self.grid.coordinate(point, "Ô chỉnh sửa")
        row, col = point
        if self.grid.cells[row][col] == value and (point in self.grid.restricted) == excluded:
            return self
        cells = list(self.grid.cells)
        cells[row] = list(cells[row])
        cells[row][col] = value
        restricted = self.grid.restricted - {point}
        if excluded:
            restricted = restricted | {point}
        grid = GridMap(cells, cell_size=self.grid.cell_size, restricted=restricted)
        start = self.start if self.start in grid.stations else None
        goal = self.goal if self.goal in grid.stations else None
        return Scenario(grid, start, goal)


def load_scenario(path: Path) -> Scenario:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or "cells" not in data:
        raise ValueError("Tệp bản đồ JSON phải có trường cells.")
    grid = GridMap(data["cells"], cell_size=data.get("cell_size", 1.0),
                   restricted=data.get("restricted", ()))
    return Scenario(grid, data.get("start"), data.get("goal"))


def save_scenario(path: Path, scenario: Scenario):
    grid = scenario.grid
    rows = ",\n".join(f"    {json.dumps(row)}" for row in grid.cells)
    fields = {"start": scenario.start, "goal": scenario.goal,
              "cell_size": grid.cell_size, "restricted": sorted(grid.restricted)}
    options = ",\n".join(f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in fields.items())
    contents = f'{{\n  "cells": [\n{rows}\n  ],\n{options}\n}}\n'

    # Ghi xong bản mới trước khi thay tệp cũ.
    draft = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as buffer:
            draft = Path(buffer.name)
            buffer.write(contents)
        draft.replace(path)
    finally:
        if draft is not None:
            draft.unlink(missing_ok=True)
