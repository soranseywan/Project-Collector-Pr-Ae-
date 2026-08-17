"""
preview_modal.py - High-resolution media preview and metadata inspector dialog.
"""

import os
import subprocess
from pathlib import Path
from PIL import Image
import customtkinter as ctk

from ui.theme import THEME, FONTS
from core.file_scanner import MediaFile, FileStatus
from core.thumbnail_generator import get_high_res_preview


class MediaPreviewModal(ctk.CTkToplevel):
    def __init__(self, master, media_file: MediaFile):
        super().__init__(master)
        self.media_file = media_file

        self.title(f"Preview — {media_file.name}")
        self.geometry("720x620")
        self.minsize(580, 480)
        self.configure(fg_color=THEME['bg'])

        self.transient(master)
        self.grab_set()

        self.bind('<Escape>', lambda e: self.destroy())

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        main_card = ctk.CTkFrame(
            self,
            fg_color=THEME['card'],
            corner_radius=12,
            border_width=1,
            border_color=THEME['border']
        )
        main_card.grid(row=0, column=0, padx=16, pady=16, sticky='nsew')
        main_card.grid_rowconfigure(1, weight=1)
        main_card.grid_columnconfigure(0, weight=1)

        # 1. Header
        header = ctk.CTkFrame(main_card, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=16, pady=(12, 6))
        header.grid_columnconfigure(0, weight=1)

        name_lbl = ctk.CTkLabel(
            header,
            text=media_file.name,
            font=FONTS['title'],
            text_color=THEME['text']
        )
        name_lbl.grid(row=0, column=0, sticky='w')

        # Status badge
        badge_color = media_file.status.badge_color
        badge_text = media_file.status.display_name
        st_lbl = ctk.CTkLabel(
            header,
            text=f"● {badge_text}",
            font=FONTS['badge'],
            text_color=badge_color,
            fg_color=THEME['card_alt'],
            corner_radius=4,
            padx=8,
            pady=4
        )
        st_lbl.grid(row=0, column=1, sticky='e')

        # 2. Preview Canvas / Image Box
        self.preview_box = ctk.CTkFrame(main_card, fg_color=THEME['bg'], corner_radius=8)
        self.preview_box.grid(row=1, column=0, sticky='nsew', padx=16, pady=8)
        self.preview_box.grid_rowconfigure(0, weight=1)
        self.preview_box.grid_columnconfigure(0, weight=1)

        self.img_lbl = ctk.CTkLabel(
            self.preview_box,
            text="Loading preview...",
            font=FONTS['body'],
            text_color=THEME['text_dim']
        )
        self.img_lbl.grid(row=0, column=0)

        # 3. Metadata Details Section
        details_frame = ctk.CTkFrame(main_card, fg_color=THEME['card_alt'], corner_radius=8)
        details_frame.grid(row=2, column=0, sticky='ew', padx=16, pady=(0, 10))
        details_frame.grid_columnconfigure(1, weight=1)

        # Format / Size / Dimensions
        self.dim_lbl = ctk.CTkLabel(
            details_frame,
            text=f"Type: {media_file.media_type} ({media_file.ext_display})  |  Size: {media_file.size_display}",
            font=FONTS['body_b'],
            text_color=THEME['text']
        )
        self.dim_lbl.grid(row=0, column=0, columnspan=2, sticky='w', padx=12, pady=(8, 2))

        # Projects using it
        proj_str = ", ".join(media_file.used_by_projects) if media_file.used_by_projects else "None (Unused)"
        proj_lbl = ctk.CTkLabel(
            details_frame,
            text=f"🎬 Used in Projects: {proj_str}",
            font=FONTS['body'],
            text_color=THEME['accent'] if media_file.used_by_projects else THEME['red']
        )
        proj_lbl.grid(row=1, column=0, columnspan=2, sticky='w', padx=12, pady=(0, 2))

        if media_file.is_duplicate:
            dup_notice = ctk.CTkLabel(
                details_frame,
                text=f"👥 Duplicate (>15 chars match): Primary source at {media_file.duplicate_of}",
                font=FONTS['small'],
                text_color='#c084fc'
            )
            dup_notice.grid(row=2, column=0, columnspan=2, sticky='w', padx=12, pady=(0, 2))

        # File Path
        path_lbl = ctk.CTkLabel(
            details_frame,
            text=f"📁 {media_file.abs_path}",
            font=FONTS['small'],
            text_color=THEME['text_dim'],
            wraplength=600,
            justify='left'
        )
        path_lbl.grid(row=3, column=0, columnspan=2, sticky='w', padx=12, pady=(0, 8))

        # 4. Action Buttons
        btn_bar = ctk.CTkFrame(main_card, fg_color='transparent')
        btn_bar.grid(row=3, column=0, sticky='ew', padx=16, pady=(0, 12))

        btn_open = ctk.CTkButton(
            btn_bar,
            text="▶ Open in Default App",
            font=FONTS['body'],
            height=32,
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            command=self._open_file
        )
        btn_open.pack(side='left', padx=(0, 8))

        btn_explorer = ctk.CTkButton(
            btn_bar,
            text="📂 Show in Explorer",
            font=FONTS['body'],
            height=32,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._show_in_explorer
        )
        btn_explorer.pack(side='left', padx=(0, 8))

        btn_close = ctk.CTkButton(
            btn_bar,
            text="Close",
            font=FONTS['body'],
            height=32,
            width=80,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self.destroy
        )
        btn_close.pack(side='right')

        # Load Preview
        self.after(50, self._load_preview)

    def _load_preview(self):
        pil_img, meta = get_high_res_preview(self.media_file.abs_path, max_size=(600, 360))
        if meta.get('dimensions') != 'Unknown':
            self.dim_lbl.configure(
                text=f"Type: {self.media_file.media_type} ({self.media_file.ext_display})  |  Size: {self.media_file.size_display}  |  {meta['dimensions']}"
            )

        if pil_img:
            try:
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self.img_lbl.configure(image=ctk_img, text='')
            except Exception:
                self.img_lbl.configure(text=f"[{self.media_file.media_type} Preview]")
        else:
            icon_text = "🎵 Audio File" if self.media_file.media_type == 'Audio' else f"🎬 {self.media_file.media_type} File"
            self.img_lbl.configure(text=f"{icon_text}\n(No visual thumbnail available)")

    def _open_file(self):
        if os.path.exists(self.media_file.abs_path):
            try:
                os.startfile(self.media_file.abs_path)
            except Exception as e:
                print(f"Error opening file: {e}")

    def _show_in_explorer(self):
        p = Path(self.media_file.abs_path)
        if p.exists():
            subprocess.run(['explorer', '/select,', str(p.resolve())])
        elif p.parent.exists():
            subprocess.run(['explorer', str(p.parent.resolve())])
