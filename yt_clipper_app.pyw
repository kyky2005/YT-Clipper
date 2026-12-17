import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_VERSION = "1.0.0"
GITHUB_RAW_URL = "https://raw.githubusercontent.com/kyky2005/YT-Clipper/main/yt_clipper_app.pyw"
APP_DIR = Path(__file__).resolve().parent
HISTORY_FILE = APP_DIR / "history.txt"
DEFAULT_OUTPUT_DIR = str(
    Path.home() / ("Movies" if sys.platform == "darwin" else "Videos") / "clips"
)

# Antigravity-inspired Dark Theme Palette
BG_MAIN = "#0d1117"
BG_SURFACE = "#161b22"
BG_INPUT = "#1f242c"
BG_HOVER = "#262c36"
BORDER = "#30363d"
TEXT_PRIMARY = "#e6edf3"
TEXT_SECONDARY = "#8b949e"
TEXT_MUTED = "#484f58"
ACCENT = "#4f8ff7"
ACCENT_HOVER = "#6ba1ff"
SUCCESS = "#3fb950"
ERROR = "#f85149"


def format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}" if unit != "B" else f"{size_bytes} B"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


class YTClipperApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("YT Clipper")
        self.geometry("760x600")
        self.minsize(680, 540)
        self.configure(bg=BG_MAIN)

        self.is_downloading = False
        self.timestamp_enabled = tk.BooleanVar(value=False)
        self.fast_enabled = tk.BooleanVar(value=True)
        self.res_var = tk.StringVar(value="Best")

        self._setup_styles()
        self._build_header()
        self._build_pages()
        self.show_page("download")

    def _setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=BG_SURFACE,
            foreground=TEXT_PRIMARY,
            fieldbackground=BG_SURFACE,
            borderwidth=0,
            rowheight=30,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=BG_INPUT,
            foreground=TEXT_SECONDARY,
            borderwidth=0,
            font=("Segoe UI Semibold", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", BG_HOVER)],
            foreground=[("selected", TEXT_PRIMARY)],
        )
        style.layout(
            "Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {
                        "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
                        "sticky": "ns",
                    },
                )
            ],
        )
        style.configure(
            "Vertical.TScrollbar",
            troughcolor=BG_MAIN,
            background=BG_INPUT,
            borderwidth=0,
            relief="flat",
            width=8,
        )
        style.map(
            "Vertical.TScrollbar",
            background=[("active", BORDER), ("pressed", TEXT_MUTED)],
        )

    def _build_header(self):
        header = tk.Frame(self, bg=BG_SURFACE, height=52)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="YT Clipper",
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            font=("Segoe UI Semibold", 12),
        ).pack(side="left", padx=(20, 28))

        self.nav_buttons = {}
        for key, label in (("download", "Download"), ("history", "History"), ("update", "Update")):
            btn = tk.Button(
                header,
                text=label,
                bg=BG_SURFACE,
                fg=TEXT_SECONDARY,
                activebackground=BG_HOVER,
                activeforeground=TEXT_PRIMARY,
                bd=0,
                padx=14,
                pady=8,
                cursor="hand2",
                font=("Segoe UI Semibold", 10),
                command=lambda k=key: self.show_page(k),
            )
            btn.pack(side="left", padx=4)
            self.nav_buttons[key] = btn

        about_btn = tk.Button(
            header,
            text="About",
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            activebackground=BG_HOVER,
            activeforeground=TEXT_PRIMARY,
            bd=0,
            padx=14,
            pady=8,
            cursor="hand2",
            font=("Segoe UI Semibold", 10),
            command=lambda: self.show_page("about"),
        )
        about_btn.pack(side="right", padx=(4, 16))
        self.nav_buttons["about"] = about_btn

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", side="top")

    def _build_pages(self):
        outer = tk.Frame(self, bg=BG_MAIN)
        outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(outer, bg=BG_MAIN, highlightthickness=0, bd=0, yscrollincrement=1)
        self._scroll_anim_id = None
        self._scroll_rem = 0.0
        self.scrollbar = tk.Canvas(outer, bg=BG_MAIN, width=10, highlightthickness=0, bd=0)
        self.canvas.configure(yscrollcommand=self._sync_scrollbar)

        self.canvas.pack(side="left", fill="both", expand=True)

        self.container = tk.Frame(self.canvas, bg=BG_MAIN)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.container, anchor="nw")

        self.container.bind("<Configure>", self._on_scroll_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.scrollbar.bind("<Button-1>", self._on_scrollbar_drag)
        self.scrollbar.bind("<B1-Motion>", self._on_scrollbar_drag)

        self.pages = {
            "download": self._build_download_page(),
            "history": self._build_history_page(),
            "update": self._build_update_page(),
            "about": self._build_about_page(),
        }

    def _on_scroll_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._update_scrollbar()

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self.canvas_window, width=event.width)
        self._update_scrollbar()

    def _sync_scrollbar(self, first, last):
        self.scrollbar.delete("all")
        f, l = float(first), float(last)
        if f <= 0.0 and l >= 1.0:
            return
        h = max(self.scrollbar.winfo_height(), 1)
        y1 = f * h + 4
        y2 = max(l * h - 4, y1 + 20)
        self.scrollbar.create_line(
            5, y1, 5, y2,
            width=6,
            capstyle="round",
            fill="#394048",
        )

    def _on_scrollbar_drag(self, event):
        h = max(self.scrollbar.winfo_height(), 1)
        self.canvas.yview_moveto(max(0.0, min(1.0, event.y / h)))

    def _update_scrollbar(self):
        if self.container.winfo_reqheight() > self.canvas.winfo_height():
            if not self.scrollbar.winfo_ismapped():
                self.scrollbar.pack(side="right", fill="y")
        else:
            if self.scrollbar.winfo_ismapped():
                self.scrollbar.pack_forget()
            self.canvas.yview_moveto(0.0)

    def _on_mousewheel(self, event):
        top, bottom = self.canvas.yview()
        if top <= 0.0 and bottom >= 1.0:
            return
        delta_px = -1 * (event.delta / 120) * 48
        if delta_px < 0 and top <= 0.0:
            return
        if delta_px > 0 and bottom >= 1.0:
            return
        self._scroll_rem += delta_px
        if self._scroll_anim_id is None:
            self._animate_scroll()

    def _animate_scroll(self):
        if abs(self._scroll_rem) < 1.0:
            self._scroll_rem = 0.0
            self._scroll_anim_id = None
            return
        step = int(round(self._scroll_rem * 0.28))
        if step == 0:
            step = 1 if self._scroll_rem > 0 else -1
        self._scroll_rem -= step
        top, bottom = self.canvas.yview()
        if (step < 0 and top <= 0.0) or (step > 0 and bottom >= 1.0):
            self._scroll_rem = 0.0
            self._scroll_anim_id = None
            return
        self.canvas.yview_scroll(step, "units")
        self._scroll_anim_id = self.after(12, self._animate_scroll)

    def show_page(self, key: str):
        for k, frame in self.pages.items():
            frame.pack_forget()
            btn = self.nav_buttons[k]
            if k == key:
                btn.configure(fg=TEXT_PRIMARY, bg=BG_INPUT)
            else:
                btn.configure(fg=TEXT_SECONDARY, bg=BG_SURFACE)

        self.pages[key].pack(fill="both", expand=True, padx=24, pady=20)
        if key == "history":
            self._load_history()

    def _build_download_page(self) -> tk.Frame:
        page = tk.Frame(self.container, bg=BG_MAIN)

        # 1. YouTube Link + Clear Inputs button on upper right
        link_header = tk.Frame(page, bg=BG_MAIN)
        link_header.pack(fill="x", pady=(0, 6))
        self._label(link_header, "YouTube Link").pack(side="left")

        tk.Button(
            link_header,
            text="Clear Inputs",
            bg=BG_INPUT,
            fg=TEXT_SECONDARY,
            activebackground=BG_HOVER,
            activeforeground=TEXT_PRIMARY,
            bd=0,
            padx=10,
            pady=3,
            cursor="hand2",
            font=("Segoe UI", 9),
            command=self._clear_inputs,
        ).pack(side="right")

        self.url_entry = self._entry(page)
        self.url_entry.pack(fill="x", ipady=8, pady=(0, 14))

        # Custom File Name (optional)
        self._label(page, "Custom File Name (optional, leave empty for YouTube title)").pack(anchor="w", pady=(0, 6))
        self.name_entry = self._entry(page)
        self.name_entry.pack(fill="x", ipady=8, pady=(0, 14))

        # 2. Timestamp Toggle + Start / End
        ts_header = tk.Frame(page, bg=BG_MAIN)
        ts_header.pack(fill="x", pady=(0, 6))

        self.ts_check = tk.Checkbutton(
            ts_header,
            text="Enable Timestamp Range (off = full video)",
            variable=self.timestamp_enabled,
            command=self._toggle_timestamps,
            bg=BG_MAIN,
            fg=TEXT_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_MAIN,
            activeforeground=TEXT_PRIMARY,
            font=("Segoe UI", 10),
            cursor="hand2",
            bd=0,
        )
        self.ts_check.pack(side="left")

        ts_row = tk.Frame(page, bg=BG_MAIN)
        ts_row.pack(fill="x", pady=(0, 16))

        start_col = tk.Frame(ts_row, bg=BG_MAIN)
        start_col.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._label(start_col, "Start (e.g. 00:00)", secondary=True).pack(anchor="w", pady=(0, 4))
        self.start_entry = self._entry(start_col)
        self.start_entry.insert(0, "00:00")
        self.start_entry.pack(fill="x", ipady=7)

        end_col = tk.Frame(ts_row, bg=BG_MAIN)
        end_col.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self._label(end_col, "End (e.g. 01:00)", secondary=True).pack(anchor="w", pady=(0, 4))
        self.end_entry = self._entry(end_col)
        self.end_entry.insert(0, "01:00")
        self.end_entry.pack(fill="x", ipady=7)

        self._toggle_timestamps()

        # 3. Directory + Folder Icon
        self._label(page, "Save Directory").pack(anchor="w", pady=(0, 6))
        dir_row = tk.Frame(page, bg=BG_MAIN)
        dir_row.pack(fill="x", pady=(0, 16))

        self.dir_entry = self._entry(dir_row)
        self.dir_entry.insert(0, DEFAULT_OUTPUT_DIR)
        self.dir_entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))

        folder_btn = tk.Button(
            dir_row,
            text="📁",
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            activebackground=BG_HOVER,
            activeforeground=TEXT_PRIMARY,
            bd=1,
            relief="flat",
            highlightbackground=BORDER,
            padx=12,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 11),
            command=self._browse_directory,
        )
        folder_btn.pack(side="right")

        # 4. Fast Download Toggle + Resolution Dropdown
        opts_row = tk.Frame(page, bg=BG_MAIN)
        opts_row.pack(fill="x", pady=(0, 18))

        self.fast_check = tk.Checkbutton(
            opts_row,
            text="Fast Download (--fast, stream-copy)",
            variable=self.fast_enabled,
            bg=BG_MAIN,
            fg=TEXT_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_MAIN,
            activeforeground=TEXT_PRIMARY,
            font=("Segoe UI", 10),
            cursor="hand2",
            bd=0,
        )
        self.fast_check.pack(side="left")

        res_frame = tk.Frame(opts_row, bg=BG_MAIN)
        res_frame.pack(side="right")
        self._label(res_frame, "Resolution:", secondary=True).pack(side="left", padx=(0, 8))
        res_menu = tk.OptionMenu(res_frame, self.res_var, "Best", "1080p", "720p", "480p", "360p")
        res_menu.configure(
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            activebackground=BG_HOVER,
            activeforeground=TEXT_PRIMARY,
            highlightthickness=1,
            highlightbackground=BORDER,
            bd=0,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        res_menu["menu"].configure(
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            bd=0,
            font=("Segoe UI", 9),
        )
        res_menu.pack(side="left")

        # Download Button + Status
        action_row = tk.Frame(page, bg=BG_MAIN)
        action_row.pack(fill="x", pady=(0, 14))

        self.download_btn = tk.Button(
            action_row,
            text="Download",
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            bd=0,
            padx=22,
            pady=10,
            cursor="hand2",
            font=("Segoe UI Semibold", 10),
            command=self._start_download,
        )
        self.download_btn.pack(side="left")

        self.status_label = tk.Label(
            action_row,
            text="Ready",
            bg=BG_MAIN,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="left", padx=(14, 0))

        # Log Output
        self._label(page, "Output", secondary=True).pack(anchor="w", pady=(0, 6))
        self.log_text = tk.Text(
            page,
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            insertbackground=TEXT_PRIMARY,
            bd=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            font=("Consolas", 9),
            height=9,
            state="disabled",
            wrap="word",
        )
        self.log_text.pack(fill="both", expand=True)

        return page

    def _build_history_page(self) -> tk.Frame:
        page = tk.Frame(self.container, bg=BG_MAIN)

        top_row = tk.Frame(page, bg=BG_MAIN)
        top_row.pack(fill="x", pady=(0, 12))

        tk.Label(
            top_row,
            text="Download History",
            bg=BG_MAIN,
            fg=TEXT_PRIMARY,
            font=("Segoe UI Semibold", 11),
        ).pack(side="left")

        tk.Button(
            top_row,
            text="Clear History",
            bg=BG_INPUT,
            fg=TEXT_SECONDARY,
            activebackground=BG_HOVER,
            activeforeground=TEXT_PRIMARY,
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
            command=self._clear_history,
        ).pack(side="right")

        cols = ("name", "size", "directory", "link")
        self.history_tree = ttk.Treeview(page, columns=cols, show="headings")
        self.history_tree.heading("name", text="File Name")
        self.history_tree.heading("size", text="Size")
        self.history_tree.heading("directory", text="Directory")
        self.history_tree.heading("link", text="YouTube Link")

        self.history_tree.column("name", width=210, anchor="w")
        self.history_tree.column("size", width=80, anchor="e")
        self.history_tree.column("directory", width=200, anchor="w")
        self.history_tree.column("link", width=200, anchor="w")

        self.history_tree.pack(fill="both", expand=True)
        self.history_tree.bind("<Double-1>", self._open_selected_dir)

        tk.Label(
            page,
            text="Tip: Double-click any row to open its folder.",
            bg=BG_MAIN,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(8, 0))

        return page

    def _build_update_page(self) -> tk.Frame:
        page = tk.Frame(self.container, bg=BG_MAIN)

        top_row = tk.Frame(page, bg=BG_MAIN)
        top_row.pack(fill="x", pady=(0, 12))

        tk.Label(
            top_row,
            text="Dependencies & Updates",
            bg=BG_MAIN,
            fg=TEXT_PRIMARY,
            font=("Segoe UI Semibold", 11),
        ).pack(side="left")

        self.check_upd_btn = tk.Button(
            top_row,
            text="Check for Updates",
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            bd=0,
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI Semibold", 9),
            command=self._start_update_check,
        )
        self.check_upd_btn.pack(side="right")

        card = tk.Frame(
            page,
            bg=BG_SURFACE,
            bd=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=18,
            pady=16,
        )
        card.pack(fill="x", pady=(0, 14))

        self.app_ver_lbl = tk.Label(
            card,
            text=f"YT Clipper: v{APP_VERSION}",
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 10),
        )
        self.app_ver_lbl.pack(anchor="w", pady=(0, 6))

        self.ytdlp_ver_lbl = tk.Label(
            card,
            text="yt-dlp: Click 'Check for Updates' to inspect",
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", 10),
        )
        self.ytdlp_ver_lbl.pack(anchor="w", pady=(0, 6))

        self.ffmpeg_ver_lbl = tk.Label(
            card,
            text="ffmpeg: —",
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 10),
        )
        self.ffmpeg_ver_lbl.pack(anchor="w", pady=(0, 12))

        self.install_upd_btn = tk.Button(
            card,
            text="Download & Install Updates",
            bg=BG_INPUT,
            fg=TEXT_MUTED,
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            bd=0,
            padx=16,
            pady=8,
            cursor="hand2",
            font=("Segoe UI Semibold", 9),
            state="disabled",
            command=self._start_update_install,
        )
        self.install_upd_btn.pack(anchor="w")

        self._label(page, "Update Log", secondary=True).pack(anchor="w", pady=(0, 6))
        self.upd_log = tk.Text(
            page,
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            insertbackground=TEXT_PRIMARY,
            bd=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            font=("Consolas", 9),
            height=10,
            state="disabled",
            wrap="word",
        )
        self.upd_log.pack(fill="both", expand=True)

        return page

    def _upd_log_msg(self, msg: str):
        self.upd_log.configure(state="normal")
        self.upd_log.insert(tk.END, msg + "\n")
        self.upd_log.see(tk.END)
        self.upd_log.configure(state="disabled")

    def _start_update_check(self):
        self.check_upd_btn.configure(state="disabled")
        self.upd_log.configure(state="normal")
        self.upd_log.delete("1.0", tk.END)
        self.upd_log.configure(state="disabled")
        self._upd_log_msg("Checking installed versions and latest releases...")
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    def _check_updates_worker(self):
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        local_ytdlp = "Not found"
        latest_ytdlp = "Unknown"
        ffmpeg_ver = "Not found"
        latest_app_ver = None
        self._remote_app_code = None

        if "<YOUR_GITHUB_USER>" not in GITHUB_RAW_URL:
            try:
                with urllib.request.urlopen(GITHUB_RAW_URL, timeout=8) as resp:
                    code = resp.read().decode("utf-8")
                m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', code)
                if m:
                    latest_app_ver = m.group(1)
                    if latest_app_ver != APP_VERSION:
                        self._remote_app_code = code
            except Exception as exc:
                self.after(0, self._upd_log_msg, f"Could not check GitHub app version: {exc}")

        try:
            res = subprocess.run(
                ["yt-dlp", "--version"],
                capture_output=True,
                text=True,
                creationflags=creation_flags,
            )
            if res.returncode == 0:
                local_ytdlp = res.stdout.strip()
        except Exception:
            pass

        try:
            with urllib.request.urlopen("https://pypi.org/pypi/yt-dlp/json", timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                latest_ytdlp = data.get("info", {}).get("version", "Unknown")
        except Exception as exc:
            self.after(0, self._upd_log_msg, f"Could not fetch latest yt-dlp version: {exc}")

        try:
            res = subprocess.run(
                ["ffmpeg", "-version"],
                capture_output=True,
                text=True,
                creationflags=creation_flags,
            )
            if res.returncode == 0 and res.stdout:
                ffmpeg_ver = res.stdout.splitlines()[0].strip()
        except Exception:
            pass

        needs_app = self._remote_app_code is not None
        needs_ytdlp = (local_ytdlp == "Not found") or (
            local_ytdlp != latest_ytdlp and latest_ytdlp != "Unknown"
        )
        needs_ffmpeg = ffmpeg_ver == "Not found"
        self._needs_app = needs_app
        self._needs_ytdlp = needs_ytdlp
        self._needs_ffmpeg = needs_ffmpeg

        def _update_ui():
            if needs_app:
                self.app_ver_lbl.configure(
                    text=f"YT Clipper: v{APP_VERSION}  (Update available: v{latest_app_ver})",
                    fg=ACCENT,
                )
            else:
                self.app_ver_lbl.configure(
                    text=f"YT Clipper: v{APP_VERSION}  (Up to date)",
                    fg=SUCCESS,
                )

            if local_ytdlp == "Not found":
                status_txt = "Not installed"
            elif latest_ytdlp == "Unknown":
                status_txt = "Could not check latest"
            elif needs_ytdlp:
                status_txt = f"Update available: {latest_ytdlp}"
            else:
                status_txt = "Up to date"

            self.ytdlp_ver_lbl.configure(
                text=f"yt-dlp: {local_ytdlp}  ({status_txt})",
                fg=ACCENT if needs_ytdlp else SUCCESS,
            )
            self.ffmpeg_ver_lbl.configure(
                text=f"ffmpeg: {ffmpeg_ver}",
                fg=ACCENT if needs_ffmpeg else TEXT_SECONDARY,
            )
            self.check_upd_btn.configure(state="normal")
            if needs_app or needs_ytdlp or needs_ffmpeg:
                self.install_upd_btn.configure(state="normal", bg=ACCENT, fg="#ffffff")
                if needs_app:
                    self._upd_log_msg(f"YT Clipper update available: v{APP_VERSION} -> v{latest_app_ver}")
                if needs_ytdlp:
                    self._upd_log_msg(f"yt-dlp needs install/update: {local_ytdlp} -> {latest_ytdlp}")
                if needs_ffmpeg:
                    self._upd_log_msg("ffmpeg is not installed.")
            else:
                self.install_upd_btn.configure(state="disabled", bg=BG_INPUT, fg=TEXT_MUTED)
                self._upd_log_msg("Everything is up to date.")

        self.after(0, _update_ui)

    def _start_update_install(self):
        self.install_upd_btn.configure(state="disabled", bg=BG_HOVER)
        self.check_upd_btn.configure(state="disabled")
        self._upd_log_msg("Installing yt-dlp update...")
        threading.Thread(target=self._install_updates_worker, daemon=True).start()

    def _install_updates_worker(self):
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        all_ok = True
        try:
            if getattr(self, "_needs_app", False) and self._remote_app_code:
                self.after(0, self._upd_log_msg, "Updating YT Clipper from GitHub...")
                Path(__file__).resolve().write_text(self._remote_app_code, encoding="utf-8")

            cmds = []
            if getattr(self, "_needs_ytdlp", True):
                cmds.append([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default,deno]"])
            if getattr(self, "_needs_ffmpeg", False):
                if os.name == "nt":
                    cmds.append(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-package-agreements", "--accept-source-agreements"])
                elif sys.platform == "darwin":
                    cmds.append(["brew", "install", "ffmpeg"])

            for cmd in cmds:
                self.after(0, self._upd_log_msg, f"Running: {' '.join(cmd)}")
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=creation_flags,
                )
                for line in proc.stdout:
                    line = line.rstrip()
                    if line:
                        self.after(0, self._upd_log_msg, line)
                proc.wait()
                if proc.returncode != 0:
                    all_ok = False

            def _done():
                self.check_upd_btn.configure(state="normal")
                if all_ok:
                    self._upd_log_msg("Installation/update complete!")
                    if messagebox.askyesno(
                        "Update Complete",
                        "Dependencies installed/updated successfully.\n\nRestart YT Clipper now?",
                    ):
                        subprocess.Popen([sys.executable, str(Path(__file__).resolve())])
                        self.destroy()
                else:
                    self._upd_log_msg("Some steps failed. See log above.")
                    self.install_upd_btn.configure(state="normal", bg=ACCENT, fg="#ffffff")

            self.after(0, _done)
        except Exception as exc:
            self.after(0, self._upd_log_msg, f"Error: {exc}")
            self.after(0, lambda: self.check_upd_btn.configure(state="normal"))

    def _build_about_page(self) -> tk.Frame:
        page = tk.Frame(self.container, bg=BG_MAIN)

        card = tk.Frame(
            page,
            bg=BG_SURFACE,
            bd=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=24,
            pady=24,
        )
        card.pack(fill="x", pady=(8, 0))

        tk.Label(
            card,
            text="YT Clipper",
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            font=("Segoe UI Semibold", 14),
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(
            card,
            text="Created by: Ky",
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 10),
        ).pack(anchor="w")

        return page

    def _label(self, parent, text: str, secondary: bool = False) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            bg=BG_MAIN,
            fg=TEXT_SECONDARY if secondary else TEXT_PRIMARY,
            font=("Segoe UI", 9 if secondary else 10),
        )

    def _entry(self, parent) -> tk.Entry:
        return tk.Entry(
            parent,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            disabledbackground=BG_SURFACE,
            disabledforeground=TEXT_MUTED,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=("Segoe UI", 10),
        )

    def _clear_inputs(self):
        self.url_entry.delete(0, tk.END)
        self.name_entry.delete(0, tk.END)
        self.timestamp_enabled.set(False)
        self.start_entry.configure(state="normal")
        self.end_entry.configure(state="normal")
        self.start_entry.delete(0, tk.END)
        self.start_entry.insert(0, "00:00")
        self.end_entry.delete(0, tk.END)
        self.end_entry.insert(0, "01:00")
        self._toggle_timestamps()
        self.dir_entry.delete(0, tk.END)
        self.dir_entry.insert(0, DEFAULT_OUTPUT_DIR)
        self.fast_enabled.set(True)
        self.res_var.set("Best")
        self._set_status("Ready", TEXT_SECONDARY)

    def _toggle_timestamps(self):
        state = "normal" if self.timestamp_enabled.get() else "disabled"
        self.start_entry.configure(state=state)
        self.end_entry.configure(state=state)

    def _browse_directory(self):
        current = self.dir_entry.get().strip() or DEFAULT_OUTPUT_DIR
        chosen = filedialog.askdirectory(initialdir=current if os.path.isdir(current) else None)
        if chosen:
            self.dir_entry.delete(0, tk.END)
            self.dir_entry.insert(0, os.path.normpath(chosen))

    def _log(self, msg: str):
        self.log_text.configure(state="normal")
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def _set_status(self, msg: str, color: str = TEXT_SECONDARY):
        self.status_label.configure(text=msg, fg=color)

    def _start_download(self):
        if self.is_downloading:
            return

        url = self.url_entry.get().strip()
        custom_name = self.name_entry.get().strip()
        out_dir = self.dir_entry.get().strip() or DEFAULT_OUTPUT_DIR
        use_ts = self.timestamp_enabled.get()
        start = self.start_entry.get().strip()
        end = self.end_entry.get().strip()
        use_fast = self.fast_enabled.get()
        resolution = self.res_var.get()

        if not url:
            self._set_status("Please enter a YouTube link.", ERROR)
            return

        if use_ts and (not start or not end):
            self._set_status("Please enter both Start and End timestamps.", ERROR)
            return

        os.makedirs(out_dir, exist_ok=True)
        self.is_downloading = True
        self.download_btn.configure(state="disabled", bg=BG_HOVER)
        self._set_status("Downloading...", ACCENT)

        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")

        threading.Thread(
            target=self._run_download,
            args=(url, custom_name, out_dir, use_ts, start, end, use_fast, resolution),
            daemon=True,
        ).start()

    def _run_download(
        self, url: str, custom_name: str, out_dir: str, use_ts: bool, start: str, end: str, use_fast: bool, resolution: str
    ):
        height = resolution.rstrip("p") if resolution != "Best" else None
        fmt = (
            f"bv*[height<={height}][ext=mp4]+ba[ext=m4a]/b[height<={height}][ext=mp4]/b"
            if height
            else "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b"
        )
        cmd = [
            "yt-dlp",
            "-f",
            fmt,
            "--merge-output-format",
            "mp4",
            "-o",
            os.path.join(out_dir, "%(title)s [%(id)s].%(ext)s"),
        ]
        if use_ts:
            cmd.extend(["--download-sections", f"*{start}-{end}"])
            if not use_fast:
                cmd.append("--force-keyframes-at-cuts")
        cmd.append(url)

        before_files = {p.name: p for p in Path(out_dir).glob("*") if p.is_file()}
        saved_path = None

        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creation_flags,
            )
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    self.after(0, self._log, line)
                    m = re.search(r"Destination:\s+(.+)$", line)
                    if m:
                        saved_path = Path(m.group(1).strip())
            proc.wait()

            if proc.returncode == 0:
                if not saved_path or not saved_path.exists():
                    after_files = [
                        p for p in Path(out_dir).glob("*")
                        if p.is_file() and p.name not in before_files
                    ]
                    if after_files:
                        saved_path = max(after_files, key=lambda p: p.stat().st_mtime)

                if custom_name and saved_path and saved_path.exists():
                    safe_name = re.sub(r'[<>:"/\\|?*]', "_", custom_name)
                    target_path = saved_path.with_name(f"{safe_name}{saved_path.suffix}")
                    if target_path != saved_path:
                        saved_path.replace(target_path)
                        saved_path = target_path

                file_name = saved_path.name if saved_path else "Downloaded Video"
                file_size = format_size(saved_path.stat().st_size) if saved_path and saved_path.exists() else "—"
                self._append_history(
                    {
                        "name": file_name,
                        "link": url,
                        "directory": out_dir,
                        "size": file_size,
                        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    }
                )
                self.after(0, self._set_status, f"Done: {file_name}", SUCCESS)
            else:
                self.after(0, self._set_status, "Download failed. Check output.", ERROR)
        except Exception as exc:
            self.after(0, self._log, f"Error: {exc}")
            self.after(0, self._set_status, "Error running download.", ERROR)
        finally:
            self.after(0, self._finish_download)

    def _finish_download(self):
        self.is_downloading = False
        self.download_btn.configure(state="normal", bg=ACCENT)

    def _append_history(self, entry: dict):
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _load_history(self):
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        if not HISTORY_FILE.exists():
            return
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        for line in reversed(lines):
            try:
                entry = json.loads(line)
                self.history_tree.insert(
                    "",
                    "end",
                    values=(
                        entry.get("name", ""),
                        entry.get("size", "—"),
                        entry.get("directory", ""),
                        entry.get("link", ""),
                    ),
                )
            except json.JSONDecodeError:
                continue

    def _clear_history(self):
        if HISTORY_FILE.exists():
            HISTORY_FILE.unlink()
        self._load_history()

    def _open_selected_dir(self, _event):
        sel = self.history_tree.selection()
        if not sel:
            return
        directory = self.history_tree.item(sel[0], "values")[2]
        if directory and os.path.isdir(directory):
            if os.name == "nt":
                os.startfile(directory)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", directory])
            else:
                subprocess.Popen(["xdg-open", directory])


def ensure_shortcut():
    if os.name != "nt":
        return
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return
    shortcut_path = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "YT Clipper.lnk"
    if shortcut_path.exists():
        return
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    target = str(pythonw if pythonw.exists() else sys.executable)
    script = str(Path(__file__).resolve())
    workdir = str(APP_DIR)
    ps_cmd = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$sc = $ws.CreateShortcut("{shortcut_path}"); '
        f'$sc.TargetPath = "{target}"; '
        f'$sc.Arguments = \'"{script}"\'; '
        f'$sc.WorkingDirectory = "{workdir}"; '
        f'$sc.IconLocation = "shell32.dll,115"; '
        f'$sc.Save()'
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception:
        pass


if __name__ == "__main__":
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        ensure_shortcut()
    app = YTClipperApp()
    app.mainloop()
