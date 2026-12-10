import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .agent import Agent
    from .astar import astar
    from .grid_map import EMPTY, OBSTACLE, TASK, GridMap, Scenario, load_scenario, save_scenario
else:
    from agent import Agent
    from astar import astar
    from grid_map import EMPTY, OBSTACLE, TASK, GridMap, Scenario, load_scenario, save_scenario


class AStarTests(unittest.TestCase):
    def test_can_cross_destination_before_finishing(self):
        grid = GridMap([[2, 2, 1]])
        result = astar(grid, Agent((0, 0), (0, 1)), record_steps=True)
        self.assertEqual(result.path, ((0, 0), (0, 1), (0, 2), (0, 1)))
        self.assertEqual(result.route[1].completed, frozenset())
        self.assertEqual(result.route[-1].completed, grid.tasks)
        self.assertEqual(grid.cells[0][2], TASK)

    def test_finds_shortest_order_instead_of_visiting_tasks_by_coordinate(self):
        grid = GridMap([[2, 1, 0, 2, 0, 1]])
        result = astar(grid, Agent((0, 3), (0, 0)))
        self.assertEqual(result.steps, 7)
        self.assertEqual(result.route[2].completed, {(0, 5)})

    def test_unreachable_task_with_reachable_destination(self):
        grid = GridMap([[2, 2, -1, 1]])
        result = astar(grid, Agent((0, 0), (0, 1)), record_steps=True)
        self.assertEqual(result.status, "NO_PATH")
        self.assertIsNone(result.steps)
        self.assertEqual(result.path, ())
        self.assertEqual(result.history[-1].waiting, 0)

    def test_same_station_supports_zero_steps_and_round_trip(self):
        agent = Agent((0, 0), (0, 0))
        self.assertEqual(astar(GridMap([[2]]), agent).steps, 0)
        result = astar(GridMap([[2, 1]]), agent)
        self.assertEqual(result.steps, 2)
        self.assertEqual(result.route[-1].completed, {(0, 1)})

    def test_excluded_cell_blocks_movement_and_endpoints_must_be_stations(self):
        grid = GridMap([[2, 0, 2], [0, 0, 0]], restricted=[[0, 1]])
        result = astar(grid, Agent((0, 0), (0, 2)))
        self.assertEqual(result.steps, 4)
        self.assertNotIn((0, 1), result.path)
        self.assertEqual(grid.cells[0][1], OBSTACLE)
        with self.assertRaises(ValueError):
            astar(grid, Agent((0, 0), (1, 2)))


class ScenarioTests(unittest.TestCase):
    def test_delete_station_and_save_editable_draft(self):
        scenario = Scenario(GridMap([[2, 1], [0, 2]]), (0, 0), (1, 1))
        edited = scenario.paint((0, 0), EMPTY).paint((1, 0), OBSTACLE, excluded=True)
        self.assertEqual(scenario.start, (0, 0))
        self.assertEqual(edited.goal, (1, 1))
        self.assertIsNone(edited.start)
        with self.assertRaises(ValueError):
            edited.agent()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bản đồ.json"
            save_scenario(path, edited)
            draft = load_scenario(path)
        self.assertEqual(draft.grid.cells, edited.grid.cells)
        self.assertEqual(draft.grid.restricted, {(1, 0)})
        self.assertEqual(draft.goal, edited.goal)
        self.assertIsNone(draft.start)

    def test_rejects_wrong_cell_codes_and_excluded_tasks(self):
        for cells in ([[2], [0, 1]], [[3]], [[True]], []):
            with self.subTest(cells=cells), self.assertRaises(ValueError):
                GridMap(cells)
        with self.assertRaises(ValueError):
            GridMap([[2, 1]], restricted=[[0, 1]])


if __name__ == "__main__":
    unittest.main()
