"""
progress_modal.py - Modal dialog with live progress bar, file counters, and cancel support.
"""

import threading
import customtkinter as ctk
from ui.theme import THEME, FONTS


class ProgressModal(ctk.CTkToplevel):
    def __init__(self, master, title: str = "Processing Files...", cancel_event: threading.Event = None):
        super().__init__(master)
        self.cancel_event = cancel_event

        self.title(title)
        self.geometry("520x240")
        self.resizable(False, False)
        self.configure(fg_color=THEME['card'])

        # Center over parent
        self.transient(master)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)

        # Title / Action Label
        self.title_lbl = ctk.CTkLabel(
            self,
            text=title,
            font=FONTS['title'],
            text_color=THEME['text']
        )
        self.title_lbl.grid(row=0, column=0, padx=20, pady=(20, 8), sticky='w')

        # Status / Filename Label
        self.status_lbl = ctk.CTkLabel(
            self,
            text="Preparing operation...",
            font=FONTS['body'],
            text_color=THEME['text_dim'],
            wraplength=480,
            justify='left'
        )
        self.status_lbl.grid(row=1, column=0, padx=20, pady=(0, 12), sticky='w')

        # Progress Bar
        self.progress_bar = ctk.CTkProgressBar(
            self,
            width=480,
            height=14,
            fg_color=THEME['card_alt'],
            progress_color=THEME['accent'],
            corner_radius=4
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=2, column=0, padx=20, pady=(0, 10))

        # Counter and Percentage
        counter_frame = ctk.CTkFrame(self, fg_color='transparent')
        counter_frame.grid(row=3, column=0, padx=20, pady=(0, 15), sticky='ew')
        counter_frame.grid_columnconfigure(1, weight=1)

        self.count_lbl = ctk.CTkLabel(
            counter_frame,
            text="0 / 0 files",
            font=FONTS['small'],
            text_color=THEME['text_muted']
        )
        self.count_lbl.grid(row=0, column=0, sticky='w')

        self.pct_lbl = ctk.CTkLabel(
            counter_frame,
            text="0%",
            font=FONTS['body_b'],
            text_color=THEME['accent']
        )
        self.pct_lbl.grid(row=0, column=1, sticky='e')

        # Cancel Button
        self.btn_cancel = ctk.CTkButton(
            self,
            text="Cancel",
            font=FONTS['body'],
            fg_color=THEME['border'],
            hover_color=THEME['red'],
            height=32,
            width=100,
            command=self._cancel
        )
        self.btn_cancel.grid(row=4, column=0, pady=(0, 16))

        # Center on screen
        self.update_idletasks()
        try:
            x = master.winfo_x() + (master.winfo_width() // 2) - (520 // 2)
            y = master.winfo_y() + (master.winfo_height() // 2) - (240 // 2)
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass

    def update_progress(self, current: int, total: int, filename: str, frac: float, error: str = None):
        self.progress_bar.set(frac)
        pct = int(frac * 100)
        self.pct_lbl.configure(text=f"{pct}%")
        self.count_lbl.configure(text=f"{current} / {total} files")

        if error:
            self.status_lbl.configure(text=f"⚠️ {error}", text_color=THEME['amber'])
        else:
            self.status_lbl.configure(text=f"Processing: {filename}", text_color=THEME['text_dim'])

    def _cancel(self):
        if self.cancel_event:
            self.cancel_event.set()
        self.btn_cancel.configure(text="Cancelling...", state='disabled')
