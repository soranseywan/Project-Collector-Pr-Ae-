"""
app_window.py - Main application window and workflow coordinator for PrCollector.

Features:
- Dual-Screen workflow: Start Drop Zone & Main Media Analysis Hub.
- Multi-project selector with live Pr/Ae toggles.
- Switchable List View vs Grid View with live video/image thumbnails.
- Folder tree sidebar with live counts.
- Real-time multi-filtering (Status, Format, Extensions, Proxy, Search).
- 1-Click Smart Collect & Clean, Collect External, and Recycle Bin deletion.
"""

import os
import sys
import threading
import tkinter as tk
import tkinter.filedialog as fd
import tkinter.messagebox as mb
import customtkinter as ctk
from pathlib import Path
from PIL import Image

from ui.theme import THEME, FONTS, get_active_theme_name, get_available_themes, set_theme
from ui.summary_cards import SummaryCardsPanel
from ui.sidebar import FolderSidebar
from ui.filter_bar import FilterBar
from ui.file_table import FileTableView
from ui.file_grid import FileGridView
from ui.progress_modal import ProgressModal

from core.file_scanner import (
    scan_workspace, discover_projects, parse_all_projects,
    get_folder_tree, ScanSummary, ProjectInfo, MediaFile, FileStatus, _bytes_display
)
from core.collector_engine import CollectorEngine

try:
    from send2trash import send2trash
    HAS_TRASH = True
except ImportError:
    HAS_TRASH = False

try:
    import windnd
    HAS_WINDND = True
except ImportError:
    HAS_WINDND = False


class PrCollectorApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode('dark')
        ctk.set_default_color_theme('blue')

        self.title("Project Collector — Smart Media Collector & Cleaner")
        self.geometry("1380x880")
        self.minsize(1020, 680)
        self.configure(fg_color=THEME['bg'])

        # Window & Taskbar Icon
        self._base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ico_path = os.path.join(self._base_dir, 'assets', 'icon.ico')
        png_path = os.path.join(self._base_dir, 'assets', 'icon.png')
        if os.path.exists(ico_path):
            try:
                self.iconbitmap(ico_path)
            except Exception:
                pass
        if os.path.exists(png_path):
            try:
                img_icon = tk.PhotoImage(file=png_path)
                self.iconphoto(True, img_icon)
                self._app_icon_photo = img_icon
            except Exception:
                pass

        # State
        self.root_folder: str = ""
        self.summary: ScanSummary | None = None
        self.discovered_projects: list[ProjectInfo] = []
        self.folder_tree: dict = {}
        self.folder_filter: set = set()
        self.ignored_folders: set = set()  # Folders protected / ignored from deletion
        self.all_raw_files: list[MediaFile] = []
        self.filtered_files: list[MediaFile] = []
        self.selected_files: list[MediaFile] = []
        self.current_view_mode: str = 'grid'
        self.is_scanning: bool = False

        # Build UI Screens
        self._build_drop_screen()
        self._build_main_screen()

        # Keyboard shortcuts
        self._bind_keyboard_shortcuts()

        # Setup Drag and Drop
        self.after(200, self._setup_dnd)

    def _bind_keyboard_shortcuts(self):
        """Bind global shortcuts reliably across all keyboard layouts and focus states."""
        def _on_key(event):
            kc = event.keycode
            char = event.char
            ks = str(getattr(event, 'keysym', '')).lower()
            state = event.state

            is_ctrl = (state & 4 != 0) or (state & 0x20000 != 0) or char in ('\x01', '\x0f', '\x0e', '\x18')

            # F5 Key (Refresh scan)
            if kc == 116 or ks == 'f5':
                if self.root_folder:
                    self.start_scan(self.root_folder)
                return "break"

            if is_ctrl or char in ('\x01', '\x0f', '\x0e', '\x18'):
                focused = self.focus_get()
                is_entry_focused = focused and isinstance(focused, (tk.Entry, tk.Text, ctk.CTkEntry))

                # Ctrl + A (Select All)
                if kc == 65 or char == '\x01' or ks in ('a', 'select_all'):
                    if is_entry_focused:
                        return
                    self._shortcut_select_all()
                    return "break"

                # Ctrl + X (Cut text in entry fields, or Open New Project folder dialog if not editing)
                if kc == 88 or char == '\x18' or ks == 'x':
                    if is_entry_focused:
                        return
                    self._browse_folder()
                    return "break"

                # Ctrl + N (Import New Project Folder)
                if kc == 78 or char == '\x0e' or ks == 'n':
                    self._browse_folder()
                    return "break"

                # Ctrl + O (Go back to Start / Drop Screen)
                if kc == 79 or char == '\x0f' or ks == 'o':
                    self._go_to_drop_screen()
                    return "break"

        self.bind_all('<Key>', _on_key)
        self.bind_all('<Control-a>', lambda e: (self._shortcut_select_all(), "break")[1])
        self.bind_all('<Control-A>', lambda e: (self._shortcut_select_all(), "break")[1])
        self.bind_all('<Control-x>', lambda e: (self._browse_folder() if not isinstance(self.focus_get(), (tk.Entry, tk.Text, ctk.CTkEntry)) else None, "break" if not isinstance(self.focus_get(), (tk.Entry, tk.Text, ctk.CTkEntry)) else None)[1])
        self.bind_all('<Control-X>', lambda e: (self._browse_folder() if not isinstance(self.focus_get(), (tk.Entry, tk.Text, ctk.CTkEntry)) else None, "break" if not isinstance(self.focus_get(), (tk.Entry, tk.Text, ctk.CTkEntry)) else None)[1])
        self.bind_all('<Control-n>', lambda e: (self._browse_folder(), "break")[1])
        self.bind_all('<Control-N>', lambda e: (self._browse_folder(), "break")[1])
        self.bind_all('<Control-o>', lambda e: (self._go_to_drop_screen(), "break")[1])
        self.bind_all('<Control-O>', lambda e: (self._go_to_drop_screen(), "break")[1])
        self.bind_all('<F5>',        lambda e: (self.start_scan(self.root_folder) if self.root_folder else None, "break")[1])
        self.bind_all('<space>',     lambda e: self._on_space_pressed(e))

    def _setup_dnd(self):
        if HAS_WINDND:
            try:
                windnd.hook_dropfiles(self, func=self._on_drop_files)
            except Exception as e:
                print(f"windnd hook error: {e}")

    # =========================================================================
    # Screen 1: Start / Drop Screen
    # =========================================================================
    def _build_drop_screen(self):
        self._drop_frame = ctk.CTkFrame(self, fg_color='transparent')
        self._drop_frame.pack(fill='both', expand=True, padx=40, pady=40)

        # Center card container
        self._drop_center_card = ctk.CTkFrame(
            self._drop_frame,
            fg_color=THEME['card'],
            corner_radius=16,
            border_width=1,
            border_color=THEME['border']
        )
        self._drop_center_card.place(relx=0.5, rely=0.5, anchor='center', relwidth=0.75, relheight=0.75)

        # Top-right Theme Switcher on Start Screen
        self._start_theme_var = tk.StringVar(value=get_active_theme_name())
        self._start_theme_menu = ctk.CTkOptionMenu(
            self._drop_center_card,
            variable=self._start_theme_var,
            values=get_available_themes(),
            font=FONTS['small_b'],
            width=135,
            height=28,
            fg_color=THEME['card_alt'],
            button_color=THEME['border'],
            button_hover_color=THEME['border_alt'],
            text_color=THEME['text'],
            dropdown_fg_color=THEME['card'],
            command=self._on_theme_changed
        )
        self._start_theme_menu.place(relx=0.96, rely=0.04, anchor='ne')

        # Brand Title
        brand_frame = ctk.CTkFrame(self._drop_center_card, fg_color='transparent')
        brand_frame.pack(pady=(20, 8))

        logo_path = os.path.join(self._base_dir, 'assets', 'icon.png')
        if os.path.exists(logo_path):
            try:
                pil_logo = Image.open(logo_path)
                logo_img = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(68, 68))
                ctk.CTkLabel(brand_frame, image=logo_img, text='').pack(pady=(0, 4))
            except Exception:
                pass

        title_lbl = ctk.CTkLabel(
            brand_frame,
            text="Project Collector",
            font=('Segoe UI', 28, 'bold'),
            text_color=THEME['text']
        )
        title_lbl.pack()

        sub_lbl = ctk.CTkLabel(
            brand_frame,
            text="Smart Media Collector & Cleaner for Premiere Pro & After Effects",
            font=FONTS['subtitle'],
            text_color=THEME['text_dim']
        )
        sub_lbl.pack(pady=(4, 0))

        # Drop Zone Box
        self._drop_zone = ctk.CTkFrame(
            self._drop_center_card,
            fg_color=THEME['card_alt'],
            corner_radius=12,
            border_width=2,
            border_color=THEME['border_alt']
        )
        self._drop_zone.pack(fill='x', padx=60, pady=(20, 25))

        self._drop_icon = ctk.CTkLabel(
            self._drop_zone,
            text="📁 ⚡ 📥",
            font=('Segoe UI Emoji', 34),
            text_color=THEME['accent']
        )
        self._drop_icon.pack(pady=(28, 8))

        drop_txt = ctk.CTkLabel(
            self._drop_zone,
            text="Drag & Drop Project Root Folder or .prproj / .aep file here",
            font=FONTS['title'],
            text_color=THEME['text']
        )
        drop_txt.pack()

        drop_hint = ctk.CTkLabel(
            self._drop_zone,
            text="Automatically scans all Premiere & After Effects projects in folder",
            font=FONTS['body'],
            text_color=THEME['text_muted']
        )
        drop_hint.pack(pady=(4, 25))

        # Folder Input and Browse Row
        input_row = ctk.CTkFrame(self._drop_center_card, fg_color='transparent')
        input_row.pack(fill='x', padx=60, pady=(0, 25))
        input_row.grid_columnconfigure(0, weight=1)

        self._start_entry = ctk.CTkEntry(
            input_row,
            placeholder_text="Enter folder path or select using browse button...",
            font=FONTS['body'],
            height=42,
            fg_color=THEME['card_alt'],
            border_color=THEME['border'],
            text_color=THEME['text']
        )
        self._start_entry.grid(row=0, column=0, sticky='ew', padx=(0, 10))
        self._start_entry.bind('<Return>', lambda e: self.start_scan(self._start_entry.get()))

        text_btn_color = 'black' if THEME['accent'] in ('#f59e0b', '#fbbf24', '#10b981', '#34d399') else 'white'

        self._btn_start_browse = ctk.CTkButton(
            input_row,
            text="📂 Browse Folder",
            font=FONTS['body_b'],
            height=42,
            width=150,
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            text_color=text_btn_color,
            command=self._browse_folder
        )
        self._btn_start_browse.grid(row=0, column=1, padx=(0, 8))

        self._btn_start_analyze = ctk.CTkButton(
            input_row,
            text="⚡ Analyze Project",
            font=FONTS['body_b'],
            height=42,
            width=150,
            fg_color=THEME['smart'],
            hover_color=THEME['smart_h'],
            text_color=text_btn_color,
            command=lambda: self.start_scan(self._start_entry.get())
        )
        self._btn_start_analyze.grid(row=0, column=2)

    # =========================================================================
    # Screen 2: Main Media Analysis Hub
    # =========================================================================
    def _build_main_screen(self):
        self._main_frame = ctk.CTkFrame(self, fg_color='transparent')
        # Packed only after scan completes

        self._main_frame.grid_rowconfigure(3, weight=1)
        self._main_frame.grid_columnconfigure(0, weight=1)

        # 1. Top Navigation Bar
        self._build_top_nav()

        # 2. Projects & Stats Row
        self._build_projects_and_stats()

        # 3. Filter Bar
        self.filter_bar = FilterBar(
            self._main_frame,
            on_filter_change=self._apply_filters
        )
        self.filter_bar.grid(row=2, column=0, sticky='ew', padx=14, pady=(0, 6))

        # 4. Central Body: Sidebar (Left) + Media View (Right)
        body_frame = ctk.CTkFrame(self._main_frame, fg_color='transparent')
        body_frame.grid(row=3, column=0, sticky='nsew', padx=14, pady=(0, 6))
        body_frame.grid_rowconfigure(0, weight=1)
        body_frame.grid_columnconfigure(1, weight=1)

        # Left Sidebar (Folder Tree)
        self.sidebar = FolderSidebar(
            body_frame,
            on_folder_change=self._on_sidebar_folder_change,
            on_protected_change=self._on_sidebar_protected_change,
            width=240
        )
        self.sidebar.grid(row=0, column=0, sticky='nsew', padx=(0, 8))

        # Right Media Container (Holds Grid View and List View)
        self.media_container = ctk.CTkFrame(body_frame, fg_color='transparent')
        self.media_container.grid(row=0, column=1, sticky='nsew')
        self.media_container.grid_rowconfigure(0, weight=1)
        self.media_container.grid_columnconfigure(0, weight=1)

        # Grid View (Default)
        self.grid_view = FileGridView(
            self.media_container,
            on_selection_change=self._on_view_selection_change
        )

        # List / Table View
        self.table_view = FileTableView(
            self.media_container,
            on_selection_change=self._on_view_selection_change
        )

        # Pack grid by default
        self.grid_view.pack(fill='both', expand=True)

        # 5. Bottom Action Bar
        self._build_bottom_action_bar()

    def _build_top_nav(self):
        self._top_nav = ctk.CTkFrame(self._main_frame, fg_color=THEME['card'], corner_radius=10, border_width=1, border_color=THEME['border'])
        self._top_nav.grid(row=0, column=0, sticky='ew', padx=14, pady=(10, 6))
        self._top_nav.grid_columnconfigure(1, weight=1)

        # Back Button
        self._btn_back = ctk.CTkButton(
            self._top_nav,
            text="← New Scan",
            font=FONTS['body_b'],
            width=100,
            height=32,
            fg_color=THEME['card_alt'],
            hover_color=THEME['card_hover'],
            text_color=THEME['text'],
            command=self._go_to_drop_screen
        )
        self._btn_back.grid(row=0, column=0, padx=(10, 8), pady=8)

        # Current Path Indicator
        self._path_display_lbl = ctk.CTkLabel(
            self._top_nav,
            text="📁 Project Root: -",
            font=FONTS['body_b'],
            text_color=THEME['text'],
            anchor='w'
        )
        self._path_display_lbl.grid(row=0, column=1, sticky='w', padx=8)

        # Theme Selector (Compact Pro Dropdown)
        self.theme_var = tk.StringVar(value=get_active_theme_name())
        self.theme_menu = ctk.CTkOptionMenu(
            self._top_nav,
            variable=self.theme_var,
            values=get_available_themes(),
            font=FONTS['small_b'],
            width=140,
            height=30,
            fg_color=THEME['card_alt'],
            button_color=THEME['border'],
            button_hover_color=THEME['border_alt'],
            text_color=THEME['text'],
            dropdown_fg_color=THEME['card'],
            dropdown_text_color=THEME['text'],
            command=self._on_theme_changed
        )
        self.theme_menu.grid(row=0, column=2, padx=(0, 8), pady=8)

        # Rescan Button
        self.btn_rescan = ctk.CTkButton(
            self._top_nav,
            text="⚡ Rescan",
            font=FONTS['body_b'],
            width=90,
            height=30,
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            text_color='black' if 'Gold' in get_active_theme_name() or 'Emerald' in get_active_theme_name() else 'white',
            command=lambda: self.start_scan(self.root_folder)
        )
        self.btn_rescan.grid(row=0, column=3, padx=(0, 10), pady=8)

    def _build_projects_and_stats(self):
        top_section = ctk.CTkFrame(self._main_frame, fg_color='transparent')
        top_section.grid(row=1, column=0, sticky='ew', padx=14, pady=(0, 6))
        top_section.grid_columnconfigure(1, weight=1)

        # 1. Detected Projects Frame (Left)
        self.projects_box = ctk.CTkFrame(top_section, fg_color=THEME['card'], corner_radius=10, border_width=1, border_color=THEME['border'], width=360)
        self.projects_box.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
        self.projects_box.pack_propagate(False)

        proj_header = ctk.CTkFrame(self.projects_box, fg_color='transparent')
        proj_header.pack(fill='x', padx=10, pady=(8, 4))
        ctk.CTkLabel(proj_header, text="🎬 Detected Projects", font=FONTS['subtitle'], text_color=THEME['text']).pack(side='left')

        self.proj_scroll = ctk.CTkScrollableFrame(self.projects_box, fg_color='transparent', height=65)
        self.proj_scroll.pack(fill='both', expand=True, padx=6, pady=(0, 6))

        # 2. Summary Metric Cards (Right) - Interactive with 1-Click Instant Status Filtering
        self.summary_panel = SummaryCardsPanel(top_section, on_card_click=self._on_summary_card_clicked)
        self.summary_panel.grid(row=0, column=1, sticky='nsew')

    def _build_bottom_action_bar(self):
        self.action_bar = ctk.CTkFrame(self._main_frame, fg_color=THEME['card'], corner_radius=10, border_width=1, border_color=THEME['border'])
        self.action_bar.grid(row=4, column=0, sticky='ew', padx=14, pady=(0, 10))
        self.action_bar.grid_columnconfigure(0, weight=1)

        # Left: Selection details & Quick toggles
        left_box = ctk.CTkFrame(self.action_bar, fg_color='transparent')
        left_box.grid(row=0, column=0, sticky='w', padx=12, pady=8)

        self.sel_stat_lbl = ctk.CTkLabel(
            left_box,
            text="0 files selected",
            font=FONTS['body_b'],
            text_color=THEME['text_dim']
        )
        self.sel_stat_lbl.pack(side='left', padx=(0, 12))

        btn_sel_all = ctk.CTkButton(
            left_box,
            text="Select All",
            font=FONTS['small'],
            width=70,
            height=26,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._select_all_action
        )
        btn_sel_all.pack(side='left', padx=3)

        btn_desel_all = ctk.CTkButton(
            left_box,
            text="Deselect All",
            font=FONTS['small'],
            width=76,
            height=26,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._deselect_all_action
        )
        btn_desel_all.pack(side='left', padx=3)

        btn_sel_proxies = ctk.CTkButton(
            left_box,
            text="⚡ Proxies",
            font=FONTS['small'],
            width=70,
            height=26,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._select_proxies_action
        )
        btn_sel_proxies.pack(side='left', padx=3)

        btn_sel_dups = ctk.CTkButton(
            left_box,
            text="👥 Duplicates",
            font=FONTS['small'],
            width=85,
            height=26,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._select_duplicates_action
        )
        btn_sel_dups.pack(side='left', padx=3)

        # Right: Action Buttons
        right_box = ctk.CTkFrame(self.action_bar, fg_color='transparent')
        right_box.grid(row=0, column=1, sticky='e', padx=10, pady=8)

        # Mode: Copy vs Move (Cut)
        self.collect_mode_var = tk.StringVar(value="Copy")
        self.mode_seg = ctk.CTkSegmentedButton(
            right_box,
            values=["Copy", "Move (Cut)"],
            variable=self.collect_mode_var,
            font=FONTS['small'],
            selected_color=THEME['accent'],
            selected_hover_color=THEME['accent_h'],
            unselected_color=THEME['card_alt'],
            unselected_hover_color=THEME['card_hover'],
            text_color=THEME['text'],
            height=28,
            width=140
        )
        self.mode_seg.set("Copy")
        self.mode_seg.pack(side='left', padx=(0, 10))

        # Recycle Bin Option
        self.trash_var = tk.BooleanVar(value=True)
        if HAS_TRASH:
            trash_cb = ctk.CTkCheckBox(
                right_box,
                text="Use Recycle Bin",
                variable=self.trash_var,
                font=FONTS['small'],
                text_color=THEME['text_dim'],
                fg_color=THEME['accent'],
                checkbox_width=15,
                checkbox_height=15
            )
            trash_cb.pack(side='left', padx=(0, 12))

        # 1. Collect Button
        self.btn_collect = ctk.CTkButton(
            right_box,
            text="📥 Collect External",
            font=FONTS['body_b'],
            height=36,
            fg_color=THEME['collect'],
            hover_color=THEME['collect_h'],
            command=self._execute_collect
        )
        self.btn_collect.pack(side='left', padx=4)

        # 2. Clean Button
        self.btn_clean = ctk.CTkButton(
            right_box,
            text="🗑️ Clean Unused",
            font=FONTS['body_b'],
            height=36,
            fg_color=THEME['clean'],
            hover_color=THEME['clean_h'],
            command=self._execute_clean
        )
        self.btn_clean.pack(side='left', padx=4)

        # 3. 1-Click Smart Collect & Clean
        self.btn_smart = ctk.CTkButton(
            right_box,
            text="⚡ Smart Collect & Clean",
            font=FONTS['body_b'],
            height=36,
            fg_color=THEME['smart'],
            hover_color=THEME['smart_h'],
            command=self._execute_smart
        )
        self.btn_smart.pack(side='left', padx=4)

    # =========================================================================
    # Scanning and Parsing Workflow
    # =========================================================================
    def _browse_folder(self):
        folder = fd.askdirectory(title="Select Project Root Folder")
        if folder:
            self._start_entry.delete(0, 'end')
            self._start_entry.insert(0, folder)
            self.start_scan(folder)

    def _on_drop_files(self, filenames):
        if filenames:
            try:
                raw = filenames[0]
                if isinstance(raw, bytes):
                    try:
                        raw = raw.decode('utf-8')
                    except UnicodeDecodeError:
                        raw = raw.decode('mbcs', errors='replace')
                path = Path(raw)
                folder = str(path.parent) if path.is_file() else str(path)
                self.after(20, lambda p=folder: self._apply_dropped_folder(p))
            except Exception as e:
                print(f"Error handling drop: {e}")

    def _apply_dropped_folder(self, folder: str):
        self._start_entry.delete(0, 'end')
        self._start_entry.insert(0, folder)
        self.start_scan(folder)

    def start_scan(self, folder_path: str):
        folder = folder_path.strip().strip('"\'')
        if not folder or not os.path.exists(folder):
            mb.showerror("Error", f"Folder not found:\n{folder}")
            return

        if self.is_scanning:
            return

        self.root_folder = folder
        self.is_scanning = True
        self._btn_start_analyze.configure(text="Analyzing...", state='disabled')
        if hasattr(self, 'btn_rescan'):
            self.btn_rescan.configure(text="Scanning...", state='disabled')

        # Run Scan in Background Thread
        thread = threading.Thread(target=self._run_scan_thread, args=(folder,), daemon=True)
        thread.start()

    def _run_scan_thread(self, folder: str):
        try:
            projects = discover_projects(folder)
            parse_all_projects(projects)
            summary = scan_workspace(folder, projects, ignored_folders=self.ignored_folders)
            self.after(0, lambda: self._on_scan_complete(projects, summary))
        except Exception as e:
            self.after(0, lambda: self._on_scan_error(str(e)))

    def _on_scan_complete(self, projects: list[ProjectInfo], summary: ScanSummary):
        self.is_scanning = False
        self._btn_start_analyze.configure(text="⚡ Analyze Project", state='normal')
        if hasattr(self, 'btn_rescan'):
            self.btn_rescan.configure(text="⚡ Rescan", state='normal')

        self.discovered_projects = projects
        self.summary = summary
        self.folder_filter = set()

        # Combine all files
        self.all_raw_files = (
            summary.external_files +
            summary.internal_unused_files +
            summary.internal_used_files +
            summary.missing_files
        )

        # Switch to Main Screen
        self._drop_frame.pack_forget()
        self._main_frame.pack(fill='both', expand=True)

        # Update Top Path
        self._path_display_lbl.configure(text=f"📁 Project Root: {self.root_folder}")

        # Update Project Tags
        self._populate_projects_box(projects)

        # Update Stats Cards
        self.summary_panel.update_all(summary.stats)

        # Update Extensions in Filter Bar
        exts = [f.extension for f in self.all_raw_files]
        self.filter_bar.set_available_extensions(exts)

        # Update Folder Tree Sidebar
        self.folder_tree = get_folder_tree(self.all_raw_files, ignored_folders=self.ignored_folders)
        self.sidebar.populate(self.folder_tree, protected_folders=self.ignored_folders)

        # Apply Filters & Load Data
        self._apply_filters()

    def _on_scan_error(self, err_msg: str):
        self.is_scanning = False
        self._btn_start_analyze.configure(text="⚡ Analyze Project", state='normal')
        if hasattr(self, 'btn_rescan'):
            self.btn_rescan.configure(text="⚡ Rescan", state='normal')
        mb.showerror("Scan Error", f"Failed to analyze project:\n{err_msg}")

    def _populate_projects_box(self, projects: list[ProjectInfo]):
        for w in self.proj_scroll.winfo_children():
            w.destroy()

        if not projects:
            ctk.CTkLabel(
                self.proj_scroll,
                text="No .prproj or .aep files found in folder",
                font=FONTS['small'],
                text_color=THEME['text_muted']
            ).pack(pady=10)
            return

        for proj in projects:
            row = ctk.CTkFrame(self.proj_scroll, fg_color=THEME['card_alt'], corner_radius=6, height=26)
            row.pack(fill='x', pady=2)
            row.pack_propagate(False)

            var = tk.BooleanVar(value=proj.is_enabled)
            cb = ctk.CTkCheckBox(
                row,
                text="",
                variable=var,
                width=16,
                checkbox_width=14,
                checkbox_height=14,
                fg_color=THEME['accent'],
                command=lambda p=proj, v=var: self._on_project_toggled(p, v)
            )
            cb.pack(side='left', padx=(6, 4))

            badge_text = "Pr" if proj.app_type == 'pr' else "Ae"
            badge_fg = THEME['pr_color'] if proj.app_type == 'pr' else THEME['ae_color']
            badge_bg = THEME['pr_bg'] if proj.app_type == 'pr' else THEME['ae_bg']

            ctk.CTkLabel(
                row,
                text=badge_text,
                font=FONTS['badge'],
                text_color=badge_fg,
                fg_color=badge_bg,
                corner_radius=4,
                width=24,
                height=18
            ).pack(side='left', padx=(0, 6))

            ctk.CTkLabel(
                row,
                text=proj.name,
                font=FONTS['small'],
                text_color=THEME['text'],
                anchor='w'
            ).pack(side='left', fill='x', expand=True)

            ref_cnt = len(proj.referenced_names)
            ctk.CTkLabel(
                row,
                text=f"{ref_cnt} files",
                font=FONTS['small'],
                text_color=THEME['text_dim']
            ).pack(side='right', padx=(0, 6))

    def _on_project_toggled(self, proj: ProjectInfo, var: tk.BooleanVar):
        proj.is_enabled = var.get()
        cached = getattr(self.summary, 'cached_disk_files', None) if self.summary else None
        summary = scan_workspace(
            self.root_folder,
            self.discovered_projects,
            ignored_folders=self.ignored_folders,
            cached_disk_files=cached
        )
        self.summary = summary
        self.all_raw_files = (
            summary.external_files +
            summary.internal_unused_files +
            summary.internal_used_files +
            summary.missing_files
        )
        self.summary_panel.update_all(summary.stats)
        self.folder_tree = get_folder_tree(self.all_raw_files, ignored_folders=self.ignored_folders)
        self.sidebar.populate(self.folder_tree, protected_folders=self.ignored_folders)
        self._apply_filters()

    def _on_sidebar_protected_change(self, protected_folders: set):
        self.ignored_folders = set(protected_folders)
        if not self.root_folder or not self.discovered_projects:
            return
        cached = getattr(self.summary, 'cached_disk_files', None) if self.summary else None
        summary = scan_workspace(
            self.root_folder,
            self.discovered_projects,
            ignored_folders=self.ignored_folders,
            cached_disk_files=cached
        )
        self.summary = summary
        self.all_raw_files = (
            summary.external_files +
            summary.internal_unused_files +
            summary.internal_used_files +
            summary.missing_files
        )
        self.summary_panel.update_all(summary.stats)
        self.folder_tree = get_folder_tree(self.all_raw_files, ignored_folders=self.ignored_folders)
        self.sidebar.populate(self.folder_tree, protected_folders=self.ignored_folders)
        self._apply_filters()

    # =========================================================================
    # Filtering and View Switching
    # =========================================================================
    def _apply_filters(self, filter_state: dict = None):
        if not self.summary:
            return

        if filter_state is None:
            filter_state = self.filter_bar.get_filter_state()

        filtered = FilterBar.apply_filters(
            self.all_raw_files,
            filter_state,
            self.folder_filter
        )
        self.filtered_files = filtered
        self.current_view_mode = filter_state.get('view_mode', 'grid')
        grid_size = filter_state.get('grid_size', 'Medium')

        if self.current_view_mode == 'grid':
            self.table_view.pack_forget()
            self.grid_view.set_card_size(grid_size)
            self.grid_view.load(filtered)
            self.grid_view.pack(fill='both', expand=True)
        else:
            self.grid_view.pack_forget()
            self.table_view.load(filtered)
            self.table_view.pack(fill='both', expand=True)

        self._on_view_selection_change()

    def _on_sidebar_folder_change(self, selected_folders: set):
        self.folder_filter = selected_folders
        self._apply_filters()

    def _on_view_selection_change(self, _=None):
        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        self.selected_files = active_view.get_selected_files()

        n = len(self.selected_files)
        if n:
            total_size = sum(f.size_bytes for f in self.selected_files)
            self.sel_stat_lbl.configure(
                text=f"{n} file{'s' if n != 1 else ''} selected  ({_bytes_display(total_size)})",
                text_color=THEME['text']
            )
        else:
            self.sel_stat_lbl.configure(
                text=f"0 of {len(self.filtered_files)} selected",
                text_color=THEME['text_dim']
            )

    def _select_all_action(self):
        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        active_view.select_all()

    def _deselect_all_action(self):
        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        active_view.deselect_all()

    def _select_proxies_action(self):
        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        active_view.select_proxies()

    def _select_duplicates_action(self):
        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        active_view.select_duplicates()

    def _shortcut_select_all(self):
        self._select_all_action()

    def _on_space_pressed(self, event=None):
        # Don't trigger if user is typing in search entry
        try:
            focused = self.focus_get()
            if isinstance(focused, tk.Entry) or isinstance(focused, ctk.CTkEntry):
                return
        except Exception:
            pass

        active_view = self.grid_view if self.current_view_mode == 'grid' else self.table_view
        if hasattr(active_view, 'preview_active_or_selected'):
            active_view.preview_active_or_selected()

    def _on_summary_card_clicked(self, status: FileStatus | None):
        """Interactive 1-Click filter from the 4 top metric cards."""
        self.filter_bar.set_status_filter_direct(status)

    def _on_theme_changed(self, new_theme: str):
        set_theme(new_theme)
        if hasattr(self, 'theme_var'):
            self.theme_var.set(new_theme)
        if hasattr(self, '_start_theme_var'):
            self._start_theme_var.set(new_theme)

        self._apply_theme_to_all_widgets()

    def _apply_theme_to_all_widgets(self):
        text_btn_color = 'black' if THEME['accent'] in ('#f59e0b', '#fbbf24', '#10b981', '#34d399') else 'white'

        # Root Window
        self.configure(fg_color=THEME['bg'])

        # Start Screen
        if hasattr(self, '_drop_center_card'):
            self._drop_center_card.configure(fg_color=THEME['card'], border_color=THEME['border'])
        if hasattr(self, '_drop_zone'):
            self._drop_zone.configure(fg_color=THEME['card_alt'], border_color=THEME['border_alt'])
        if hasattr(self, '_drop_icon'):
            self._drop_icon.configure(text_color=THEME['accent'])
        if hasattr(self, '_btn_start_browse'):
            self._btn_start_browse.configure(fg_color=THEME['accent'], hover_color=THEME['accent_h'], text_color=text_btn_color)
        if hasattr(self, '_btn_start_analyze'):
            self._btn_start_analyze.configure(fg_color=THEME['smart'], hover_color=THEME['smart_h'], text_color=text_btn_color)
        if hasattr(self, '_start_entry'):
            self._start_entry.configure(fg_color=THEME['card_alt'], border_color=THEME['border'], text_color=THEME['text'])
        if hasattr(self, '_start_theme_menu'):
            self._start_theme_menu.configure(fg_color=THEME['card_alt'], button_color=THEME['border'], button_hover_color=THEME['border_alt'], text_color=THEME['text'], dropdown_fg_color=THEME['card'])

        # Top Nav
        if hasattr(self, '_top_nav'):
            self._top_nav.configure(fg_color=THEME['card'], border_color=THEME['border'])
        if hasattr(self, '_btn_back'):
            self._btn_back.configure(fg_color=THEME['card_alt'], hover_color=THEME['card_hover'], text_color=THEME['text'])
        if hasattr(self, 'btn_rescan'):
            self.btn_rescan.configure(fg_color=THEME['accent'], hover_color=THEME['accent_h'], text_color=text_btn_color)
        if hasattr(self, 'theme_menu'):
            self.theme_menu.configure(fg_color=THEME['card_alt'], button_color=THEME['border'], button_hover_color=THEME['border_alt'], text_color=THEME['text'], dropdown_fg_color=THEME['card'])

        # Projects Box
        if hasattr(self, 'projects_box'):
            self.projects_box.configure(fg_color=THEME['card'], border_color=THEME['border'])
            if self.discovered_projects:
                self._populate_projects_box(self.discovered_projects)

        # Summary Cards Panel
        if hasattr(self, 'summary_panel'):
            self.summary_panel.reapply_theme()
            if self.summary:
                self.summary_panel.update_all(self.summary.stats)

        # Filter Bar
        if hasattr(self, 'filter_bar'):
            self.filter_bar.reapply_theme()

        # Sidebar
        if hasattr(self, 'sidebar'):
            self.sidebar.reapply_theme()

        # Bottom Action Bar
        if hasattr(self, 'action_bar'):
            self.action_bar.configure(fg_color=THEME['card'], border_color=THEME['border'])
        if hasattr(self, 'mode_seg'):
            self.mode_seg.configure(
                selected_color=THEME['accent'],
                selected_hover_color=THEME['accent_h'],
                unselected_color=THEME['card_alt'],
                unselected_hover_color=THEME['card_hover'],
                text_color=THEME['text']
            )
        if hasattr(self, 'btn_collect'):
            self.btn_collect.configure(
                fg_color=THEME['collect'],
                hover_color=THEME['collect_h'],
                text_color='black' if THEME['collect'] in ('#f59e0b', '#fbbf24', '#10b981', '#34d399') else 'white'
            )
        if hasattr(self, 'btn_clean'):
            self.btn_clean.configure(fg_color=THEME['clean'], hover_color=THEME['clean_h'])
        if hasattr(self, 'btn_smart'):
            self.btn_smart.configure(fg_color=THEME['smart'], hover_color=THEME['smart_h'], text_color=text_btn_color)

        # Grid View and Table View
        if hasattr(self, 'table_view'):
            self.table_view.reapply_theme()
        if hasattr(self, 'grid_view'):
            self.grid_view.reapply_theme()

        if self.summary:
            self._apply_filters()

    def _go_to_drop_screen(self):
        self._main_frame.pack_forget()
        self._drop_frame.pack(fill='both', expand=True, padx=40, pady=40)

    # =========================================================================
    # Execution: Collect, Clean, Smart 1-Click
    # =========================================================================
    def _execute_collect(self):
        # Collect external files from current selection or all external files
        to_collect = [f for f in self.selected_files if f.status == FileStatus.EXTERNAL_USED]
        if not to_collect and self.summary:
            to_collect = self.summary.external_files

        if not to_collect:
            mb.showinfo("Info", "No external files found to collect.")
            return

        total_size = sum(f.size_bytes for f in to_collect)
        mode = "move" if "move" in self.collect_mode_var.get().lower() else "copy"
        action_name = "Move (Cut)" if mode == "move" else "Copy"

        ok = mb.askyesno(
            f"Confirm {action_name}",
            f"{action_name} {len(to_collect)} external file(s) ({_bytes_display(total_size)}) directly into project folder:\n\n"
            f"{self.root_folder}\\{{media_type}}\\\n\n"
            f"{'Note: Files will be MOVED from their original location.' if mode == 'move' else 'Note: Original files will remain intact.'}"
        )
        if not ok:
            return

        self._start_collect_thread(to_collect, mode=mode)

    def _start_collect_thread(self, files: list[MediaFile], mode: str = "copy", on_finished=None):
        cancel_event = threading.Event()
        title_txt = "✂ Moving External Files..." if mode == "move" else "📥 Copying External Files..."
        modal = ProgressModal(self, title=title_txt, cancel_event=cancel_event)

        def progress_cb(cur, tot, fname, frac, err):
            self.after(0, lambda: modal.update_progress(cur, tot, fname, frac, err))

        def run():
            res = CollectorEngine.collect_files(
                files=files,
                root_folder=self.root_folder,
                mode=mode,
                progress_callback=progress_cb,
                cancel_event=cancel_event
            )
            self.after(0, lambda: self._on_collect_done(res, modal, on_finished))

        threading.Thread(target=run, daemon=True).start()

    def _on_collect_done(self, res: dict, modal: ProgressModal, on_finished=None):
        modal.destroy()
        mode_str = "moved" if res.get('mode') == 'move' else "collected"
        msg = f"Successfully {mode_str} {res['success_count']} file(s)."
        if res['skipped_count']:
            msg += f"\nSkipped: {res['skipped_count']} already in folder / duplicate."
        if res['failed_count']:
            msg += f"\nFailed ({res['failed_count']}):\n" + "\n".join(res['errors'][:5])
        mb.showinfo("Collect Done", msg)

        if on_finished:
            on_finished()
        else:
            self.start_scan(self.root_folder)

    def _execute_clean(self):
        # Delete selected unused files
        to_delete = [f for f in self.selected_files if f.status == FileStatus.INTERNAL_UNUSED]
        if not to_delete and self.summary:
            to_delete = self.summary.internal_unused_files

        if not to_delete:
            mb.showinfo("Info", "No unused files selected for cleanup.\n(Files used in projects are protected).")
            return

        total_size = sum(f.size_bytes for f in to_delete)
        use_trash = self.trash_var.get() and HAS_TRASH
        method_str = "moved to Windows Recycle Bin" if use_trash else "PERMANENTLY DELETED"

        ok = mb.askyesno(
            "Confirm Cleanup",
            f"{len(to_delete)} unused file(s) totalling {_bytes_display(total_size)} will be {method_str}.\n\n"
            "Files used in Premiere or After Effects are protected and will NOT be touched.\n\n"
            "Proceed?",
            icon='warning'
        )
        if not ok:
            return

        self._start_clean_thread(to_delete)

    def _start_clean_thread(self, files: list[MediaFile], on_finished=None):
        cancel_event = threading.Event()
        modal = ProgressModal(self, title="🗑️ Cleaning Unused Files...", cancel_event=cancel_event)

        def progress_cb(cur, tot, fname, frac, err):
            self.after(0, lambda: modal.update_progress(cur, tot, fname, frac, err))

        def run():
            res = CollectorEngine.delete_files(
                files=files,
                progress_callback=progress_cb,
                cancel_event=cancel_event
            )
            self.after(0, lambda: self._on_clean_done(res, modal, on_finished))

        threading.Thread(target=run, daemon=True).start()

    def _on_clean_done(self, res: dict, modal: ProgressModal, on_finished=None):
        modal.destroy()
        msg = f"Successfully removed {res['deleted_count']} unused file(s)."
        if res['failed_count']:
            msg += f"\nFailed ({res['failed_count']}):\n" + "\n".join(res['errors'][:5])
        mb.showinfo("Cleanup Done", msg)

        if on_finished:
            on_finished()
        else:
            self.start_scan(self.root_folder)

    def _execute_smart(self):
        if not self.summary:
            return

        ext_files = self.summary.external_files
        unused_files = self.summary.internal_unused_files

        if not ext_files and not unused_files:
            mb.showinfo("Clean Workspace", "Everything is already consolidated! No external files to collect and no unused files found.")
            return

        ext_size = sum(f.size_bytes for f in ext_files)
        unused_size = sum(f.size_bytes for f in unused_files)
        mode = "move" if "move" in self.collect_mode_var.get().lower() else "copy"
        action_verb = "Move (Cut)" if mode == "move" else "Copy"

        ok = mb.askyesno(
            "⚡ 1-Click Smart Collect & Clean",
            f"Smart Workflow will:\n"
            f"1. 📥 {action_verb} {len(ext_files)} external file(s) ({_bytes_display(ext_size)}) directly into project folder ({self.root_folder})\n"
            f"2. 🗑️ Move {len(unused_files)} unused file(s) ({_bytes_display(unused_size)}) to Recycle Bin\n\n"
            f"Proceed with Smart Consolidation?",
            icon='question'
        )
        if not ok:
            return

        if ext_files:
            self._start_collect_thread(
                ext_files,
                mode=mode,
                on_finished=lambda: (
                    self._start_clean_thread(unused_files) if unused_files else self.start_scan(self.root_folder)
                )
            )
        elif unused_files:
            self._start_clean_thread(unused_files)
