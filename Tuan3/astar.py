from concurrent.futures import CancelledError
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from time import perf_counter
from typing import Callable

if __package__:
    from .agent import Agent, Position
    from .grid_map import GridMap
else:
    from agent import Agent, Position
    from grid_map import GridMap


@dataclass(frozen=True, slots=True)
class State:
    position: Position
    completed: frozenset[Position]


@dataclass(frozen=True, slots=True)
class SearchUpdate:
    state: State
    previous_g: int | None


@dataclass(frozen=True, slots=True)
class SearchStep:
    current: State
    g: int
    h: int
    updated: tuple[SearchUpdate, ...]
    waiting: int

    @property
    def f(self) -> int:
        return self.g + self.h


@dataclass(frozen=True, slots=True)
class SearchResult:
    route: tuple[State, ...]
    explored: int
    elapsed_ms: float
    history: tuple[SearchStep, ...] = ()

    @property
    def path(self) -> tuple[Position, ...]:
        return tuple(state.position for state in self.route)

    @property
    def status(self) -> str:
        return "FOUND" if self.route else "NO_PATH"

    @property
    def steps(self) -> int | None:
        return len(self.route) - 1 if self.route else None


def manhattan(point: Position, goal: Position) -> int:
    return abs(point[0] - goal[0]) + abs(point[1] - goal[1])


def _estimate(state: State, goal: Position, tasks: frozenset[Position]) -> int:
    # Mỗi nhiệm vụ còn lại phải nằm giữa vị trí hiện tại và trạm đích.
    return max((manhattan(state.position, task) + manhattan(task, goal)
                for task in tasks - state.completed),
               default=manhattan(state.position, goal))


def astar(grid: GridMap, agent: Agent, *, record_steps=False,
          cancelled: Callable[[], bool] | None = None) -> SearchResult:
    """Tìm tuyến ít bước nhất qua mọi nhiệm vụ và kết thúc tại trạm đích."""
    start = grid.require_station(agent.start, "Xuất phát")
    goal = grid.require_station(agent.goal, "Đích")
    started = perf_counter()
    initial = State(start, frozenset())
    destination = State(goal, grid.tasks)
    sequence = count()
    first_h = _estimate(initial, goal, grid.tasks)
    frontier = [(first_h, first_h, next(sequence), initial)]
    costs = {initial: 0}
    parents = {}
    explored = set()
    history = []

    while frontier:
        if cancelled is not None and cancelled():
            raise CancelledError()
        _, estimate, _, current = heappop(frontier)
        if current in explored:
            continue
        explored.add(current)
        current_cost = costs[current]
        updated = [] if record_steps else None

        if current != destination:
            next_cost = current_cost + 1
            for neighbor in grid.neighbors(current.position):
                completed = current.completed
                if neighbor in grid.tasks and neighbor not in completed:
                    completed = completed | {neighbor}
                successor = State(neighbor, completed)
                previous_cost = costs.get(successor)
                if successor in explored or (previous_cost is not None and next_cost >= previous_cost):
                    continue
                costs[successor] = next_cost
                parents[successor] = current
                neighbor_h = _estimate(successor, goal, grid.tasks)
                heappush(frontier, (next_cost + neighbor_h, neighbor_h, next(sequence), successor))
                if updated is not None:
                    updated.append(SearchUpdate(successor, previous_cost))

        if updated is not None:
            history.append(SearchStep(current, current_cost, estimate, tuple(updated),
                                      len(costs) - len(explored)))
        if current == destination:
            break

    route = []
    if destination in explored:
        current = destination
        route.append(current)
        while current != initial:
            current = parents[current]
            route.append(current)
        route.reverse()

    return SearchResult(tuple(route), len(explored), (perf_counter() - started) * 1000, tuple(history))
