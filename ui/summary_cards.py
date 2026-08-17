"""
summary_cards.py - Interactive Metric Cards with 1-Click Instant Status Filtering & Live Re-Skin.
"""

import customtkinter as ctk
from typing import Callable
from ui.theme import THEME, FONTS
from core.file_scanner import FileStatus


class SummaryCardsPanel(ctk.CTkFrame):
    def __init__(self, master, on_card_click: Callable[[FileStatus | None], None] = None, **kwargs):
        super().__init__(master, fg_color='transparent', **kwargs)
        self.on_card_click = on_card_click
        self.active_status: FileStatus | None = None

        self.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform='card')
        self._cards: dict[FileStatus, dict] = {}

        self._build_cards()

    def _build_cards(self):
        defs = [
            (
                FileStatus.EXTERNAL_USED,
                "📥 External to Collect",
                THEME['gold'],
                THEME['gold_bg'],
                "Files outside project folder to be copied/moved in"
            ),
            (
                FileStatus.INTERNAL_USED,
                "🔒 Protected in Project",
                THEME['green'],
                THEME['green_bg'],
                "Files referenced by >=1 project (Safe & Untouched)"
            ),
            (
                FileStatus.INTERNAL_UNUSED,
                "🗑 Unused in Folder",
                THEME['red'],
                THEME['red_bg'],
                "Files inside folder not used by any project"
            ),
            (
                FileStatus.MISSING,
                "⚠️ Missing / Offline",
                THEME['amber'],
                THEME['amber_bg'],
                "Referenced by project but missing on disk"
            ),
        ]

        for col, (status, title, accent_color, bg_tint, tooltip) in enumerate(defs):
            card = ctk.CTkFrame(
                self,
                fg_color=THEME['card'],
                corner_radius=10,
                border_width=1,
                border_color=THEME['border'],
                cursor='hand2'
            )
            card.grid(row=0, column=col, sticky='nsew', padx=4, pady=2)

            top_row = ctk.CTkFrame(card, fg_color='transparent')
            top_row.pack(fill='x', padx=10, pady=(8, 2))

            # Title label
            title_lbl = ctk.CTkLabel(
                top_row,
                text=title,
                font=FONTS['small_b'],
                text_color=accent_color,
                anchor='w',
                cursor='hand2'
            )
            title_lbl.pack(side='left')

            # Filter hint badge
            hint_lbl = ctk.CTkLabel(
                top_row,
                text="Click to Filter",
                font=('Segoe UI', 8),
                text_color=THEME['text_muted'],
                cursor='hand2'
            )
            hint_lbl.pack(side='right')

            # Metric Numbers Row
            stat_row = ctk.CTkFrame(card, fg_color='transparent')
            stat_row.pack(fill='x', padx=10, pady=(2, 6))

            num_lbl = ctk.CTkLabel(
                stat_row,
                text="0",
                font=FONTS['stat_num'],
                text_color=THEME['text'],
                anchor='w',
                cursor='hand2'
            )
            num_lbl.pack(side='left')

            size_lbl = ctk.CTkLabel(
                stat_row,
                text="0 B",
                font=FONTS['small'],
                text_color=THEME['text_dim'],
                anchor='e',
                cursor='hand2'
            )
            size_lbl.pack(side='right')

            # Click & Hover bindings on all elements of the card
            for w in (card, top_row, title_lbl, hint_lbl, stat_row, num_lbl, size_lbl):
                w.bind('<Button-1>', lambda e, st=status: self._toggle_card_filter(st))
                w.bind('<Enter>', lambda e, c=card, st=status: self._on_enter(c, st))
                w.bind('<Leave>', lambda e, c=card, st=status: self._on_leave(c, st))

            self._cards[status] = {
                'frame': card,
                'title_lbl': title_lbl,
                'num_lbl': num_lbl,
                'size_lbl': size_lbl,
                'hint_lbl': hint_lbl,
                'accent': accent_color,
            }

    def _toggle_card_filter(self, status: FileStatus):
        if self.active_status == status:
            self.active_status = None
        else:
            self.active_status = status

        self._update_visual_states()

        if self.on_card_click:
            self.on_card_click(self.active_status)

    def set_active_status(self, status: FileStatus | None):
        self.active_status = status
        self._update_visual_states()

    def _update_visual_states(self):
        for st, widgets in self._cards.items():
            card = widgets['frame']
            hint = widgets['hint_lbl']
            if self.active_status == st:
                card.configure(
                    border_color=THEME['accent'],
                    border_width=2,
                    fg_color=THEME['card_hover']
                )
                hint.configure(text="● Active Filter", text_color=THEME['accent'])
            else:
                card.configure(
                    border_color=THEME['border'],
                    border_width=1,
                    fg_color=THEME['card']
                )
                hint.configure(text="Click to Filter", text_color=THEME['text_muted'])

    def _on_enter(self, card, st: FileStatus):
        if self.active_status != st:
            card.configure(border_color=THEME['border_alt'], fg_color=THEME['card_hover'])

    def _on_leave(self, card, st: FileStatus):
        if self.active_status != st:
            card.configure(border_color=THEME['border'], fg_color=THEME['card'])

    def reapply_theme(self):
        """Re-skin all cards with newly selected theme colors."""
        defs = {
            FileStatus.EXTERNAL_USED:   THEME['gold'],
            FileStatus.INTERNAL_USED:   THEME['green'],
            FileStatus.INTERNAL_UNUSED: THEME['red'],
            FileStatus.MISSING:         THEME['amber'],
        }
        for st, accent in defs.items():
            if st in self._cards:
                c = self._cards[st]
                c['accent'] = accent
                c['title_lbl'].configure(text_color=accent)
                c['num_lbl'].configure(text_color=THEME['text'])
                c['size_lbl'].configure(text_color=THEME['text_dim'])
                c['frame'].configure(fg_color=THEME['card'], border_color=THEME['border'])
        self._update_visual_states()

    def update_all(self, stats: dict):
        c_ext = self._cards[FileStatus.EXTERNAL_USED]
        c_ext['num_lbl'].configure(text=f"{stats.get('external_count', 0):,}")
        c_ext['size_lbl'].configure(text=stats.get('external_size', '0 B'))

        c_used = self._cards[FileStatus.INTERNAL_USED]
        c_used['num_lbl'].configure(text=f"{stats.get('used_count', 0):,}")
        c_used['size_lbl'].configure(text=stats.get('used_size', '0 B'))

        c_unused = self._cards[FileStatus.INTERNAL_UNUSED]
        c_unused['num_lbl'].configure(text=f"{stats.get('unused_count', 0):,}")
        c_unused['size_lbl'].configure(text=stats.get('unused_size', '0 B'))

        c_missing = self._cards[FileStatus.MISSING]
        c_missing['num_lbl'].configure(text=f"{stats.get('missing_count', 0):,}")
        c_missing['size_lbl'].configure(text="Offline")
