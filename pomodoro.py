import tkinter as tk
import threading
import time
import winsound
import json
import os
from datetime import date

# Optional: system tray support
try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False


class PomodoroApp:
    POMODORO_TIME = 25
    SHORT_BREAK_TIME = 5
    LONG_BREAK_TIME = 15
    LONG_BREAK_INTERVAL = 4

    COLORS = {
        "pomodoro":    {"accent": "#e74c3c", "bg": "#3d2020"},
        "short_break": {"accent": "#2ecc71", "bg": "#1e3d28"},
        "long_break":  {"accent": "#3498db", "bg": "#1e2d3d"},
    }
    TEXT_COLOR = "#ecf0f1"
    BTN_COLOR = "#34495e"
    BTN_HOVER = "#4a6785"

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("380x520")
        self.root.resizable(False, False)
        self.root.configure(bg=self.COLORS["pomodoro"]["bg"])

        self.mode = "pomodoro"
        self.time_left = self.POMODORO_TIME * 60
        self.is_running = False
        self.pomodoros_completed = 0
        self.always_on_top = False

        self.stats_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json")
        self.stats = self._load_stats()

        self.tray_icon = None
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._update_display()

    # ── UI ──────────────────────────────────────────────

    def _build_ui(self):
        bg = self.COLORS[self.mode]["bg"]

        # Mode buttons
        mode_frame = tk.Frame(self.root, bg=bg)
        mode_frame.pack(pady=(24, 8))

        self.mode_buttons = {}
        for key, label in [("pomodoro", "番茄"), ("short_break", "短休"), ("long_break", "长休")]:
            btn = tk.Button(
                mode_frame, text=label, width=8,
                font=("Microsoft YaHei UI", 11, "bold"),
                bg=self.BTN_COLOR, fg=self.TEXT_COLOR,
                activebackground=self.BTN_HOVER, activeforeground=self.TEXT_COLOR,
                relief="flat", bd=0, cursor="hand2",
                command=lambda m=key: self._switch_mode(m),
            )
            btn.pack(side="left", padx=6)
            self.mode_buttons[key] = btn

        self._highlight_mode()

        # Countdown
        self.timer_label = tk.Label(
            self.root, text="25:00",
            font=("Consolas", 72, "bold"),
            bg=bg, fg=self.TEXT_COLOR,
        )
        self.timer_label.pack(pady=(28, 16))

        # Control buttons
        ctrl_frame = tk.Frame(self.root, bg=bg)
        ctrl_frame.pack(pady=8)

        self.start_btn = tk.Button(
            ctrl_frame, text="▶  开始", width=12,
            font=("Microsoft YaHei UI", 13, "bold"),
            bg="#27ae60", fg="white",
            activebackground="#2ecc71", activeforeground="white",
            relief="flat", bd=0, cursor="hand2",
            command=self._toggle_timer,
        )
        self.start_btn.pack(side="left", padx=6)

        self.reset_btn = tk.Button(
            ctrl_frame, text="⟳  重置", width=12,
            font=("Microsoft YaHei UI", 13, "bold"),
            bg=self.BTN_COLOR, fg=self.TEXT_COLOR,
            activebackground=self.BTN_HOVER, activeforeground=self.TEXT_COLOR,
            relief="flat", bd=0, cursor="hand2",
            command=self._reset_timer,
        )
        self.reset_btn.pack(side="left", padx=6)

        # Stats
        self.stats_label = tk.Label(
            self.root, text=self._stats_text(),
            font=("Microsoft YaHei UI", 11),
            bg=bg, fg="#95a5a6",
        )
        self.stats_label.pack(pady=(28, 8))

        # Options
        opt_frame = tk.Frame(self.root, bg=bg)
        opt_frame.pack(pady=6)

        self.top_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt_frame, text="窗口置顶",
            variable=self.top_var,
            font=("Microsoft YaHei UI", 10),
            bg=bg, fg=self.TEXT_COLOR,
            selectcolor=self.BTN_COLOR,
            activebackground=bg, activeforeground=self.TEXT_COLOR,
            command=self._toggle_top,
        ).pack(side="left", padx=12)

        if HAS_TRAY:
            tk.Checkbutton(
                opt_frame, text="最小化到托盘",
                variable=tk.BooleanVar(value=False),
                font=("Microsoft YaHei UI", 10),
                bg=bg, fg=self.TEXT_COLOR,
                selectcolor=self.BTN_COLOR,
                activebackground=bg, activeforeground=self.TEXT_COLOR,
                command=self._toggle_tray,
            ).pack(side="left", padx=12)

        # Keyboard shortcuts
        self.root.bind("<space>", lambda e: self._toggle_timer())
        self.root.bind("r", lambda e: self._reset_timer())
        self.root.bind("1", lambda e: self._switch_mode("pomodoro"))
        self.root.bind("2", lambda e: self._switch_mode("short_break"))
        self.root.bind("3", lambda e: self._switch_mode("long_break"))

    def _highlight_mode(self):
        for key, btn in self.mode_buttons.items():
            if key == self.mode:
                btn.configure(bg=self.COLORS[key]["accent"], fg="white")
            else:
                btn.configure(bg=self.BTN_COLOR, fg=self.TEXT_COLOR)

    def _apply_theme(self):
        bg = self.COLORS[self.mode]["bg"]
        accent = self.COLORS[self.mode]["accent"]
        self.root.configure(bg=bg)
        self.timer_label.configure(bg=bg)
        for w in self.root.winfo_children():
            self._set_bg_recursive(w, bg)
        self._highlight_mode()

    def _set_bg_recursive(self, widget, bg):
        try:
            widget.configure(bg=bg)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._set_bg_recursive(child, bg)

    # ── Timer logic ─────────────────────────────────────

    def _switch_mode(self, mode):
        if self.is_running:
            self.is_running = False
            time.sleep(0.05)

        self.mode = mode
        self.time_left = {"pomodoro": self.POMODORO_TIME,
                          "short_break": self.SHORT_BREAK_TIME,
                          "long_break": self.LONG_BREAK_TIME}[mode] * 60
        self.start_btn.configure(text="▶  开始", bg="#27ae60")
        self._apply_theme()
        self._update_display()
        self._update_title()

    def _toggle_timer(self):
        if self.is_running:
            self.is_running = False
            self.start_btn.configure(text="▶  继续", bg="#27ae60")
        else:
            self.is_running = True
            self.start_btn.configure(text="❚❚ 暂停", bg="#e67e22")
            threading.Thread(target=self._run_timer, daemon=True).start()

    def _run_timer(self):
        while self.is_running and self.time_left > 0:
            time.sleep(1)
            if not self.is_running:
                break
            self.time_left -= 1
            self.root.after(0, self._update_display)
            self.root.after(0, self._update_title)

        if self.time_left <= 0 and not self.is_running:
            return
        if self.time_left <= 0:
            self.is_running = False
            self.root.after(0, self._on_timer_complete)

    def _on_timer_complete(self):
        self._play_notification()

        if self.mode == "pomodoro":
            self.pomodoros_completed += 1
            today = str(date.today())
            self.stats[today] = self.stats.get(today, 0) + 1
            self._save_stats()
            self.stats_label.configure(text=self._stats_text())

            if self.pomodoros_completed % self.LONG_BREAK_INTERVAL == 0:
                self._switch_mode("long_break")
            else:
                self._switch_mode("short_break")
        else:
            self._switch_mode("pomodoro")

        # Flash to front briefly
        prev = self.always_on_top
        self.root.attributes("-topmost", True)
        self.root.after(3000, lambda: self.root.attributes("-topmost", prev))

    def _reset_timer(self):
        self.is_running = False
        time.sleep(0.05)
        self.time_left = {"pomodoro": self.POMODORO_TIME,
                          "short_break": self.SHORT_BREAK_TIME,
                          "long_break": self.LONG_BREAK_TIME}[self.mode] * 60
        self.start_btn.configure(text="▶  开始", bg="#27ae60")
        self._update_display()
        self._update_title()

    # ── Display helpers ─────────────────────────────────

    def _update_display(self):
        m, s = divmod(self.time_left, 60)
        self.timer_label.configure(text=f"{m:02d}:{s:02d}")

    def _update_title(self):
        m, s = divmod(self.time_left, 60)
        names = {"pomodoro": "番茄", "short_break": "短休", "long_break": "长休"}
        self.root.title(f"{names[self.mode]} {m:02d}:{s:02d}")

    # ── Sound ───────────────────────────────────────────

    def _play_notification(self):
        def _beep():
            try:
                for _ in range(3):
                    winsound.Beep(880, 250)
                    time.sleep(0.15)
            except Exception:
                self.root.bell()
        threading.Thread(target=_beep, daemon=True).start()

    # ── Options ─────────────────────────────────────────

    def _toggle_top(self):
        self.always_on_top = self.top_var.get()
        self.root.attributes("-topmost", self.always_on_top)

    # ── System tray ─────────────────────────────────────

    def _toggle_tray(self):
        if not HAS_TRAY:
            return
        if self.tray_icon is None:
            self._create_tray()
        else:
            self._remove_tray()

    def _create_tray(self):
        if not HAS_TRAY:
            return

        icon_image = self._make_tray_image()
        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self._show_window),
            pystray.MenuItem("退出", self._quit_from_tray),
        )
        self.tray_icon = pystray.Icon("pomodoro", icon_image, "番茄钟", menu)
        self.root.withdraw()
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _make_tray_image(self):
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        # Draw a simple tomato circle
        rgb = {"pomodoro": (231, 76, 60), "short_break": (46, 204, 113),
               "long_break": (52, 152, 219)}[self.mode]
        draw.ellipse([8, 12, 56, 60], fill=rgb)
        # Stem
        draw.rectangle([28, 4, 36, 16], fill=(46, 125, 50))
        return img

    def _show_window(self, icon=None, item=None):
        self.root.after(0, self._restore_window)

    def _restore_window(self):
        self.root.deiconify()
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None

    def _quit_from_tray(self, icon=None, item=None):
        self.is_running = False
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.after(0, self.root.destroy)

    def _remove_tray(self):
        if self.tray_icon:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.deiconify()

    # ── Stats persistence ───────────────────────────────

    def _load_stats(self):
        try:
            if os.path.exists(self.stats_file):
                with open(self.stats_file, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_stats(self):
        try:
            with open(self.stats_file, "w", encoding="utf-8") as f:
                json.dump(self.stats, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _stats_text(self):
        today = str(date.today())
        today_n = self.stats.get(today, 0)
        total = sum(self.stats.values())
        return f"今日: {today_n} 个番茄  |  累计: {total} 个"

    # ── Lifecycle ───────────────────────────────────────

    def _on_close(self):
        self.is_running = False
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = PomodoroApp()
    app.run()
