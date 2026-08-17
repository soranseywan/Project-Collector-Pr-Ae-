"""
sidebar.py - Folder tree sidebar showing project subdirectories with live counts & Folder Protection (Ignore).
"""

import os
import subprocess
import tkinter as tk
import customtkinter as ctk
from pathlib import Path
from typing import Callable
from ui.theme import THEME, FONTS


class FolderSidebar(ctk.CTkFrame):
    def __init__(self, master, on_folder_change: Callable, on_protected_change: Callable = None, **kw):
        super().__init__(
            master,
            fg_color=THEME['card'],
            corner_radius=10,
            border_width=1,
            border_color=THEME['border'],
            **kw
        )
        self._on_change = on_folder_change
        self._on_protected_change = on_protected_change

        self._rows: dict = {}
        self._selected: set = set()
        self._protected_folders: set = set()
        self._raw_tree_data: dict = {}

        self._build()

    def _build(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color='transparent')
        hdr.pack(fill='x', padx=12, pady=(12, 6))

        ctk.CTkLabel(
            hdr,
            text="📁 Folder Tree",
            font=FONTS['subtitle'],
            text_color=THEME['text']
        ).pack(side='left')

        ctk.CTkButton(
            hdr,
            text="Clear",
            width=48,
            height=22,
            fg_color='transparent',
            hover_color=THEME['card_hover'],
            text_color=THEME['text_dim'],
            font=FONTS['small'],
            command=self._clear_all,
        ).pack(side='right')

        # Divider
        ctk.CTkFrame(self, fg_color=THEME['border'], height=1).pack(fill='x', padx=10, pady=(0, 4))

        # Context Menu for Right Click
        self.context_menu = tk.Menu(self, tearoff=0, bg=THEME['card'], fg=THEME['text'], activebackground=THEME['accent'])
        self.context_menu.add_command(label="🛡️ Protect / Ignore Folder (Prevent Deletion)", command=self._ctx_toggle_protect)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="📂 Open in Explorer", command=self._ctx_open_explorer)
        self._ctx_path: str = ""

        # Scrollable area
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color='transparent',
            scrollbar_button_color=THEME['border'],
            scrollbar_button_hover_color=THEME['accent'],
        )
        self._scroll.pack(fill='both', expand=True, padx=4, pady=4)

    def reapply_theme(self):
        """Re-skin sidebar and rebuild rows with newly chosen theme colors."""
        self.configure(fg_color=THEME['card'], border_color=THEME['border'])
        self._scroll.configure(
            scrollbar_button_color=THEME['border'],
            scrollbar_button_hover_color=THEME['accent']
        )
        if self._raw_tree_data:
            self.populate(self._raw_tree_data, self._protected_folders)

    def populate(self, folder_tree: dict, protected_folders: set = None):
        """Rebuild folder tree from flat folder dict."""
        self._raw_tree_data = folder_tree
        if protected_folders is not None:
            self._protected_folders = set(protected_folders)

        for w in self._scroll.winfo_children():
            w.destroy()
        self._rows.clear()
        self._selected.clear()

        if not folder_tree:
            ctk.CTkLabel(
                self._scroll,
                text="No folders discovered",
                text_color=THEME['text_muted'],
                font=FONTS['small']
            ).pack(pady=20)
            return

        sorted_info = sorted(
            folder_tree.values(),
            key=lambda x: (x.get('path', '').count('/'), x.get('path', '').lower())
        )
        for info in sorted_info:
            self._add_row(info)

    def get_selected(self) -> set:
        return set(self._selected)

    def get_protected_folders(self) -> set:
        return set(self._protected_folders)

    def _add_row(self, info: dict):
        path      = info['path']
        label     = info['label']
        total     = info.get('total', 0)
        deletable = info.get('deletable', 0)
        collect   = info.get('collect', 0)
        depth     = path.count('/')

        is_protected = (path in self._protected_folders) or any(path.startswith(p + '/') for p in self._protected_folders)

        indent = depth * 12

        row = ctk.CTkFrame(self._scroll, fg_color='transparent', cursor='hand2')
        row.pack(fill='x', pady=1, padx=2)

        var = tk.BooleanVar(value=False)

        # Left Checkbox
        left = ctk.CTkFrame(row, fg_color='transparent')
        left.pack(side='left', padx=(indent + 2, 2))

        cb = ctk.CTkCheckBox(
            left,
            text='',
            variable=var,
            width=16,
            checkbox_width=14,
            checkbox_height=14,
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            border_color=THEME['border'],
            command=lambda p=path, v=var: self._toggle(p, v),
        )
        cb.pack()

        # Folder Icon + Name
        if is_protected:
            icon = "🛡️"
            name_color = THEME['green']
        else:
            icon = "📁" if depth == 0 else "└ 📂"
            name_color = THEME['text']

        name_lbl = ctk.CTkLabel(
            row,
            text=f"{icon} {label}",
            font=FONTS['body'],
            text_color=name_color,
            anchor='w',
            cursor='hand2',
        )
        name_lbl.pack(side='left', fill='x', expand=True, padx=(2, 4))
        name_lbl.bind('<Button-1>', lambda e, p=path, v=var: self._label_click(p, v))
        name_lbl.bind('<Button-3>', lambda e, p=path: self._on_right_click(e, p))
        row.bind('<Button-3>', lambda e, p=path: self._on_right_click(e, p))

        # Shield Protect Button (1-Click toggle)
        btn_shield = ctk.CTkButton(
            row,
            text="🛡️" if is_protected else "🛡",
            width=22,
            height=20,
            font=('Segoe UI Emoji', 10),
            fg_color=THEME['green_bg'] if is_protected else 'transparent',
            hover_color=THEME['card_hover'],
            text_color=THEME['green'] if is_protected else THEME['text_muted'],
            border_width=1 if is_protected else 0,
            border_color=THEME['green'],
            command=lambda p=path: self._toggle_protect(p)
        )
        btn_shield.pack(side='right', padx=(2, 4))

        # Count Badge
        if is_protected:
            badge_text = "Protected"
            badge_color = THEME['green']
        elif deletable > 0:
            badge_text = f"🗑 {deletable}"
            badge_color = THEME['red']
        elif collect > 0:
            badge_text = f"📥 {collect}"
            badge_color = THEME['blue']
        else:
            badge_text = f"{total}"
            badge_color = THEME['text_dim']

        badge = ctk.CTkLabel(
            row,
            text=badge_text,
            font=FONTS['small'],
            text_color=badge_color,
            anchor='e',
        )
        badge.pack(side='right', padx=(0, 4))

        # Hover
        for w in (row, name_lbl):
            w.bind('<Enter>', lambda e, r=row: r.configure(fg_color=THEME['card_hover']))
            w.bind('<Leave>', lambda e, r=row, p=path: r.configure(
                fg_color=THEME['row_sel'] if p in self._selected else 'transparent'
            ))

        self._rows[path] = {'row': row, 'var': var, 'badge': badge, 'name_lbl': name_lbl, 'btn_shield': btn_shield}

    def _label_click(self, path: str, var: tk.BooleanVar):
        var.set(not var.get())
        self._toggle(path, var)

    def _toggle(self, path: str, var: tk.BooleanVar):
        if var.get():
            self._selected.add(path)
        else:
            self._selected.discard(path)
        if path in self._rows:
            self._rows[path]['row'].configure(
                fg_color=THEME['row_sel'] if var.get() else 'transparent'
            )
        self._on_change(set(self._selected))

    def _toggle_protect(self, path: str):
        if path in self._protected_folders:
            self._protected_folders.remove(path)
        else:
            self._protected_folders.add(path)

        if self._on_protected_change:
            self._on_protected_change(set(self._protected_folders))

    def _on_right_click(self, event, path: str):
        self._ctx_path = path
        is_p = path in self._protected_folders
        label_txt = "🔓 Unprotect Folder" if is_p else "🛡️ Protect / Ignore Folder (Prevent Deletion)"
        self.context_menu.entryconfigure(0, label=label_txt)
        self.context_menu.post(event.x_root, event.y_root)

    def _ctx_toggle_protect(self):
        if self._ctx_path:
            self._toggle_protect(self._ctx_path)

    def _ctx_open_explorer(self):
        if self._ctx_path:
            # Try to resolve to absolute folder
            root = getattr(self.winfo_toplevel(), 'root_folder', '')
            if root:
                full = os.path.join(root, self._ctx_path) if self._ctx_path != '(Root)' else root
                if os.path.exists(full):
                    subprocess.run(['explorer', full])

    def _clear_all(self):
        for path, r in self._rows.items():
            r['var'].set(False)
            r['row'].configure(fg_color='transparent')
        self._selected.clear()
        self._on_change(set())
