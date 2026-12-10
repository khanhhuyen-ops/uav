import argparse
import sys
from pathlib import Path

if __package__:
    from .astar import SearchResult, astar
    from .grid_map import Scenario, load_scenario
else:
    from astar import SearchResult, astar
    from grid_map import Scenario, load_scenario


SAMPLE_MAP = Path(__file__).with_name("bando_mau.json")


def print_run(scenario: Scenario, result: SearchResult, *, trace: bool):
    grid = scenario.grid
    rows, cols = grid.shape
    print(f"Lưới {rows} × {cols} · Cạnh ô {grid.cell_size:g} m · Diện tích {grid.area:g} m²")
    print(f"Xuất phát {scenario.start} → đích {scenario.goal} · {len(grid.tasks)} nhiệm vụ")

    if trace:
        print("\nTìm kiếm A*")
        print(f"  0   Đưa q={scenario.start}, H=[] vào OPEN")
        for index, step in enumerate(result.history, start=1):
            print(f"{index:3}   q={step.current.position}   H={sorted(step.current.completed)}"
                  f"   g={step.g} h={step.h} f={step.f}   OPEN={step.waiting}")
            for update in step.updated:
                cost = f"g={step.g + 1}"
                if update.previous_g is not None:
                    cost = f"g={update.previous_g} → {step.g + 1}"
                state = update.state
                print(f"      Cập nhật q={state.position}, H={sorted(state.completed)}   {cost}")

    if result.route:
        if trace:
            print("\nĐường bay dựng từ chuỗi trạng thái cha")
            for index, state in enumerate(result.route):
                print(f"{index:3}   UAV ở {state.position}   H={sorted(state.completed)}")
        else:
            print("Đường bay  " + " → ".join(str(point) for point in result.path))
        print(f"FOUND · {result.steps} bước · Hoàn thành {len(grid.tasks)}/{len(grid.tasks)} nhiệm vụ")
    else:
        print("NO_PATH · Không có đường hoàn thành tất cả nhiệm vụ và đến trạm đích.")
    print(f"Đã xét {result.explored} trạng thái · {result.elapsed_ms:.3f} ms")


def main():
    parser = argparse.ArgumentParser(description="Tuan3 · Mô phỏng UAV tìm đường qua các nhiệm vụ bằng A*")
    parser.add_argument("--map", type=Path, default=SAMPLE_MAP, metavar="JSON",
                        help="mở bản đồ tùy chỉnh, mặc định dùng bando_mau.json")
    parser.add_argument("--no-plot", action="store_true", help="chạy và in kết quả trong terminal")
    parser.add_argument("--trace", action="store_true", help="in từng bước tìm kiếm và từng bước bay")
    args = parser.parse_args()
    try:
        scenario = load_scenario(args.map)
        if args.no_plot or args.trace:
            result = astar(scenario.grid, scenario.agent(), record_steps=args.trace)
            print_run(scenario, result, trace=args.trace)
        else:
            if __package__:
                from .visualization import show_simulation
            else:
                from visualization import show_simulation
            show_simulation(scenario, SAMPLE_MAP)
    except ModuleNotFoundError as error:
        if error.name not in ("tkinter", "_tkinter"):
            raise
        parser.error("Bản Python này thiếu Tkinter. Dùng bản có Tkinter hoặc chạy với --no-plot.")
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    main()
