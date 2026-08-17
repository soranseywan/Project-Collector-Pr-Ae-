"""
filter_bar.py - Compact Pro Studio Filter Bar with 1-Click Quick Filter Pills & Live Re-Skin.
"""

import tkinter as tk
import customtkinter as ctk
from ui.theme import THEME, FONTS
from core.file_scanner import FileStatus


class FilterBar(ctk.CTkFrame):
    def __init__(self, master, on_filter_change=None, **kwargs):
        super().__init__(
            master,
            fg_color=THEME['card'],
            corner_radius=10,
            border_width=1,
            border_color=THEME['border'],
            **kwargs
        )
        self.on_filter_change = on_filter_change
        self._debounce_timer = None
        self._available_exts = ['All Extensions']
        self._active_pill = 'All'

        self._build_ui()

    def _build_ui(self):
        wrapper = ctk.CTkFrame(self, fg_color='transparent')
        wrapper.pack(fill='x', padx=8, pady=6)

        # 1. Quick Filter Pills Row (Left)
        pills_frame = ctk.CTkFrame(wrapper, fg_color='transparent')
        pills_frame.pack(side='left', padx=(0, 10))

        self.pills = {}
        pill_defs = [
            ('All',        '⚡ All'),
            ('Video',      '🎬 Videos'),
            ('Audio',      '🎵 Audio'),
            ('Image',      '🎨 Images'),
            ('Duplicates', '👥 Duplicates'),
            ('Proxies',    '⚡ Proxies'),
        ]

        text_btn_color = 'black' if 'Gold' in THEME.get('accent', '') or THEME['accent'] in ('#f59e0b', '#10b981', '#fbbf24') else 'white'

        for key, label in pill_defs:
            btn = ctk.CTkButton(
                pills_frame,
                text=label,
                font=FONTS['small_b'],
                height=26,
                width=65 if key == 'All' else (74 if key in ('Video', 'Audio', 'Image') else 86),
                fg_color=THEME['accent'] if key == 'All' else THEME['card_alt'],
                hover_color=THEME['accent_h'] if key == 'All' else THEME['card_hover'],
                text_color=text_btn_color if key == 'All' else THEME['text'],
                border_width=1,
                border_color=THEME['border'] if key != 'All' else THEME['accent'],
                corner_radius=14,
                command=lambda k=key: self._on_pill_click(k)
            )
            btn.pack(side='left', padx=2)
            self.pills[key] = btn

        # Divider
        self._divider = ctk.CTkFrame(wrapper, fg_color=THEME['border'], width=1, height=22)
        self._divider.pack(side='left', padx=6)

        # 2. Extension Dropdown
        self.ext_var = tk.StringVar(value="All Extensions")
        self.ext_menu = ctk.CTkOptionMenu(
            wrapper,
            variable=self.ext_var,
            values=self._available_exts,
            font=FONTS['small'],
            fg_color=THEME['card_alt'],
            button_color=THEME['border'],
            button_hover_color=THEME['border_alt'],
            text_color=THEME['text'],
            dropdown_fg_color=THEME['card'],
            width=105,
            height=26,
            command=lambda v: self._notify()
        )
        self.ext_menu.pack(side='left', padx=(0, 6))

        # 3. Status Variables (Accessible by metric cards or manual toggling)
        self.status_vars = {
            FileStatus.EXTERNAL_USED:   tk.BooleanVar(value=True),
            FileStatus.INTERNAL_UNUSED: tk.BooleanVar(value=True),
            FileStatus.INTERNAL_USED:   tk.BooleanVar(value=True),
            FileStatus.MISSING:         tk.BooleanVar(value=True),
        }

        # 4. Right Controls (Reset, Search, View Mode)
        # Reset Button
        self.btn_reset = ctk.CTkButton(
            wrapper,
            text="Reset",
            width=46,
            height=26,
            font=FONTS['small'],
            fg_color='transparent',
            hover_color=THEME['card_hover'],
            border_color=THEME['border'],
            border_width=1,
            text_color=THEME['text_dim'],
            command=self.reset
        )
        self.btn_reset.pack(side='right', padx=(4, 0))

        # Search Box
        search_frame = ctk.CTkFrame(wrapper, fg_color='transparent')
        search_frame.pack(side='right', padx=(6, 0))

        self.search_entry = ctk.CTkEntry(
            search_frame,
            placeholder_text="🔍 Search file...",
            font=FONTS['small'],
            width=130,
            height=26,
            fg_color=THEME['card_alt'],
            border_color=THEME['border'],
            text_color=THEME['text']
        )
        self.search_entry.pack(side='left')
        self.search_entry.bind('<KeyRelease>', lambda e: self._on_search_key())

        # View Mode Switcher
        view_frame = ctk.CTkFrame(wrapper, fg_color='transparent')
        view_frame.pack(side='right', padx=(8, 4))

        self.view_mode_var = tk.StringVar(value='grid')

        self.btn_grid_view = ctk.CTkButton(
            view_frame,
            text="⊞ Grid",
            width=50,
            height=26,
            font=FONTS['small_b'],
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            text_color=text_btn_color,
            corner_radius=6,
            command=lambda: self.set_view_mode('grid')
        )
        self.btn_grid_view.pack(side='left', padx=(0, 2))

        self.btn_list_view = ctk.CTkButton(
            view_frame,
            text="☰ List",
            width=50,
            height=26,
            font=FONTS['small'],
            fg_color='transparent',
            hover_color=THEME['card_hover'],
            border_color=THEME['border'],
            border_width=1,
            text_color=THEME['text_dim'],
            corner_radius=6,
            command=lambda: self.set_view_mode('list')
        )
        self.btn_list_view.pack(side='left', padx=(0, 4))

        # Size dropdown for Grid
        self.grid_size_var = tk.StringVar(value="Medium")
        self.grid_size_menu = ctk.CTkOptionMenu(
            view_frame,
            variable=self.grid_size_var,
            values=["Small", "Medium", "Large"],
            font=FONTS['small'],
            fg_color=THEME['card_alt'],
            button_color=THEME['accent'],
            button_hover_color=THEME['accent_h'],
            text_color=text_btn_color,
            dropdown_fg_color=THEME['card'],
            width=76,
            height=26,
            command=lambda v: self._notify()
        )
        self.grid_size_menu.pack(side='left')

    def _get_accent_text_color(self) -> str:
        acc = THEME['accent']
        if acc in ('#f59e0b', '#fbbf24', '#10b981', '#34d399'):
            return 'black'
        return 'white'

    def reapply_theme(self):
        """Re-skin filter bar with newly chosen theme colors."""
        self.configure(fg_color=THEME['card'], border_color=THEME['border'])
        self._divider.configure(fg_color=THEME['border'])

        text_btn_color = self._get_accent_text_color()

        # Update Pills
        for key, btn in self.pills.items():
            if key == self._active_pill:
                btn.configure(
                    fg_color=THEME['accent'],
                    hover_color=THEME['accent_h'],
                    text_color=text_btn_color,
                    border_color=THEME['accent']
                )
            else:
                btn.configure(
                    fg_color=THEME['card_alt'],
                    hover_color=THEME['card_hover'],
                    text_color=THEME['text'],
                    border_color=THEME['border']
                )

        # Update Dropdowns & Buttons
        self.ext_menu.configure(
            fg_color=THEME['card_alt'],
            button_color=THEME['border'],
            button_hover_color=THEME['border_alt'],
            text_color=THEME['text'],
            dropdown_fg_color=THEME['card']
        )
        self.grid_size_menu.configure(
            fg_color=THEME['card_alt'],
            button_color=THEME['accent'],
            button_hover_color=THEME['accent_h'],
            text_color=text_btn_color,
            dropdown_fg_color=THEME['card']
        )
        self.search_entry.configure(
            fg_color=THEME['card_alt'],
            border_color=THEME['border'],
            text_color=THEME['text']
        )
        self.btn_reset.configure(
            hover_color=THEME['card_hover'],
            border_color=THEME['border'],
            text_color=THEME['text_dim']
        )

        # Update View Mode buttons
        if self.view_mode_var.get() == 'grid':
            self.btn_grid_view.configure(
                fg_color=THEME['accent'],
                hover_color=THEME['accent_h'],
                text_color=text_btn_color,
                border_width=0
            )
            self.btn_list_view.configure(
                fg_color='transparent',
                hover_color=THEME['card_hover'],
                text_color=THEME['text_dim'],
                border_color=THEME['border'],
                border_width=1
            )
        else:
            self.btn_list_view.configure(
                fg_color=THEME['accent'],
                hover_color=THEME['accent_h'],
                text_color=text_btn_color,
                border_width=0
            )
            self.btn_grid_view.configure(
                fg_color='transparent',
                hover_color=THEME['card_hover'],
                text_color=THEME['text_dim'],
                border_color=THEME['border'],
                border_width=1
            )

    def _on_pill_click(self, key: str):
        self._active_pill = key
        text_btn_color = self._get_accent_text_color()
        for pkey, btn in self.pills.items():
            if pkey == key:
                btn.configure(
                    fg_color=THEME['accent'],
                    hover_color=THEME['accent_h'],
                    text_color=text_btn_color,
                    border_color=THEME['accent']
                )
            else:
                btn.configure(
                    fg_color=THEME['card_alt'],
                    hover_color=THEME['card_hover'],
                    text_color=THEME['text'],
                    border_color=THEME['border']
                )
        self._notify()

    def set_status_filter_direct(self, status: FileStatus | None):
        """Called when user clicks interactive metric cards."""
        if status is None:
            for v in self.status_vars.values():
                v.set(True)
        else:
            for st, v in self.status_vars.items():
                v.set(st == status)
        self._notify()

    def set_view_mode(self, mode: str):
        self.view_mode_var.set(mode)
        text_btn_color = self._get_accent_text_color()
        if mode == 'grid':
            self.btn_grid_view.configure(fg_color=THEME['accent'], hover_color=THEME['accent_h'], text_color=text_btn_color, border_width=0)
            self.btn_list_view.configure(fg_color='transparent', hover_color=THEME['card_hover'], text_color=THEME['text_dim'], border_width=1)
            self.grid_size_menu.pack(side='left')
        else:
            self.btn_list_view.configure(fg_color=THEME['accent'], hover_color=THEME['accent_h'], text_color=text_btn_color, border_width=0)
            self.btn_grid_view.configure(fg_color='transparent', hover_color=THEME['card_hover'], text_color=THEME['text_dim'], border_width=1)
            self.grid_size_menu.pack_forget()
        self._notify()

    def set_available_extensions(self, extensions: list[str]):
        exts = ['All Extensions'] + sorted(list({e.lstrip('.').upper() for e in extensions if e}))
        self._available_exts = exts
        self.ext_var.set('All Extensions')
        if self.ext_menu:
            self.ext_menu.configure(values=exts)

    def get_filter_state(self) -> dict:
        return {
            'statuses':        {st for st, var in self.status_vars.items() if var.get()},
            'pill':            self._active_pill,
            'ext':             self.ext_var.get(),
            'search':          self.search_entry.get().strip().lower(),
            'view_mode':       self.view_mode_var.get(),
            'grid_size':       self.grid_size_var.get(),
        }

    def reset(self):
        for var in self.status_vars.values():
            var.set(True)
        self._on_pill_click('All')
        self.ext_var.set("All Extensions")
        self.search_entry.delete(0, 'end')
        self._notify()

    def _on_search_key(self):
        if self._debounce_timer is not None:
            try:
                self.after_cancel(self._debounce_timer)
            except Exception:
                pass
        self._debounce_timer = self.after(200, self._notify)

    def _notify(self):
        self._debounce_timer = None
        if self.on_filter_change:
            self.on_filter_change(self.get_filter_state())

    @staticmethod
    def apply_filters(files: list, state: dict, folder_filter: set) -> list:
        statuses   = state.get('statuses', set())
        pill       = state.get('pill', 'All')
        ext        = state.get('ext', 'All Extensions')
        search     = state.get('search', '')

        result = []
        for f in files:
            # Status Filter
            if f.status not in statuses:
                continue

            # Quick Filter Pills
            if pill == 'Video' and f.media_type != 'Video':
                continue
            elif pill == 'Audio' and f.media_type != 'Audio':
                continue
            elif pill == 'Image' and f.media_type != 'Image':
                continue
            elif pill == 'Duplicates' and not f.is_duplicate:
                continue
            elif pill == 'Proxies' and not f.is_proxy:
                continue

            # Extension Filter
            if ext != 'All Extensions' and f.ext_display != ext:
                continue

            # Folder Tree Filter
            if folder_filter:
                match = False
                for sel_f in folder_filter:
                    ff = f.folder.replace('\\', '/')
                    sf = sel_f.replace('\\', '/')
                    if ff == sf or ff.startswith(sf + '/') or (sf == '(Root)' and ff == '(Root)'):
                        match = True
                        break
                if not match:
                    continue

            # Text Search Filter
            if search and search not in f.name.lower() and search not in f.abs_path.lower():
                continue

            result.append(f)

        return result
