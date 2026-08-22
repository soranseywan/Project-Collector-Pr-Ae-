"""
file_table.py - High-performance sortable table (List View) with DaVinci Gold theme & Spacebar Quick Look.
"""

import os
import subprocess
import tkinter as tk
from tkinter import ttk
import customtkinter as ctk
from pathlib import Path

from ui.theme import THEME, FONTS
from core.file_scanner import MediaFile, FileStatus
from ui.preview_modal import MediaPreviewModal


class FileTableView(ctk.CTkFrame):
    def __init__(self, master, on_selection_change=None, **kwargs):
        super().__init__(
            master,
            fg_color=THEME['card'],
            corner_radius=10,
            border_width=1,
            border_color=THEME['border'],
            **kwargs
        )
        self.on_selection_change = on_selection_change

        self._all_files: list[MediaFile] = []
        self._selected: set[str] = set()
        self.sort_col = "name"
        self.sort_reverse = False

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Style ttk.Treeview with Studio DaVinci colors
        style = ttk.Style()
        style.theme_use('clam')
        style.configure(
            "PrList.Treeview",
            background=THEME['card_alt'],
            foreground=THEME['text'],
            fieldbackground=THEME['card_alt'],
            rowheight=28,
            font=FONTS['body'],
            borderwidth=0
        )
        style.configure(
            "PrList.Treeview.Heading",
            background=THEME['card'],
            foreground=THEME['text_dim'],
            font=FONTS['body_b'],
            borderwidth=1,
            relief='flat'
        )
        style.map("PrList.Treeview.Heading", background=[('active', THEME['card_hover'])])
        style.map("PrList.Treeview", background=[('selected', THEME['row_sel'])], foreground=[('selected', THEME['gold'])])

        # Columns
        self.cols = ("sel", "status", "name", "path", "target", "type", "size", "projects")
        self.tree = ttk.Treeview(
            self,
            columns=self.cols,
            show='headings',
            style="PrList.Treeview",
            selectmode='extended'
        )

        scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.grid(row=0, column=0, sticky='nsew', padx=(6, 0), pady=6)
        scrollbar.grid(row=0, column=1, sticky='ns', padx=(0, 6), pady=6)

        # Headings
        self.tree.heading("sel", text="✓", command=lambda: self._toggle_sort("sel"))
        self.tree.heading("status", text="Status", command=lambda: self._toggle_sort("status"))
        self.tree.heading("name", text="File Name", command=lambda: self._toggle_sort("name"))
        self.tree.heading("path", text="Folder Location", command=lambda: self._toggle_sort("path"))
        self.tree.heading("target", text="Target Subfolder", command=lambda: self._toggle_sort("target"))
        self.tree.heading("type", text="Type", command=lambda: self._toggle_sort("type"))
        self.tree.heading("size", text="Size", command=lambda: self._toggle_sort("size"))
        self.tree.heading("projects", text="Used by Projects", command=lambda: self._toggle_sort("projects"))

        self.tree.column("sel", width=36, minwidth=32, anchor='center', stretch=False)
        self.tree.column("status", width=125, minwidth=90, anchor='w')
        self.tree.column("name", width=220, minwidth=140, anchor='w')
        self.tree.column("path", width=240, minwidth=160, anchor='w')
        self.tree.column("target", width=170, minwidth=110, anchor='w')
        self.tree.column("type", width=70, minwidth=60, anchor='center', stretch=False)
        self.tree.column("size", width=85, minwidth=70, anchor='e', stretch=False)
        self.tree.column("projects", width=200, minwidth=120, anchor='w')

        # Events
        self.tree.bind('<Button-1>', self._on_tree_click)
        self.tree.bind('<Double-1>', self._on_tree_double_click)
        self.tree.bind('<Button-3>', self._on_right_click)

        # Context Menu
        self.context_menu = tk.Menu(self, tearoff=0, bg=THEME['card'], fg=THEME['text'], activebackground=THEME['accent'])
        self.context_menu.add_command(label="▶ Preview Media (Space / Double-Click)", command=self._ctx_preview)
        self.context_menu.add_command(label="📂 Open in Explorer", command=self._ctx_explorer)
        self.context_menu.add_command(label="📋 Copy Full Path", command=self._ctx_copy_path)
        self._ctx_target_file: MediaFile | None = None

    def load(self, files: list[MediaFile]):
        self._all_files = list(files)
        self._refresh_tree()

    def get_selected_files(self) -> list[MediaFile]:
        return [f for f in self._all_files if f.abs_path in self._selected]

    def select_all(self):
        self._selected = {f.abs_path for f in self._all_files}
        self._refresh_tree()
        if self.on_selection_change:
            self.on_selection_change()

    def deselect_all(self):
        self._selected.clear()
        self._refresh_tree()
        if self.on_selection_change:
            self.on_selection_change()

    def select_proxies(self):
        self._selected = {f.abs_path for f in self._all_files if f.is_proxy}
        self._refresh_tree()
        if self.on_selection_change:
            self.on_selection_change()

    def select_duplicates(self):
        self._selected = {f.abs_path for f in self._all_files if f.is_duplicate}
        self._refresh_tree()
        if self.on_selection_change:
            self.on_selection_change()

    def preview_active_or_selected(self):
        """Called on Spacebar key press."""
        item_id = self.tree.focus()
        if item_id and item_id.isdigit():
            idx = int(item_id)
            if idx < len(self._all_files):
                MediaPreviewModal(self.winfo_toplevel(), self._all_files[idx])
                return

        if self._selected:
            sel_path = next(iter(self._selected))
            target = next((f for f in self._all_files if f.abs_path == sel_path), None)
            if target:
                MediaPreviewModal(self.winfo_toplevel(), target)
                return

        if self._all_files:
            MediaPreviewModal(self.winfo_toplevel(), self._all_files[0])

    def reapply_theme(self):
        """Re-skin treeview styles with newly selected theme colors."""
        self.configure(fg_color=THEME['card'], border_color=THEME['border'])
        style = ttk.Style()
        style.configure(
            "PrList.Treeview",
            background=THEME['card_alt'],
            foreground=THEME['text'],
            fieldbackground=THEME['card_alt'],
        )
        style.configure(
            "PrList.Treeview.Heading",
            background=THEME['card'],
            foreground=THEME['text_dim'],
        )
        style.map("PrList.Treeview.Heading", background=[('active', THEME['card_hover'])])
        style.map("PrList.Treeview", background=[('selected', THEME['row_sel'])], foreground=[('selected', THEME['gold'])])
        self._refresh_tree()

    def _refresh_tree(self):
        self._sort_current_files()

        for item in self.tree.get_children():
            self.tree.delete(item)

        MAX_RENDER = 800
        render_slice = self._all_files[:MAX_RENDER]

        for idx, mf in enumerate(render_slice):
            is_sel = mf.abs_path in self._selected
            check_mark = "☑" if is_sel else "☐"

            proj_str = ", ".join(mf.used_by_projects) if mf.used_by_projects else "None"
            target_str = mf.target_collect_rel_path if mf.status == FileStatus.EXTERNAL_USED else ""
            status_str = f"● {mf.status.display_name}"
            if mf.is_folder_ignored:
                status_str = "● 🛡️ Protected (Folder Ignored)"
            elif mf.is_duplicate:
                status_str += " [👥 Dup]"

            tag = 'even' if idx % 2 == 0 else 'odd'
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    check_mark,
                    status_str,
                    mf.name,
                    mf.folder,
                    target_str,
                    mf.type_display,
                    mf.size_display,
                    proj_str
                ),
                tags=(tag,)
            )

        if len(self._all_files) > MAX_RENDER:
            remaining = len(self._all_files) - MAX_RENDER
            self.tree.insert(
                "",
                "end",
                iid="more_notice",
                values=(
                    "—",
                    "",
                    f"... and {remaining:,} more items",
                    "Use search or format pills to narrow down view",
                    "",
                    "",
                    "",
                    ""
                ),
                tags=('odd',)
            )

        self.tree.tag_configure('even', background=THEME['row_even'])
        self.tree.tag_configure('odd', background=THEME['row_odd'])

    def _on_tree_click(self, event):
        region = self.tree.identify_region(event.x, event.y)
        if region == 'cell':
            col = self.tree.identify_column(event.x)
            item_id = self.tree.identify_row(event.y)
            if col == '#1' and item_id and item_id.isdigit():
                idx = int(item_id)
                if idx < len(self._all_files):
                    mf = self._all_files[idx]
                    if mf.abs_path in self._selected:
                        self._selected.remove(mf.abs_path)
                    else:
                        self._selected.add(mf.abs_path)
                    self.tree.set(item_id, column="sel", value="☑" if mf.abs_path in self._selected else "☐")
                    if self.on_selection_change:
                        self.on_selection_change()

    def _on_tree_double_click(self, event):
        item_id = self.tree.focus()
        if item_id and item_id.isdigit():
            idx = int(item_id)
            if idx < len(self._all_files):
                MediaPreviewModal(self.winfo_toplevel(), self._all_files[idx])

    def _on_right_click(self, event):
        item_id = self.tree.identify_row(event.y)
        if item_id and item_id.isdigit():
            self.tree.selection_set(item_id)
            idx = int(item_id)
            if idx < len(self._all_files):
                self._ctx_target_file = self._all_files[idx]
                self.context_menu.post(event.x_root, event.y_root)

    def _ctx_preview(self):
        if self._ctx_target_file:
            MediaPreviewModal(self.winfo_toplevel(), self._ctx_target_file)

    def _ctx_explorer(self):
        if self._ctx_target_file and os.path.exists(self._ctx_target_file.abs_path):
            p = Path(self._ctx_target_file.abs_path)
            subprocess.run(['explorer', '/select,', str(p.resolve())])

    def _ctx_copy_path(self):
        if self._ctx_target_file:
            self.clipboard_clear()
            self.clipboard_append(self._ctx_target_file.abs_path)

    def _toggle_sort(self, col: str):
        if self.sort_col == col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_col = col
            self.sort_reverse = False
        self._refresh_tree()

    def _sort_current_files(self):
        if self.sort_col == "name":
            self._all_files.sort(key=lambda x: x.name.lower(), reverse=self.sort_reverse)
        elif self.sort_col == "size":
            self._all_files.sort(key=lambda x: x.size_bytes, reverse=self.sort_reverse)
        elif self.sort_col == "type":
            self._all_files.sort(key=lambda x: x.media_type, reverse=self.sort_reverse)
        elif self.sort_col == "path":
            self._all_files.sort(key=lambda x: x.folder.lower(), reverse=self.sort_reverse)
        elif self.sort_col == "status":
            self._all_files.sort(key=lambda x: x.status.value, reverse=self.sort_reverse)
        elif self.sort_col == "sel":
            self._all_files.sort(key=lambda x: (x.abs_path in self._selected), reverse=self.sort_reverse)
