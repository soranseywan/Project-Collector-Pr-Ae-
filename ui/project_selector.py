"""
project_selector.py - Panel displaying discovered Premiere & After Effects projects.
"""

import customtkinter as ctk
from pathlib import Path
from ui.theme import THEME, FONTS
from core.file_scanner import ProjectInfo


class ProjectRow(ctk.CTkFrame):
    def __init__(self, master, project: ProjectInfo, on_toggle=None, **kwargs):
        super().__init__(
            master,
            fg_color=THEME['card_alt'],
            corner_radius=6,
            border_width=1,
            border_color=THEME['border'],
            **kwargs
        )
        self.project = project
        self.on_toggle = on_toggle

        self.grid_columnconfigure(2, weight=1)

        # 1. Checkbox
        self.var = ctk.BooleanVar(value=project.is_enabled)
        self.chk = ctk.CTkCheckBox(
            self,
            text="",
            variable=self.var,
            width=20,
            height=20,
            corner_radius=4,
            fg_color=THEME['accent'],
            hover_color=THEME['accent_h'],
            command=self._handle_toggle
        )
        self.chk.grid(row=0, column=0, padx=(10, 6), pady=6)

        # 2. App Badge (Pr / Ae)
        badge_bg = THEME['pr_bg'] if project.app_type == 'pr' else THEME['ae_bg']
        badge_fg = THEME['pr_color'] if project.app_type == 'pr' else THEME['ae_color']
        badge_text = "Pr" if project.app_type == 'pr' else "Ae"

        self.badge = ctk.CTkLabel(
            self,
            text=badge_text,
            font=FONTS['badge'],
            text_color=badge_fg,
            fg_color=badge_bg,
            corner_radius=4,
            width=26,
            height=20
        )
        self.badge.grid(row=0, column=1, padx=(0, 8), pady=6)

        # 3. Project Name & Path
        info_frame = ctk.CTkFrame(self, fg_color='transparent')
        info_frame.grid(row=0, column=2, sticky='w', padx=(0, 10), pady=6)

        self.name_lbl = ctk.CTkLabel(
            info_frame,
            text=project.name,
            font=FONTS['body_b'],
            text_color=THEME['text']
        )
        self.name_lbl.pack(side='left', padx=(0, 8))

        # Relative path hint
        parent_dir = Path(project.path).parent.name
        self.path_lbl = ctk.CTkLabel(
            info_frame,
            text=f"📁 {parent_dir}",
            font=FONTS['small'],
            text_color=THEME['text_muted']
        )
        self.path_lbl.pack(side='left')

        # 4. Media Count Badge
        ref_count = len(project.referenced_names)
        self.count_lbl = ctk.CTkLabel(
            self,
            text=f"{ref_count} media",
            font=FONTS['small'],
            text_color=THEME['text_dim'],
            fg_color=THEME['card'],
            corner_radius=4,
            padx=6,
            pady=2
        )
        self.count_lbl.grid(row=0, column=3, padx=(0, 10), pady=6)

    def _handle_toggle(self):
        self.project.is_enabled = self.var.get()
        if self.on_toggle:
            self.on_toggle(self.project)


class ProjectSelectorPanel(ctk.CTkFrame):
    """Container listing all detected projects with toggle controls."""
    def __init__(self, master, on_projects_changed=None, **kwargs):
        super().__init__(
            master,
            fg_color=THEME['card'],
            corner_radius=10,
            border_width=1,
            border_color=THEME['border'],
            **kwargs
        )
        self.on_projects_changed = on_projects_changed
        self.projects: list[ProjectInfo] = []

        self.grid_columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 6))
        header.grid_columnconfigure(1, weight=1)

        self.title_lbl = ctk.CTkLabel(
            header,
            text="🎬 Detected Projects (Premiere & After Effects)",
            font=FONTS['subtitle'],
            text_color=THEME['text']
        )
        self.title_lbl.grid(row=0, column=0, sticky='w')

        # Quick Actions
        btn_frame = ctk.CTkFrame(header, fg_color='transparent')
        btn_frame.grid(row=0, column=2, sticky='e')

        self.btn_select_all = ctk.CTkButton(
            btn_frame,
            text="Select All",
            font=FONTS['small'],
            width=70,
            height=24,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._select_all
        )
        self.btn_select_all.pack(side='left', padx=3)

        self.btn_deselect_all = ctk.CTkButton(
            btn_frame,
            text="Deselect All",
            font=FONTS['small'],
            width=70,
            height=24,
            fg_color=THEME['border'],
            hover_color=THEME['border_alt'],
            command=self._deselect_all
        )
        self.btn_deselect_all.pack(side='left', padx=3)

        # Scrollable List of Projects
        self.scroll_list = ctk.CTkScrollableFrame(
            self,
            fg_color='transparent',
            height=110,
            corner_radius=6
        )
        self.scroll_list.grid(row=1, column=0, sticky='nsew', padx=10, pady=(0, 8))
        self.scroll_list.grid_columnconfigure(0, weight=1)

        self.rows: list[ProjectRow] = []

    def set_projects(self, projects: list[ProjectInfo]):
        self.projects = projects
        # Clear existing rows
        for row in self.rows:
            row.destroy()
        self.rows.clear()

        if not projects:
            empty_lbl = ctk.CTkLabel(
                self.scroll_list,
                text="No .prproj or .aep project files found in selected folder.",
                font=FONTS['body'],
                text_color=THEME['text_muted']
            )
            empty_lbl.grid(row=0, column=0, pady=16)
            return

        for i, proj in enumerate(projects):
            row = ProjectRow(
                self.scroll_list,
                project=proj,
                on_toggle=self._handle_row_toggle
            )
            row.grid(row=i, column=0, sticky='ew', pady=3)
            self.rows.append(row)

    def _handle_row_toggle(self, _):
        if self.on_projects_changed:
            self.on_projects_changed(self.projects)

    def _select_all(self):
        for row in self.rows:
            row.var.set(True)
            row.project.is_enabled = True
        if self.on_projects_changed:
            self.on_projects_changed(self.projects)

    def _deselect_all(self):
        for row in self.rows:
            row.var.set(False)
            row.project.is_enabled = False
        if self.on_projects_changed:
            self.on_projects_changed(self.projects)
