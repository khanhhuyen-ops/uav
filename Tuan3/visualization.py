import tkinter as tk
from collections import Counter
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import replace
from math import ceil
from pathlib import Path
from threading import Event
from tkinter import filedialog, messagebox, ttk

if __package__:
    from .astar import astar
    from .grid_map import EMPTY, OBSTACLE, STATION, TASK, load_scenario, save_scenario
else:
    from astar import astar
    from grid_map import EMPTY, OBSTACLE, STATION, TASK, load_scenario, save_scenario


BACKGROUND = "#edf2f7"
INK = "#14283c"
MUTED = "#48637a"
LINE = "#c9d6e3"
BLUE = "#175bb5"
OPEN_COLOR = "#a66500"
CLOSED_COLOR = "#537aaa"
CURRENT_COLOR = "#c95518"
DONE_COLOR = "#24684b"
FILLS = {EMPTY: "#ffffff", OBSTACLE: "#2f4055", TASK: "#ffedc9", STATION: "#d7eeed"}
PAINT_TOOLS = {"task": TASK, "wall": OBSTACLE, "station": STATION,
               "empty": EMPTY, "restricted": OBSTACLE}
MAP_FILES = [("Bản đồ JSON", "*.json"), ("Tất cả tệp", "*.*")]
FONT = "Segoe UI"


class SearchReplay:
    """Đếm trạng thái OPEN và đã xét theo ô, kể cả khi tua ngược."""

    def __init__(self, result, start):
        self.history = result.history
        self.index = 0
        self.waiting = Counter({start: 1})
        self.closed = Counter()

    def seek(self, index):
        while self.index < index:
            self._apply(self.history[self.index], 1)
            self.index += 1
        while self.index > index:
            self.index -= 1
            self._apply(self.history[self.index], -1)

    def _apply(self, step, direction):
        point = step.current.position
        self.waiting[point] -= direction
        self.closed[point] += direction
        for update in step.updated:
            if update.previous_g is None:
                self.waiting[update.state.position] += direction


