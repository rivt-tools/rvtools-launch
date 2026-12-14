#!/usr/bin/env python3
"""
rivt Tools Launcher
===================
A Tkinter front end for engineering tools that each live in their own
folder (usually their own git repo), grouped by the prefix before the
first hyphen in the folder name:

    rivt-tools/                  <- this launcher lives here
        tool_launcher.pyw
        logo.png                 <- logo shown on the screens (click opens LOGO_URL)
        struct-colrebar/         <- category "struct", one tool
            rivt-tool.json       <- the tool's name, description, main script
            column_bar_calculator.py
        struct-steelprop/ ...
        geotech-retload/ ...
        dwg-welddxf/ ...

Labels come straight from the folder names, exactly as written:
struct-colrebar is the tool "colrebar" in the category "struct".
The window opens on the categories, one button per prefix. Clicking one
shows its tools, one button each with a description.

Run:  python tool_launcher.py      (or double-click a .pyw copy for no console)
Standard library only (Pillow, if installed, is used to scale the logo smoothly).

Using it
  * Adding a tool: put (or git clone) its folder next to this launcher, named
    <prefix>-<name>, e.g. struct-beamcalc. It appears the next time the screen
    is drawn (go back to the category screen or press F5). A new prefix makes
    a new category. Folders without a hyphen are ignored. The prefix is used
    exactly as written, so Struct- and struct- are two different categories.
  * Removing a tool: move or delete its folder. Renaming the part before the
    hyphen moves it to another category; renaming the part after it changes
    the button label.
  * Each tool folder carries its own rivt-tool.json:
        {"description": "Minimum number of longitudinal bars ...",
         "script": "column_bar_calculator.py"}
    Optional keys: "kind" (python | open | folder), "args" (use {file} to be
    asked for a file at start), "python" (a specific python.exe).
    Without the file, the description comes from the main script's
    docstring, and the main script is found automatically when the folder
    has only one runnable script; otherwise the launcher asks once and saves
    the choice. Edit... (right-click a tool, or its ... button) writes the file.
  * Typing in Filter on the category screen searches the tools in every
    category. Esc or the mouse Back button returns to the category screen;
    the mouse Forward button reopens the last category.
  * logo.png next to this file is shown on the screens (replace it to change
    the logo); clicking it opens LOGO_URL (set near the top of this file).
"""

import ast
import json
import os
import shlex
import subprocess
import sys
import tempfile
import webbrowser
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "rivt Tools"
BASE_DIR = Path(__file__).resolve().parent
TOOL_FILE = "rivt-tool.json"                 # inside each tool folder
LOGO_FILE = BASE_DIR / "logo.png"    # shown on the screens; replace the file to change it
LOGO_URL = "https://rivt.tools"       # the logo opens this link when clicked
LOGO_CHECK_MS = 3000                 # how often to look for a changed logo file
LOGO_HOME_SCALE = 1.25               # opening-screen logo height / category button height
LOGO_PAGE_SCALE = 1.0                # tool-page logo height / category button height
LOGO_PAGE_INSET = "0.5i"             # gap between the tool-page logo and the window edge

KINDS = {
    "python": "Run with Python",
    "open": "Open with default program",
    "folder": "Open the tool's folder",
}
KIND_BY_LABEL = {v: k for k, v in KINDS.items()}
SCRIPT_TYPES = (".py", ".pyw")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def is_visible_dir(p):
    return p.is_dir() and not p.name.startswith((".", "_"))


def open_path(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - opening the user's own file
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def default_python():
    """pythonw.exe on Windows (no console window), otherwise sys.executable."""
    exe = Path(sys.executable)
    if sys.platform.startswith("win"):
        w = exe.with_name("pythonw.exe")
        if w.exists():
            return str(w)
    return str(exe)


def describe_script(path):
    """Return (name, description) guessed from a script's docstring/comments."""
    path = Path(path)
    stem_name = path.stem.replace("_", " ").replace("-", " ").title()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return stem_name, ""

    doc = None
    if path.suffix.lower() in (".py", ".pyw"):
        try:
            doc = ast.get_docstring(ast.parse(text))
        except SyntaxError:
            doc = None
    if doc is None:  # leading comment block (Ruby, shell, or a .py without docstring)
        lines = []
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("#!"):
                continue
            if s.startswith("#"):
                lines.append(s.lstrip("#").strip())
            elif s:
                break
        doc = "\n".join(lines)
    if not doc:
        return stem_name, ""

    paras, cur = [], []
    for line in doc.splitlines():
        s = line.strip()
        if s and set(s) <= set("=-~#*"):
            continue
        if not s:
            if cur:
                paras.append(cur)
                cur = []
        else:
            cur.append(s)
    if cur:
        paras.append(cur)
    if not paras:
        return stem_name, ""

    first = paras[0]
    title = first[0]
    for sep in (" - ", " -- ", " — ", ": "):
        if title.lower().startswith(path.name.lower()) and sep in title:
            title = title.split(sep, 1)[1].strip()
            break
    if title.lower() == path.name.lower():
        title = ""
    rest = first[1:]
    if " - " in title and len(title.split(" - ", 1)[0]) <= 45:
        title, lead = (s.strip() for s in title.split(" - ", 1))
        rest = [lead[:1].upper() + lead[1:]] + rest
    if len(title) > 45 and "(" in title and not title.endswith("."):
        title = title.split("(", 1)[0].strip()

    if rest:
        body = " ".join(rest)
    elif len(paras) > 1:
        body = " ".join(paras[1])
    else:
        body = ""

    if title and len(title) <= 45 and not title.endswith("."):
        name, desc = title, body
    else:
        name, desc = stem_name, " ".join(x for x in (title, body) if x)
    if desc:
        desc = desc[:1].upper() + desc[1:]
    if len(desc) > 320:
        desc = desc[:317].rsplit(" ", 1)[0] + "..."
    return name, desc


def looks_runnable(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "__main__" in text or "mainloop" in text


def scripts_in(folder):
    return sorted((p for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() in (".py", ".pyw")),
                  key=lambda p: p.name.lower())


def read_json(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def split_prefix(folder_name):
    """'struct-colrebar' -> ('struct', 'colrebar'); no hyphen -> (None, name)."""
    if "-" not in folder_name:
        return None, folder_name
    prefix, rest = folder_name.split("-", 1)
    if not prefix or not rest:
        return None, folder_name
    return prefix, rest


# ---------------------------------------------------------------------------
# Tools and categories
# ---------------------------------------------------------------------------

class Tool:
    """One tool folder (repo) named <prefix>-<name>, with optional rivt-tool.json."""

    def __init__(self, path):
        self.path = Path(path)
        self.prefix, self.short = split_prefix(self.path.name)
        self.file = self.path / TOOL_FILE
        self.load()

    def load(self):
        self.info = read_json(self.file, {}) if self.file.exists() else {}
        self.has_file = bool(self.info)
        self.script = self.info.get("script") or self._guess_script()
        self._doc = None

    def _guess_script(self):
        """The main script when it's unambiguous, else None."""
        try:
            scripts = scripts_in(self.path)
        except OSError:
            return None
        runnable = [p for p in scripts if looks_runnable(p)]
        if len(runnable) == 1:
            return runnable[0].name
        if not runnable and len(scripts) == 1:
            return scripts[0].name
        return None

    def candidates(self):
        """Scripts the user can pick as the main one (runnable ones first)."""
        try:
            scripts = scripts_in(self.path)
        except OSError:
            return []
        return sorted(scripts, key=lambda p: (not looks_runnable(p), p.name.lower()))

    def _docstring(self):
        if self._doc is None:
            sp = self.script_path
            self._doc = describe_script(sp) if sp and sp.is_file() else ("", "")
        return self._doc

    @property
    def script_path(self):
        if not self.script:
            return None
        p = Path(self.script)
        return p if p.is_absolute() else self.path / p

    @property
    def state(self):
        """'ok', 'missing' (named script not found) or 'choose' (no main script)."""
        if not self.script:
            return "choose"
        return "ok" if self.script_path.exists() else "missing"

    @property
    def name(self):
        return self.short          # the folder name after the prefix, exactly as written

    @property
    def description(self):
        return self.info.get("description") or self._docstring()[1]

    @property
    def kind(self):
        return self.info.get("kind", "python")

    def save(self, info):
        write_json(self.file, info)
        self.load()


class Category:
    """All tool folders sharing one prefix."""

    def __init__(self, prefix, tools):
        self.prefix = prefix
        self.name = prefix              # shown exactly as written in the folder names
        self.tools = sorted(tools, key=lambda t: (t.name.lower(), t.name))


def find_categories():
    """Group the tool folders next to this file by prefix.
    Returns (categories sorted by prefix, names of ignored folders)."""
    groups, ignored = {}, []
    for p in sorted(BASE_DIR.iterdir(), key=lambda p: p.name.lower()):
        if not is_visible_dir(p):
            continue
        prefix, _ = split_prefix(p.name)
        if prefix is None:
            ignored.append(p.name)
            continue
        groups.setdefault(prefix, []).append(Tool(p))
    cats = [Category(k, v) for k, v in groups.items()]
    return sorted(cats, key=lambda c: (c.name.lower(), c.name)), ignored


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

class _Dialog(tk.Toplevel):
    def __init__(self, master, title):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.result = None
        self.bind("<Escape>", lambda e: self.destroy())

    def _show(self):
        self.grab_set()
        self.wait_visibility()
        self.focus_set()


class ToolDialog(_Dialog):
    """Edit a tool's rivt-tool.json. self.result is the new info dict."""

    def __init__(self, master, tool, note=""):
        super().__init__(master, f"Edit tool — {tool.path.name}")
        self.resizable(True, False)
        self.tool = tool
        info = tool.info

        rel = [p.relative_to(tool.path).as_posix() for p in tool.candidates()]
        self.v_script = tk.StringVar(value=tool.script or (rel[0] if rel else ""))
        self.v_kind = tk.StringVar(value=KINDS.get(info.get("kind", "python"), KINDS["python"]))
        self.v_args = tk.StringVar(value=info.get("args", ""))
        self.v_python = tk.StringVar(value=info.get("python", ""))

        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        if note:
            ttk.Label(f, text=note, font=master.f_bold, wraplength=520, justify="left"
                      ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(0, 8))
            r += 1
        ttk.Label(f, text="Tool folder").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Label(f, text=str(tool.path)).grid(row=r, column=1, columnspan=2, sticky="w", pady=3)
        r += 1
        ttk.Label(f, text="Main script").grid(row=r, column=0, sticky="w", pady=3)
        cb = ttk.Combobox(f, textvariable=self.v_script, values=rel, width=58)
        cb.grid(row=r, column=1, sticky="ew", pady=3)
        cb.bind("<<ComboboxSelected>>", lambda e: self.fill_from_script(only_blank=True))
        ttk.Button(f, text="Browse...", command=self.browse).grid(row=r, column=2, padx=(6, 0))
        r += 1
        ttk.Label(f, text="Button label").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Label(f, text=f"{tool.name}   (from the folder name; rename the folder to change it)"
                  ).grid(row=r, column=1, sticky="w", pady=3)
        r += 1
        ttk.Label(f, text="Description").grid(row=r, column=0, sticky="nw", pady=3)
        ttk.Button(f, text="From script", command=self.fill_from_script
                   ).grid(row=r + 1, column=0, sticky="nw", pady=(0, 3))
        self.t_desc = tk.Text(f, height=5, width=60, wrap="word",
                              font=tkfont.nametofont("TkDefaultFont"))
        self.t_desc.grid(row=r, column=1, columnspan=2, rowspan=2, sticky="ew", pady=3)
        self.t_desc.insert("1.0", info.get("description") or (tool.description if tool.script else ""))
        r += 2
        ttk.Label(f, text="When clicked").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(f, textvariable=self.v_kind, values=list(KINDS.values()),
                     state="readonly").grid(row=r, column=1, sticky="w", pady=3)
        r += 1
        ttk.Label(f, text="Arguments").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(f, textvariable=self.v_args).grid(row=r, column=1, sticky="ew", pady=3)
        ttk.Label(f, text="optional", style="Small.TLabel").grid(row=r, column=2, sticky="w", padx=(6, 0))
        r += 1
        ttk.Label(f, text="Python exe").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(f, textvariable=self.v_python).grid(row=r, column=1, sticky="ew", pady=3)
        ttk.Button(f, text="Browse...", command=self.browse_python).grid(row=r, column=2, padx=(6, 0))
        r += 1
        ttk.Label(f, text=f"Saved to {TOOL_FILE} in the tool folder.   Python exe blank = the "
                  "launcher's Python.   {file} in Arguments asks for a file at start.",
                  style="Small.TLabel", wraplength=520, justify="left"
                  ).grid(row=r, column=1, columnspan=2, sticky="w")
        r += 1
        b = ttk.Frame(f)
        b.grid(row=r, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(b, text="Save", command=self.ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left")
        if not self.t_desc.get("1.0", "end").strip():
            self.fill_from_script(only_blank=True, quiet=True)
        self._show()

    def _abs_script(self):
        s = self.v_script.get().strip()
        if not s:
            return None
        p = Path(s)
        return p if p.is_absolute() else self.tool.path / p

    def browse(self):
        path = filedialog.askopenfilename(
            parent=self, title="Choose the tool's main script", initialdir=str(self.tool.path),
            filetypes=[("Python scripts", "*.py *.pyw"), ("All files", "*.*")])
        if not path:
            return
        p = Path(path)
        try:
            self.v_script.set(p.resolve().relative_to(self.tool.path.resolve()).as_posix())
        except ValueError:
            messagebox.showerror(APP_TITLE, "Choose a file inside the tool's own folder.",
                                 parent=self)
            return
        self.v_kind.set(KINDS["python" if p.suffix.lower() in SCRIPT_TYPES else "open"])
        self.fill_from_script(only_blank=True)

    def browse_python(self):
        path = filedialog.askopenfilename(
            parent=self, title="Choose python executable",
            filetypes=[("Programs", "*.exe"), ("All files", "*.*")]
            if sys.platform.startswith("win") else [("All files", "*")])
        if path:
            self.v_python.set(path)

    def fill_from_script(self, only_blank=False, quiet=False):
        path = self._abs_script()
        if not path or not path.is_file():
            if not quiet:
                messagebox.showinfo(APP_TITLE, "Choose a main script first.", parent=self)
            return
        _, desc = describe_script(path)
        if not (only_blank and self.t_desc.get("1.0", "end").strip()):
            self.t_desc.delete("1.0", "end")
            self.t_desc.insert("1.0", desc)

    def ok(self):
        path = self._abs_script()
        if not path or not path.is_file():
            messagebox.showerror(APP_TITLE, "Choose a main script that exists in the tool folder.",
                                 parent=self)
            return
        result = dict(self.tool.info)      # keep any keys this dialog doesn't show
        result.pop("name", None)           # the label comes from the folder name
        result.update({
            "description": " ".join(self.t_desc.get("1.0", "end").split()),
            "script": self.v_script.get().strip(),
            "kind": KIND_BY_LABEL.get(self.v_kind.get(), "python"),
        })
        for key, var in (("args", self.v_args), ("python", self.v_python)):
            if var.get().strip():
                result[key] = var.get().strip()
            else:
                result.pop(key, None)
        self.result = result
        self.destroy()


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class Launcher(tk.Tk):
    POLL_MS = 3000          # how long after launch to check for an early crash
    BTN_MAX_LINE_PX = 230   # longest line of a button name before it wraps

    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("860x770")
        self.minsize(560, 360)
        self.logs = []
        self.current = None      # None = category screen, else a Category
        self._last_prefix = None  # last category opened (for the mouse Forward button)
        self._btn_px = 180
        self._desc_labels = []
        self.categories, self.ignored = [], []

        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        base = tkfont.nametofont("TkDefaultFont")
        self.f_bold = base.copy()
        self.f_bold.configure(weight="bold", size=max(10, base.cget("size")))
        self.f_title = base.copy()
        self.f_title.configure(weight="bold", size=16)
        style.configure("Tool.TButton", font=self.f_bold, padding=(10, 8), justify="center")
        style.configure("Card.TFrame", relief="groove", borderwidth=1)
        style.configure("Small.TLabel", foreground="gray")

        self.v_filter = tk.StringVar()
        self.v_filter.trace_add("write", lambda *a: self.refresh())
        self.bar = ttk.Frame(self, padding=(10, 10, 10, 6))
        self.bar.pack(fill="x")
        self.status = tk.StringVar(value=f"Tools folder: {BASE_DIR}")
        self.footer = ttk.Frame(self, padding=(10, 4, 10, 6))
        self.footer.pack(fill="x", side="bottom")
        self.footer_logo = ttk.Label(self.footer, cursor="hand2")
        self.footer_logo.bind("<Button-1>", lambda e: self.open_logo_link())
        ttk.Label(self.footer, textvariable=self.status, style="Small.TLabel",
                  anchor="w").pack(side="left", fill="x", expand=True)

        probe = ttk.Button(self, text="Xg", style="Tool.TButton")
        self._set_logo_heights(max(32, probe.winfo_reqheight()))
        probe.destroy()
        self._logo_cache = {}
        self._logo_sized = False
        self._logo_mtime = self._logo_stamp()
        self.after(LOGO_CHECK_MS, self._watch_logo)
        self._build_list()

        self.bind("<Escape>", lambda e: self.show_home() if self.current else None)
        self.bind("<Alt-Left>", lambda e: self.show_home() if self.current else None)
        self.bind("<F5>", lambda e: self.rescan())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_home()

    # ---------------------------------------------------------------- layout
    def _build_list(self):
        outer = ttk.Frame(self)
        outer.pack(fill="both", expand=True, padx=10)
        self.canvas = tk.Canvas(outer, highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_resize)
        self.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(
            int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units"))
        # Mouse side buttons: Back = category screen, Forward = reopen the last category.
        # On Linux (X11) buttons 4/5 are the scroll wheel and the side buttons are 8/9;
        # on Windows and macOS Tk 8.6 reports the side buttons as 4/5 (Tk 9: 8/9).
        if self.tk.call("tk", "windowingsystem") == "x11":
            self.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
            self.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
            back, fwd = ("<Button-8>",), ("<Button-9>",)
        else:
            back, fwd = ("<Button-4>", "<Button-8>"), ("<Button-5>", "<Button-9>")
        for seq in back:
            try:
                self.bind_all(seq, lambda e: self._mouse_nav(e, back=True))
            except tk.TclError:
                pass
        for seq in fwd:
            try:
                self.bind_all(seq, lambda e: self._mouse_nav(e, back=False))
            except tk.TclError:
                pass

    def _mouse_nav(self, event, back):
        try:
            if event.widget.winfo_toplevel() is not self:   # ignore clicks in dialogs
                return
        except (tk.TclError, AttributeError):
            return
        if back and self.current is not None:
            self.show_home()
        elif not back and self.current is None and self._last_prefix:
            self.show_category(self._last_prefix)

    def _build_bar(self):
        for w in self.bar.winfo_children():
            w.destroy()
        if self.current is None:
            img = self.logo_image(self.logo_h_main)
            if img is not None:
                logo = ttk.Label(self.bar, image=img, cursor="hand2")
                logo.pack(side="left", padx=(0, 10))
                logo.bind("<Button-1>", lambda e: self.open_logo_link())
            ttk.Label(self.bar, text=APP_TITLE, font=self.f_title).pack(side="left")
            ttk.Button(self.bar, text="Open tools folder",
                       command=lambda: open_path(BASE_DIR)).pack(side="right")
        else:
            ttk.Button(self.bar, text="← Categories", command=self.show_home
                       ).pack(side="left", padx=(0, 10))
            ttk.Label(self.bar, text=self.current.name, font=self.f_title).pack(side="left")
        ttk.Entry(self.bar, textvariable=self.v_filter, width=22).pack(side="right", padx=(16, 6))
        ttk.Label(self.bar, text="Filter").pack(side="right")

    # ---------------------------------------------------------------- logo
    @staticmethod
    def _logo_stamp():
        try:
            st = LOGO_FILE.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def logo_image(self, height):
        """The logo scaled to `height` pixels, or None if there's no logo file.
        Images are cached until the file changes."""
        stamp = self._logo_stamp()
        if stamp is None:
            return None
        key = (height, stamp)
        if key in self._logo_cache:
            return self._logo_cache[key]
        img = None
        try:
            from PIL import Image, ImageTk          # smooth scaling when Pillow is installed
            with Image.open(LOGO_FILE) as src:
                src = src.convert("RGBA")
                w = max(1, round(src.width * height / src.height))
                img = ImageTk.PhotoImage(src.resize((w, height), Image.LANCZOS), master=self)
        except ImportError:
            try:                                     # plain Tk: whole-number shrink only
                full = tk.PhotoImage(master=self, file=str(LOGO_FILE))
                img = full.subsample(max(1, round(full.height() / height)))
            except tk.TclError:
                img = None
        except Exception:
            img = None
        self._logo_cache = {k: v for k, v in self._logo_cache.items() if k[1] == stamp}
        self._logo_cache[key] = img
        return img

    def _set_logo_heights(self, button_h):
        self._btn_h = button_h
        self.logo_h_main = max(32, round(button_h * LOGO_HOME_SCALE))
        self.logo_h_small = max(22, round(button_h * LOGO_PAGE_SCALE))

    def _size_logo_to_buttons(self):
        """Match the header logo to the height of the category buttons as drawn."""
        self.update_idletasks()
        for card in self.inner.winfo_children():
            for w in card.winfo_children():
                if isinstance(w, ttk.Button) and str(w.cget("style")) == "Tool.TButton":
                    h = w.winfo_height()
                    if h > 10:
                        self._logo_sized = True
                        if abs(h - self._btn_h) > 2:
                            self._set_logo_heights(h)
                            if self.current is None:
                                self._build_bar()
                    return

    def _update_footer_logo(self):
        img = self.logo_image(self.logo_h_small) if self.current is not None else None
        if img is None:
            self.footer_logo.pack_forget()
        else:
            self.footer_logo.configure(image=img)
            inset = round(self.winfo_fpixels(LOGO_PAGE_INSET))
            self.footer_logo.pack(side="right", padx=(0, inset),
                                  before=self.footer.winfo_children()[-1])

    def _watch_logo(self):
        stamp = self._logo_stamp()
        if stamp != self._logo_mtime:
            self._logo_mtime = stamp
            self._build_bar()
            self._update_footer_logo()
        self.after(LOGO_CHECK_MS, self._watch_logo)

    def open_logo_link(self):
        webbrowser.open(LOGO_URL)

    def _wrap_name(self, name):
        lines, cur = [], ""
        for word in name.split():
            trial = f"{cur} {word}".strip()
            if cur and self.f_bold.measure(trial) > self.BTN_MAX_LINE_PX:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            lines.append(cur)
        return "\n".join(lines) or "?"

    def _fit_buttons(self, names):
        widest = max((self.f_bold.measure(line) for n in names
                      for line in self._wrap_name(n).split("\n")), default=150)
        self._btn_px = max(180, widest + 40)

    def _desc_wrap(self, width=None):
        width = width or self.canvas.winfo_width()
        return max(200, width - self._btn_px - 150)

    def _on_resize(self, event):
        self.canvas.itemconfigure(self.win, width=event.width)
        wrap = self._desc_wrap(event.width)
        for lbl in self._desc_labels:
            try:
                lbl.configure(wraplength=wrap)
            except tk.TclError:
                pass

    # ---------------------------------------------------------------- views
    def _scan(self):
        self.categories, self.ignored = find_categories()

    def _find(self, prefix):
        return next((c for c in self.categories if c.prefix == prefix), None)

    def show_home(self):
        self.current = None
        self._scan()
        self.title(APP_TITLE)
        self.v_filter.set("")
        self._build_bar()
        self.refresh()
        n_tools = sum(len(c.tools) for c in self.categories)
        msg = f"{n_tools} tools in {len(self.categories)} categories   {BASE_DIR}"
        if self.ignored:
            msg += f"   (ignored, no prefix: {', '.join(self.ignored)})"
        self.status.set(msg)
        self._update_footer_logo()
        if not self._logo_sized:
            self.after_idle(self._size_logo_to_buttons)

    def show_category(self, prefix):
        self._scan()
        cat = self._find(prefix)
        if cat is None:
            messagebox.showinfo(APP_TITLE, f"There are no longer any '{prefix}-' tool folders.")
            self.show_home()
            return
        self.current = cat
        self._last_prefix = prefix
        self.title(f"{APP_TITLE} — {cat.name}")
        self.v_filter.set("")
        self._build_bar()
        self.refresh()
        self.canvas.yview_moveto(0)
        self.status.set(f"{cat.name}: {len(cat.tools)} tool(s), folders {prefix}-*")
        self._update_footer_logo()

    def rescan(self):
        if self.current is None:
            self.show_home()
        else:
            self.show_category(self.current.prefix)

    def refresh(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self._desc_labels = []
        needle = self.v_filter.get().strip().lower()

        if self.current is None and not needle:
            self._fit_buttons(c.name for c in self.categories)
            wrap = self._desc_wrap()
            for cat in self.categories:
                self._category_card(cat, wrap)
            if not self.categories:
                ttk.Label(self.inner, padding=20, wraplength=600, justify="left",
                          text="No tool folders yet. Put each tool in a folder next to this "
                          "launcher named <prefix>-<name>, e.g. struct-colrebar, then press F5."
                          ).pack()
            return

        # tool cards: one category, or a search across all of them
        cats = [self.current] if self.current else self.categories
        hits = []
        for cat in cats:
            for tool in cat.tools:
                hay = " ".join((tool.name, tool.description, tool.path.name,
                                tool.script or "")).lower()
                if not needle or needle in hay:
                    hits.append((cat, tool))
        self._fit_buttons(t.name for _, t in hits)
        wrap = self._desc_wrap()
        for cat, tool in hits:
            self._tool_card(cat, tool, wrap, show_cat=self.current is None)
        if not hits:
            ttk.Label(self.inner, text="No tools match the filter.", padding=20).pack()

    # ---------------------------------------------------------------- cards
    def _card_frame(self):
        card = ttk.Frame(self.inner, style="Card.TFrame", padding=8)
        card.pack(fill="x", pady=4)
        card.columnconfigure(0, minsize=self._btn_px)
        card.columnconfigure(1, weight=1)
        return card

    def _card_body(self, card, title, command, desc_text, meta_text, menu_fn,
                   meta_color="gray", side_buttons=None):
        btn = ttk.Button(card, text=self._wrap_name(title), style="Tool.TButton", command=command)
        btn.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 12))
        desc = ttk.Label(card, text=desc_text, wraplength=self._desc_wrap(), justify="left")
        desc.grid(row=0, column=1, sticky="nw")
        self._desc_labels.append(desc)
        meta = ttk.Label(card, text=meta_text, style="Small.TLabel", foreground=meta_color)
        meta.grid(row=1, column=1, sticky="sw", pady=(4, 0))
        if menu_fn is None:
            pass
        elif side_buttons:
            side = ttk.Frame(card)
            side.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(8, 0))
            for text, cmd in side_buttons:
                ttk.Button(side, text=text, width=9, command=cmd).pack(fill="x", pady=(0, 3))
        else:
            more = ttk.Button(card, text="...", width=3)
            more.configure(command=lambda: menu_fn().tk_popup(
                more.winfo_rootx(), more.winfo_rooty() + more.winfo_height()))
            more.grid(row=0, column=2, sticky="ne", padx=(8, 0))
        if menu_fn is not None:
            for w in (card, desc, meta, btn):
                w.bind("<Button-3>", lambda e: menu_fn().tk_popup(e.x_root, e.y_root))

    def _category_card(self, cat, wrap):
        names = [t.name for t in cat.tools]
        desc = " | ".join(names)
        count = f"{len(names)} tool" + ("" if len(names) == 1 else "s")
        self._card_body(self._card_frame(), cat.name, lambda: self.show_category(cat.prefix),
                        desc, f"{cat.prefix}-*   {count}", None)

    def _tool_card(self, cat, tool, wrap, show_cat=False):
        state = tool.state
        where = f"{tool.path.name}/{tool.script or ''}"
        if show_cat:
            where = f"{cat.name}  •  {where}"
        color = "gray"
        if state == "missing":
            where += "   (file not found)"
            color = "#b03a2e"
        elif state == "choose":
            where += "   (click to choose the main script)"
            color = "#b26a00"
        self._card_body(self._card_frame(), tool.name, lambda: self.launch(tool),
                        tool.description or "(no description)", where,
                        lambda: self._tool_menu(tool), meta_color=color)

    # ---------------------------------------------------------------- menus
    def _tool_menu(self, tool):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Run", command=lambda: self.launch(tool))
        m.add_command(label="Open folder", command=lambda: open_path(tool.path))
        m.add_separator()
        m.add_command(label="Edit...", command=lambda: self.edit_tool(tool))
        return m

    # ---------------------------------------------------------------- actions
    def launch(self, tool):
        if not tool.path.is_dir():
            messagebox.showinfo(APP_TITLE, f"The folder {tool.path.name} no longer exists.")
            self.rescan()
            return
        if tool.state == "choose":
            self.edit_tool(tool, note=f"{tool.path.name} has more than one script. Choose the "
                           "one the button should start; it's saved for next time.")
            return
        if tool.kind == "folder":
            open_path(tool.path)
            return
        script = tool.script_path
        if not script.exists():
            messagebox.showerror(APP_TITLE, f"Can't find\n{script}\n\nUse Edit... to choose the "
                                 "tool's main script.")
            return
        if tool.kind == "open":
            open_path(script)
            self.status.set(f"Opened {script.name}")
            return

        args = []
        if tool.info.get("args"):
            args = shlex.split(tool.info["args"], posix=not sys.platform.startswith("win"))
            if any("{file}" in a for a in args):
                chosen = filedialog.askopenfilename(
                    parent=self, title=f"{tool.name}: choose a file", initialdir=str(tool.path))
                if not chosen:
                    return
                args = [a.replace("{file}", chosen) for a in args]
        cmd = [tool.info.get("python") or default_python(), str(script)] + args
        log = tempfile.NamedTemporaryFile(prefix="rivt_tools_", suffix=".log", delete=False)
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
        try:
            proc = subprocess.Popen(cmd, cwd=str(tool.path), stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=flags)
        except OSError as exc:
            log.close()
            messagebox.showerror(APP_TITLE, f"Couldn't start {tool.name}:\n\n{exc}")
            return
        self.logs.append((proc, log))
        self.status.set(f"Started {tool.name}")
        self.after(self.POLL_MS, lambda: self._check_early_exit(tool.name, proc, log))

    def _check_early_exit(self, name, proc, log):
        code = proc.poll()
        if code is None or code == 0:
            return
        try:
            log.flush()
            text = Path(log.name).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            text = ""
        text = text[-3000:] or "(no error output)"
        hint = ""
        if "ModuleNotFoundError" in text or "No module named" in text:
            hint = ("\n\nA package is missing. Install it with pip for the Python this "
                    "tool runs with, or set the tool's Python exe with Edit...")
        elif "usage:" in text and "error:" in text:
            hint = ("\n\nThis looks like a command-line tool that needs arguments. "
                    "Use Edit... to set them (put {file} where a file name goes).")
        messagebox.showerror(APP_TITLE, f"{name} stopped with exit code {code}:\n\n{text}{hint}")
        self.status.set(f"{name} failed to start")

    def edit_tool(self, tool, note=""):
        dlg = ToolDialog(self, tool, note=note)
        self.wait_window(dlg)
        if dlg.result:
            try:
                tool.save(dlg.result)
            except OSError as exc:
                messagebox.showerror(APP_TITLE, f"Couldn't save {tool.file}:\n{exc}")
                return
            self.rescan()
            self.status.set(f"Saved {tool.path.name}/{TOOL_FILE}")

    def on_close(self):
        for proc, log in self.logs:
            try:
                log.close()
                if proc.poll() is not None:
                    os.remove(log.name)
            except OSError:
                pass
        self.destroy()


if __name__ == "__main__":
    Launcher().mainloop()