class GridView(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg="#f5f8fc", highlightthickness=0)
        self.bounds = None

    def position_at(self, x, y):
        if self.bounds is None:
            return None
        left, top, size, rows, cols = self.bounds
        if left <= x < left + cols * size and top <= y < top + rows * size:
            return int((y - top) // size), int((x - left) // size)
        return None

    def render(self, scenario, task_names, *, replay, active, route, flight):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if width < 70 or height < 70:
            self.bounds = None
            return
        grid = scenario.grid
        rows, cols = grid.shape
        size = min(80, (width - 56) / cols, (height - 54) / rows)
        left = (width - cols * size) / 2 + 8
        top = (height - rows * size) / 2 + 5
        self.bounds = left, top, size, rows, cols

        label_font = (FONT, max(7, min(10, int(size / 4))), "bold")
        tick_interval = max(1, ceil(24 / size))
        for col in range(0, cols, tick_interval):
            self.create_text(left + (col + 0.5) * size, top - 13, text=col, fill=MUTED, font=(FONT, 9))
        for row in range(0, rows, tick_interval):
            self.create_text(left - 16, top + (row + 0.5) * size, text=row, fill=MUTED, font=(FONT, 9))

        completed = route[flight].completed if flight is not None else frozenset()
        labels = []
        for row, cells in enumerate(grid.cells):
            for col, code in enumerate(cells):
                point = row, col
                x, y = left + col * size, top + row * size
                fill = FILLS[code]
                label, label_color = "", INK
                if point in grid.restricted:
                    fill, label, label_color = "#704b65", "R", "#ffffff"
                elif code == TASK:
                    label = task_names[point]
                    if point in completed:
                        fill, label_color = "#cfebd9", DONE_COLOR
                elif code == STATION:
                    if point == scenario.start == scenario.goal:
                        label = "XP/Đ"
                    elif point == scenario.start:
                        label = "XP"
                    elif point == scenario.goal:
                        label = "ĐÍCH"
                    else:
                        label = "TRẠM"

                self.create_rectangle(x, y, x + size, y + size, fill=fill, outline=LINE)
                if label and size >= 24:
                    labels.append((x + size / 2, y + size * 0.26, label, label_color, fill))
                if replay is not None and size >= 12:
                    radius = max(2, min(4, size * 0.07))
                    if replay.closed[point]:
                        self._dot(x + size * 0.22, y + size * 0.77, radius, CLOSED_COLOR)
                    if replay.waiting[point]:
                        self._dot(x + size * 0.78, y + size * 0.77, radius, OPEN_COLOR)

        if active is not None:
            row, col = active
            x, y = left + col * size, top + row * size
            inset = min(2, size * 0.1)
            self.create_rectangle(x + inset, y + inset, x + size - inset, y + size - inset,
                                  width=min(3, size / 3), outline=CURRENT_COLOR)

        points = [(left + (state.position[1] + 0.5) * size,
                   top + (state.position[0] + 0.5) * size) for state in route]
        route_width = max(1, min(4, size * 0.07))
        if len(points) > 1:
            self.create_line(points, fill="#76899e", width=route_width, dash=(5, 4))
        if flight is not None and flight > 0:
            self.create_line(points[:flight + 1], fill=BLUE, width=route_width)
        for x, y, label, text_color, fill in labels:
            item = self.create_text(x, y, text=label, fill=text_color, font=label_font)
            if len(points) > 1:
                background = self.create_rectangle(*self.bbox(item), fill=fill, outline="")
                self.tag_lower(background, item)
        if flight is not None:
            self._dot(*points[flight], max(2, min(9, size * 0.17)), BLUE, "#ffffff")

    def _dot(self, x, y, radius, color, outline=""):
        self.create_oval(x - radius, y - radius, x + radius, y + radius,
                         fill=color, outline=outline, width=2)


class SimulationWindow:
    def __init__(self, root, scenario, sample_path):
        self.root = root
        self.scenario = scenario
        self.sample_path = sample_path
        self.task_names = {}
        self.dirty = False
        self.result = None
        self.replay = None
        self.frame = 0
        self.play_id = None
        self.poll_id = None
        self.job = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.tool = tk.StringVar(root, value="task")
        self.root.title("Tuan3 · Mô phỏng UAV")
        screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1170, screen_width - 40), min(750, screen_height - 90)
        x, y = (screen_width - width) // 2, (screen_height - height) // 2 - 20
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(min(width, 895), min(height, 665))
        self.root.configure(bg=BACKGROUND)
        self._style()
        self._build()
        self._refresh_map_info()
        self._render()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), foreground=INK)
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Card.TFrame", background="white")
        style.configure("TLabel", background=BACKGROUND, foreground=INK)
        style.configure("Title.TLabel", font=(FONT, 24, "bold"))
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Error.TLabel", foreground="#a12b20")
        style.configure("Card.TLabel", background="white")
        style.configure("Heading.TLabel", background="white", font=(FONT, 13, "bold"))
        style.configure("CardHint.TLabel", background="white", foreground=MUTED)
        style.configure("TButton", width=-9, padding=(8, 6), background="#ffffff", bordercolor=LINE)
        style.map("TButton", background=[("active", "#dceaf8"), ("disabled", "#edf2f7")],
                  foreground=[("disabled", "#64768a")])
        style.configure("Primary.TButton", background=BLUE, foreground="white", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#164b92")])
        style.configure("TRadiobutton", background="white", padding=(2, 4))
        style.map("TRadiobutton", background=[("active", "#e9f2fb")])
        style.configure("Timeline.Horizontal.TScale", background="#87add5", troughcolor="#e0e9f3",
                        bordercolor=LINE, sliderlength=16)
        style.map("Timeline.Horizontal.TScale", background=[("disabled", "#b9c9dc"), ("active", BLUE)])

    def _build(self):
        shell = ttk.Frame(self.root, padding=(22, 16))
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)

        header = ttk.Frame(shell)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Mô phỏng UAV", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Tuan3 · Tìm đường A* trên lưới 4 hướng",
                  style="Hint.TLabel").grid(row=1, column=0, sticky="w")
        files = ttk.Frame(header)
        files.grid(row=0, column=1, rowspan=2)
        for text, action in (("Bản đồ mẫu", self._load_sample), ("Mở JSON…", self._open_file),
                             ("Lưu JSON…", self._save_file)):
            ttk.Button(files, text=text, command=action).pack(side="left", padx=(7, 0))

        body = ttk.Frame(shell)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self._build_map(body)
        self._build_sidebar(body)

        self.notice = ttk.Label(shell, style="Hint.TLabel")
        self.notice.grid(row=2, column=0, sticky="ew", pady=(8, 0))

    def _build_map(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=14)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)

        top = ttk.Frame(card, style="Card.TFrame")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(top, text="Bản đồ", style="Heading.TLabel").pack(side="left")
        self.map_info = ttk.Label(top, style="CardHint.TLabel")
        self.map_info.pack(side="right")

        self.canvas = GridView(card)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _event: self._draw_map())
        self.canvas.bind("<Button-1>", self._edit_cell)
        self.canvas.bind("<Button-3>", self._edit_cell)

        legend = ttk.Frame(card, style="Card.TFrame")
        legend.grid(row=2, column=0, sticky="w", pady=(8, 10))
        for color, label in ((OPEN_COLOR, "Đang chờ"), (CLOSED_COLOR, "Đã xét"),
                             (CURRENT_COLOR, "Đang xét"), (BLUE, "Đã bay"),
                             (DONE_COLOR, "Nhiệm vụ xong")):
            tk.Label(legend, text="●", font=(FONT, 10), bg="white", fg=color, padx=1).pack(side="left")
            ttk.Label(legend, text=label, style="CardHint.TLabel").pack(side="left", padx=(0, 10))

        controls = ttk.Frame(card, style="Card.TFrame")
        controls.grid(row=3, column=0, sticky="ew")
        self.run = ttk.Button(controls, text="Chạy A*", command=self._run_search, style="Primary.TButton")
        self.run.pack(side="left", padx=(0, 9))
        self.previous = ttk.Button(controls, text="Bước trước", command=lambda: self._jump(self.frame - 1))
        self.play = ttk.Button(controls, text="Phát", command=self._toggle_play)
        self.next = ttk.Button(controls, text="Bước tiếp", command=lambda: self._jump(self.frame + 1))
        self.flight = ttk.Button(controls, text="Đường bay", command=self._show_flight)
        for button in (self.previous, self.play, self.next, self.flight):
            button.pack(side="left", padx=(0, 5))

        timeline = ttk.Frame(card, style="Card.TFrame")
        timeline.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self.frame_label = ttk.Label(timeline, width=9, anchor="e", style="CardHint.TLabel")
        self.frame_label.pack(side="right")
        self.slider = ttk.Scale(timeline, from_=0, to=1, orient="horizontal", command=self._seek,
                                style="Timeline.Horizontal.TScale", state="disabled")
        self.slider.pack(side="left", fill="x", expand=True)

    def _build_sidebar(self, parent):
        sidebar = ttk.Frame(parent)
        sidebar.grid(row=0, column=1, sticky="ns")
        sidebar.rowconfigure(1, weight=1)

        editor = ttk.Frame(sidebar, style="Card.TFrame", padding=16)
        editor.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(editor, text="Chỉnh sửa bản đồ", style="Heading.TLabel").grid(row=0, column=0,
                                                                              columnspan=2, sticky="w")
        ttk.Label(editor, text="Chọn loại ô rồi bấm lên lưới.\nChuột phải để xóa ô.", style="CardHint.TLabel",
                  justify="left").grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 8))
        tools = (("0 · Ô trống", "empty"), ("−1 · Vật cản", "wall"),
                 ("1 · Nhiệm vụ", "task"), ("2 · Trạm", "station"),
                 ("R · Vùng loại trừ", "restricted"))
        for index, (label, value) in enumerate(tools):
            ttk.Radiobutton(editor, text=label, variable=self.tool, value=value).grid(
                row=2 + index // 2, column=index % 2, sticky="w")
        ttk.Separator(editor).grid(row=5, column=0, columnspan=2, sticky="ew", pady=8)
        for column, (label, value) in enumerate((("Chọn xuất phát", "start"), ("Chọn đích", "goal"))):
            ttk.Radiobutton(editor, text=label, variable=self.tool, value=value).grid(
                row=6, column=column, sticky="w")
        self.stations = ttk.Label(editor, style="CardHint.TLabel", justify="left")
        self.stations.grid(row=7, column=0, columnspan=2, sticky="w", pady=(6, 0))

        progress = ttk.Frame(sidebar, style="Card.TFrame", padding=16)
        progress.grid(row=1, column=0, sticky="nsew")
        self.phase = ttk.Label(progress, style="Heading.TLabel")
        self.phase.pack(anchor="w")
        self.details = ttk.Label(progress, style="Card.TLabel", width=35, wraplength=234, justify="left")
        self.details.pack(fill="x", pady=(9, 0))
        self.details.bind("<Configure>", lambda event: self.details.configure(wraplength=event.width - 4))

    @property
    def last_frame(self):
        return len(self.result.history) + len(self.result.route) if self.result is not None else 0

    def _refresh_map_info(self):
        grid = self.scenario.grid
        rows, cols = grid.shape
        self.task_names = {point: f"NV{index}" for index, point in enumerate(sorted(grid.tasks), start=1)}
        self.map_info.configure(text=f"{rows} × {cols} ô   ·   {len(grid.tasks)} nhiệm vụ   ·   "
                                    f"{len(grid.stations)} trạm")
        start = self.scenario.start if self.scenario.start is not None else "chưa chọn"
        goal = self.scenario.goal if self.scenario.goal is not None else "chưa chọn"
        self.stations.configure(text=f"XP  Xuất phát {start}\nĐÍCH  Trạm đích {goal}\n\n"
                                     f"Cạnh ô {grid.cell_size:g} m · Diện tích {grid.area:g} m²")

    def _edit_cell(self, event):
        point = self.canvas.position_at(event.x, event.y)
        if point is None:
            return
        tool = "empty" if event.num == 3 else self.tool.get()
        try:
            if tool in ("start", "goal"):
                if point == getattr(self.scenario, tool):
                    return
                edited = replace(self.scenario, **{tool: point})
            else:
                edited = self.scenario.paint(point, PAINT_TOOLS[tool], excluded=tool == "restricted")
        except ValueError as error:
            self._notice(str(error), error=True)
            return
        if edited is self.scenario:
            return
        self._set_scenario(edited, dirty=True)
        self._notice(f"Đã sửa ô {point}. Bấm Chạy A* để tính đường trên bản đồ mới.")

    def _set_scenario(self, scenario, *, dirty):
        self._clear_result()
        self.scenario, self.dirty = scenario, dirty
        self._refresh_map_info()
        self._render()

    def _notice(self, text, *, error=False):
        self.notice.configure(text=text, style="Error.TLabel" if error else "Hint.TLabel")

    def _load(self, path):
        try:
            scenario = load_scenario(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Không mở được bản đồ", str(error), parent=self.root)
            return
        if self.dirty and not messagebox.askokcancel(
                "Mở bản đồ", "Bỏ các chỉnh sửa chưa lưu để mở bản đồ này?", parent=self.root):
            return
        self._set_scenario(scenario, dirty=False)
        self._notice(f"Đã mở {path.name}")

    def _load_sample(self):
        self._load(self.sample_path)

    def _open_file(self):
        name = filedialog.askopenfilename(parent=self.root, title="Mở bản đồ", filetypes=MAP_FILES)
        if name:
            self._load(Path(name))

    def _save_file(self):
        name = filedialog.asksaveasfilename(parent=self.root, title="Lưu bản đồ", filetypes=MAP_FILES,
                                            defaultextension=".json", initialfile="bando.json")
        if not name:
            return
        try:
            save_scenario(Path(name), self.scenario)
        except OSError as error:
            messagebox.showerror("Không lưu được bản đồ", str(error), parent=self.root)
            return
        self.dirty = False
        self._notice(f"Đã lưu {Path(name).name}")

    def _run_search(self):
        if self.job is not None:
            self._clear_result()
            self._notice("Đã dừng tìm đường.")
            self._render()
            return
        try:
            agent = self.scenario.agent()
        except ValueError as error:
            self._notice(str(error), error=True)
            return
        self._clear_result()
        stop = Event()
        future = self.worker.submit(astar, self.scenario.grid, agent, record_steps=True, cancelled=stop.is_set)
        self.job = future, stop
        self.poll_id = self.root.after(25, self._poll_search)
        self._notice("")
        self._render()

    def _poll_search(self):
        future, _ = self.job
        if not future.done():
            self.poll_id = self.root.after(25, self._poll_search)
            return
        self.poll_id = self.job = None
        try:
            self.result = future.result()
        except CancelledError:
            self._render()
            return
        self.replay = SearchReplay(self.result, self.scenario.start)
        self.slider.configure(to=self.last_frame, state="normal")
        self._render()

    def _clear_result(self):
        self._pause()
        if self.job is not None:
            future, stop = self.job
            stop.set()
            future.cancel()
            self.root.after_cancel(self.poll_id)
            self.job = self.poll_id = None
        self.result = self.replay = None
        self.frame = 0
        self.slider.configure(state="normal", to=1)
        self.slider.set(0)
        self.slider.configure(state="disabled")

    def _seek(self, value):
        frame = round(float(value))
        if self.result is not None and frame != self.frame:
            self._jump(frame)

    def _jump(self, frame, *, manual=True):
        if manual:
            self._pause()
        self.frame = max(0, min(frame, self.last_frame))
        self.slider.set(self.frame)
        self._render()

    def _show_flight(self):
        self._jump(len(self.result.history) + 1)

    def _toggle_play(self):
        if self.play_id is not None:
            self._pause()
        else:
            if self.frame == self.last_frame:
                self._jump(0)
            self.play_id = self.root.after(160, self._advance)
        self._update_controls()

    def _advance(self):
        self.play_id = None
        frame = self.frame + 1
        if frame < self.last_frame:
            delay = 160 if frame <= len(self.result.history) else 260
            self.play_id = self.root.after(delay, self._advance)
        self._jump(frame, manual=False)

    def _pause(self):
        if self.play_id is not None:
            self.root.after_cancel(self.play_id)
            self.play_id = None

    def _update_controls(self):
        self.run.configure(text="Dừng tìm A*" if self.job is not None else "Chạy A*")
        self.previous.configure(state="normal" if self.frame > 0 else "disabled")
        self.next.configure(state="normal" if self.frame < self.last_frame else "disabled")
        self.play.configure(state="normal" if self.result is not None else "disabled")
        self.flight.configure(state="normal" if self.result is not None and self.result.route else "disabled")
        label = "Tạm dừng" if self.play_id is not None else "Phát"
        if self.result is not None and self.frame == self.last_frame and self.play_id is None:
            label = "Phát lại"
        self.play.configure(text=label)
        self.frame_label.configure(text=f"{self.frame}/{self.last_frame}")

    def _draw_map(self):
        replay = active = flight = None
        route = ()
        if self.result is not None:
            search_count = len(self.result.history)
            if self.frame <= search_count:
                self.replay.seek(self.frame)
                replay = self.replay
                if self.frame:
                    active = self.result.history[self.frame - 1].current.position
                if self.frame == search_count:
                    route = self.result.route
            else:
                flight = self.frame - search_count - 1
                route = self.result.route
        self.canvas.render(self.scenario, self.task_names, replay=replay, active=active, route=route, flight=flight)

    def _format_completed(self, completed):
        names = ", ".join(self.task_names[point] for point in sorted(completed))
        return f"H = {{{names}}}    ·    {len(completed)}/{len(self.task_names)} nhiệm vụ"

    def _describe_frame(self):
        if self.job is not None:
            return "Đang tìm đường", "A* đang xét các trạng thái trên lưới."
        if self.result is None:
            return "Tiến trình A*", "Bấm Chạy A* để tạo các bước tìm đường. Dùng Phát hoặc Bước tiếp để xem."

        result = self.result
        search_count = len(result.history)
        if self.frame == 0:
            return f"Tìm kiếm A* · 0/{search_count}", (
                f"Đưa trạm xuất phát {self.scenario.start} vào OPEN.\n"
                f"{self._format_completed(())}\n\nOPEN có 1 trạng thái.")
        if self.frame <= search_count:
            step = result.history[self.frame - 1]
            lines = [f"Đang xét ô {step.current.position}", self._format_completed(step.current.completed),
                     f"g = {step.g}     h = {step.h}     f = {step.f}", "",
                     f"OPEN có {step.waiting} trạng thái · Đã xét {self.frame}"]
            if step.updated:
                neighbors = ", ".join(str(update.state.position) for update in step.updated)
                lines.append(f"Ô kề được cập nhật\n{neighbors}")
            if self.frame == search_count:
                if result.route:
                    lines.extend(("", f"Đã dựng tuyến {result.steps} bước. Bấm Đường bay để xem UAV di chuyển."))
                else:
                    lines.extend(("", "NO_PATH · OPEN đã rỗng.\nKhông có tuyến hoàn thành mọi nhiệm vụ."))
            elif step.current.position == self.scenario.goal:
                lines.extend(("", "Đã tới trạm đích, còn nhiệm vụ cần hoàn thành."))
            return f"Tìm kiếm A* · {self.frame}/{search_count}", "\n".join(lines)

        flight = self.frame - search_count - 1
        state = result.route[flight]
        lines = [f"UAV ở ô {state.position}", self._format_completed(state.completed)]
        if flight > 0:
            added = state.completed - result.route[flight - 1].completed
            if added:
                lines.append("Vừa hoàn thành " + ", ".join(self.task_names[task] for task in sorted(added)))
        if flight == result.steps:
            lines.extend(("", "FOUND · UAV đã hoàn thành mọi nhiệm vụ và đến trạm đích."))
        return f"Đường bay · {flight}/{result.steps}", "\n".join(lines)

    def _render(self):
        title, details = self._describe_frame()
        self.phase.configure(text=title)
        self.details.configure(text=details)
        self._update_controls()
        self._draw_map()

    def _close(self):
        if self.dirty and not messagebox.askokcancel(
                "Thoát mô phỏng", "Thoát và bỏ các chỉnh sửa chưa lưu?", parent=self.root):
            return
        self._clear_result()
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def show_simulation(scenario, sample_path):
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise RuntimeError(f"Không mở được cửa sổ Tkinter. Có thể chạy với --no-plot. {error}") from error
    SimulationWindow(root, scenario, sample_path)
    root.mainloop()
