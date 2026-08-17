"""
file_scanner.py - Workspace scanner, multi-project media aggregator, and duplicate detector.

Features:
- Multi-project discovery (.prproj, .aep, .aepx).
- Direct folder placement for external files ({root_folder}/{media_type}/{filename}).
- Duplicate media detection with rule: Exact match + name > 15 chars.
- 4-Tier classification: External (Collect), Internal (Keep), Unused (Delete), Missing (Offline).
"""

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from core.prproj_parser import parse_prproj, MEDIA_EXTENSIONS, _norm, _basename
from core.aep_parser import parse_aep


class FileStatus(Enum):
    EXTERNAL_USED   = 'external_used'    # Outside root, referenced by >=1 project -> Collect
    INTERNAL_USED   = 'internal_used'    # Inside root, referenced by >=1 project -> Keep
    INTERNAL_UNUSED = 'internal_unused'  # Inside root, not referenced -> Delete
    MISSING         = 'missing'          # Referenced by project, not found on disk

    @property
    def display_name(self) -> str:
        names = {
            FileStatus.EXTERNAL_USED:   'External (To Collect)',
            FileStatus.INTERNAL_USED:   'Used in Project (Keep)',
            FileStatus.INTERNAL_UNUSED: 'Unused in Folder (To Delete)',
            FileStatus.MISSING:         'Missing / Offline',
        }
        return names.get(self, self.value)

    @property
    def badge_color(self) -> str:
        colors = {
            FileStatus.EXTERNAL_USED:   '#38bdf8',  # Sky blue
            FileStatus.INTERNAL_USED:   '#22c55e',  # Green
            FileStatus.INTERNAL_UNUSED: '#ef4444',  # Red
            FileStatus.MISSING:         '#f59e0b',  # Amber
        }
        return colors.get(self, '#94a3b8')


@dataclass
class ProjectInfo:
    """Represents a discovered Premiere or After Effects project."""
    path: str
    name: str
    app_type: str  # 'pr' | 'ae'
    referenced_paths: set = field(default_factory=set)
    referenced_names: set = field(default_factory=set)
    is_enabled: bool = True
    errors: list = field(default_factory=list)

    @property
    def display_type(self) -> str:
        return 'Premiere Pro' if self.app_type == 'pr' else 'After Effects'

    @property
    def type_badge_color(self) -> str:
        return '#ea580c' if self.app_type == 'pr' else '#818cf8'


@dataclass
class MediaFile:
    """Represents an individual media file with metadata and status."""
    abs_path: str
    rel_path: str
    name: str
    folder: str
    extension: str
    size_bytes: int
    status: FileStatus
    used_by_projects: list = field(default_factory=list)  # Project names
    target_collect_rel_path: str = ""                     # For external files (e.g. Video/clip.mp4)
    is_selected: bool = True                              # Selection state
    is_duplicate: bool = False                            # True if duplicate of another file (>15 chars)
    duplicate_of: str = ""                                # Path of the primary file it duplicates
    is_folder_ignored: bool = False                       # True if folder was marked as Protected/Ignored in UI

    @property
    def size_display(self) -> str:
        return _bytes_display(self.size_bytes)

    @property
    def ext_display(self) -> str:
        return self.extension.lstrip('.').upper()

    @property
    def media_type(self) -> str:
        ext = self.extension.lower()
        VIDEO = {'.mp4', '.mov', '.avi', '.mkv', '.mxf', '.wmv', '.flv',
                 '.webm', '.mpg', '.mpeg', '.m4v', '.ts', '.mts', '.m2ts',
                 '.r3d', '.braw', '.prores', '.3gp', '.dv', '.dnxhd', '.dnxhr'}
        AUDIO = {'.wav', '.mp3', '.aac', '.flac', '.ogg', '.aiff', '.aif',
                 '.m4a', '.wma', '.ac3', '.opus', '.mid', '.midi'}
        IMAGE = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif',
                 '.webp', '.psd', '.psb', '.ai', '.eps', '.exr', '.dpx',
                 '.tga', '.cr2', '.cr3', '.nef', '.orf', '.rw2', '.raf', '.svg'}
        if ext in VIDEO: return 'Video'
        if ext in AUDIO: return 'Audio'
        if ext in IMAGE: return 'Image'
        return 'Other'

    @property
    def is_proxy(self) -> bool:
        n = self.name.lower()
        f = self.folder.lower()
        return '_proxy' in n or '-proxy' in n or '.proxy' in n or 'proxy' in f or 'proxies' in f


@dataclass
class ScanSummary:
    """Complete summary of the scanned workspace."""
    root_folder: str
    discovered_projects: list = field(default_factory=list)  # list[ProjectInfo]
    external_files: list = field(default_factory=list)       # list[MediaFile]
    internal_used_files: list = field(default_factory=list)  # list[MediaFile]
    internal_unused_files: list = field(default_factory=list)# list[MediaFile]
    missing_files: list = field(default_factory=list)        # list[MediaFile]
    duplicate_files: list = field(default_factory=list)      # list[MediaFile] (detected duplicates)
    ignored_folders: set = field(default_factory=set)        # Protected/Ignored folder paths
    cached_disk_files: list = field(default_factory=list)    # Fast in-memory disk cache for instant re-evaluations
    total_collect_bytes: int = 0
    total_unused_bytes: int = 0
    total_used_bytes: int = 0
    total_duplicate_bytes: int = 0

    @property
    def stats(self) -> dict:
        return {
            'projects_count': len(self.discovered_projects),
            'external_count': len(self.external_files),
            'external_size': _bytes_display(self.total_collect_bytes),
            'used_count': len(self.internal_used_files),
            'used_size': _bytes_display(self.total_used_bytes),
            'unused_count': len(self.internal_unused_files),
            'unused_size': _bytes_display(self.total_unused_bytes),
            'missing_count': len(self.missing_files),
            'duplicate_count': len(self.duplicate_files),
            'duplicate_size': _bytes_display(self.total_duplicate_bytes),
        }


EXCLUDE_DIRS = {
    'node_modules', '.git', '.svn', '.vs', '.idea', '__pycache__',
    'Adobe Premiere Pro Auto-Save', 'Adobe Premiere Pro Preview Files',
    'Adobe Premiere Pro Captured Video', 'Adobe Premiere Pro Captured Audio',
    'Media Cache Files', 'Media Cache', 'Peak Files', '$RECYCLE.BIN',
    'System Volume Information'
}


def discover_projects(root_folder: str) -> list[ProjectInfo]:
    """Find all .prproj, .aep, .aepx project files in the root folder."""
    projects = []
    root = Path(root_folder)
    if not root.exists():
        return projects

    for dirpath, dirnames, filenames in os.walk(root_folder):
        dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in EXCLUDE_DIRS]
        for fname in sorted(filenames, key=str.lower):
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            if ext == '.prproj':
                projects.append(ProjectInfo(
                    path=str(fpath.resolve()),
                    name=fname,
                    app_type='pr',
                ))
            elif ext in ('.aep', '.aepx'):
                projects.append(ProjectInfo(
                    path=str(fpath.resolve()),
                    name=fname,
                    app_type='ae',
                ))
    return projects


def parse_all_projects(projects: list[ProjectInfo]) -> list[ProjectInfo]:
    """Parse each enabled project and store referenced paths."""
    for proj in projects:
        if not proj.is_enabled:
            continue
        if proj.app_type == 'pr':
            res = parse_prproj(proj.path)
            proj.referenced_paths = res['bin_paths'] | res['sequence_paths']
            proj.referenced_names = res['bin_names'] | res['sequence_names']
            proj.errors = res['errors']
        else: # 'ae'
            res = parse_aep(proj.path)
            proj.referenced_paths = res['referenced_paths']
            proj.referenced_names = res['referenced_names']
            proj.errors = res['errors']
    return projects


def scan_workspace(
    root_folder: str,
    projects: list[ProjectInfo] = None,
    min_dup_len: int = 15,
    ignored_folders: set[str] = None,
    cached_disk_files: list = None
) -> ScanSummary:
    """
    Perform a complete multi-project scan and comparison against the root folder.
    Places external files directly into root_folder / {media_type} / {filename}.
    Detects duplicates where filename length > min_dup_len (15 chars).
    Protects any folder in ignored_folders from deletion.
    Uses cached_disk_files when available for instant 0.002s re-evaluations.
    """
    root = Path(root_folder).resolve()
    summary = ScanSummary(root_folder=str(root))
    ignored_folders = ignored_folders or set()
    summary.ignored_folders = set(ignored_folders)

    if projects is None:
        projects = discover_projects(str(root))
        parse_all_projects(projects)
    else:
        unparsed = [p for p in projects if p.is_enabled and not p.referenced_paths and not p.referenced_names]
        if unparsed:
            parse_all_projects(unparsed)
    summary.discovered_projects = projects

    path_to_projects: dict[str, set] = {}
    name_to_projects: dict[str, set] = {}
    all_external_candidate_paths: dict[str, set] = {}

    root_norm = _norm(str(root)).rstrip('/') + '/'

    for proj in projects:
        if not proj.is_enabled:
            continue
        pname = proj.name
        for p in proj.referenced_paths:
            path_to_projects.setdefault(p, set()).add(pname)
            if not p.startswith(root_norm):
                all_external_candidate_paths.setdefault(p, set()).add(pname)

        for n in proj.referenced_names:
            name_to_projects.setdefault(n, set()).add(pname)

    internal_found_paths: set[str] = set()
    internal_found_names: set[str] = set()

    # 1. Collect / reuse disk files
    disk_file_tuples = []
    if cached_disk_files is not None:
        disk_file_tuples = cached_disk_files
        summary.cached_disk_files = cached_disk_files
    else:
        for dirpath, dirnames, filenames in os.walk(str(root)):
            dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in EXCLUDE_DIRS]
            for fname in sorted(filenames, key=str.lower):
                fpath = Path(dirpath) / fname
                ext = fpath.suffix.lower()

                if ext == '.prproj' or ext not in MEDIA_EXTENSIONS:
                    continue

                try:
                    size = fpath.stat().st_size
                except OSError:
                    size = 0

                try:
                    rel = fpath.relative_to(root)
                except ValueError:
                    rel = fpath

                folder_rel = str(rel.parent).replace('\\', '/')
                if folder_rel in ('.', ''):
                    folder_rel = '(Root)'

                norm_abs = _norm(str(fpath))
                norm_name = fname.lower()

                item_tuple = (str(fpath), str(rel).replace('\\', '/'), fname, folder_rel, ext, size, norm_abs, norm_name)
                disk_file_tuples.append(item_tuple)
        summary.cached_disk_files = disk_file_tuples

    # 2. Fast classify internal files
    for abs_p, rel_p, fname, folder_rel, ext, size, norm_abs, norm_name in disk_file_tuples:
        internal_found_paths.add(norm_abs)
        internal_found_names.add(norm_name)

        used_projects = set()
        if norm_abs in path_to_projects:
            used_projects |= path_to_projects[norm_abs]
        elif norm_name in name_to_projects:
            used_projects |= name_to_projects[norm_name]

        # Protect any project files (.aep, .aepx) in folder from being marked as unused
        if ext in ('.aep', '.aepx') or any(_norm(p.path) == norm_abs for p in projects if p.is_enabled):
            used_projects.add("AE Project File (Protected)")

        # Check if this file is in an Ignored / Protected folder
        folder_is_protected = False
        for ig in ignored_folders:
            ig_norm = ig.replace('\\', '/')
            if folder_rel == ig_norm or folder_rel.startswith(ig_norm + '/') or (ig_norm == '(Root)' and folder_rel == '(Root)'):
                folder_is_protected = True
                break

        if used_projects or folder_is_protected:
            status = FileStatus.INTERNAL_USED
            mf = MediaFile(
                abs_path=abs_p,
                rel_path=rel_p,
                name=fname,
                folder=folder_rel,
                extension=ext,
                size_bytes=size,
                status=status,
                used_by_projects=sorted(list(used_projects)),
                is_selected=False,
                is_folder_ignored=folder_is_protected,
            )
            summary.internal_used_files.append(mf)
            summary.total_used_bytes += size
        else:
            status = FileStatus.INTERNAL_UNUSED
            mf = MediaFile(
                abs_path=abs_p,
                rel_path=rel_p,
                name=fname,
                folder=folder_rel,
                extension=ext,
                size_bytes=size,
                status=status,
                used_by_projects=[],
                is_selected=True,
                is_folder_ignored=False,
            )
            summary.internal_unused_files.append(mf)
            summary.total_unused_bytes += size

    # 2. Process External Files (outside root_folder)
    seen_external_basenames: dict[str, MediaFile] = {}

    for ext_path, projs in all_external_candidate_paths.items():
        bname = _basename(ext_path)

        # Check if already present internally
        if bname in internal_found_names:
            continue

        ext_p = Path(ext_path)
        if ext_p.exists() and ext_p.is_file():
            try:
                size = ext_p.stat().st_size
            except OSError:
                size = 0

            ext_suffix = ext_p.suffix.lower()
            mf_temp = MediaFile(
                abs_path=str(ext_p),
                rel_path=ext_p.name,
                name=ext_p.name,
                folder=str(ext_p.parent),
                extension=ext_suffix,
                size_bytes=size,
                status=FileStatus.EXTERNAL_USED,
                used_by_projects=sorted(list(projs)),
                is_selected=True,
            )

            # Direct placement: {media_type}/{filename} inside root folder (no Collected_Files wrapper)
            media_group = mf_temp.media_type
            mf_temp.target_collect_rel_path = f"{media_group}/{ext_p.name}"

            # Check if this external file name was already seen from another external source path
            if bname in seen_external_basenames:
                # Duplicate external source!
                primary = seen_external_basenames[bname]
                if len(ext_p.stem) >= min_dup_len:
                    mf_temp.is_duplicate = True
                    mf_temp.duplicate_of = primary.abs_path
                    mf_temp.is_selected = False  # Don't duplicate copy by default
                    summary.duplicate_files.append(mf_temp)
                    summary.total_duplicate_bytes += size
            else:
                seen_external_basenames[bname] = mf_temp

            summary.external_files.append(mf_temp)
            summary.total_collect_bytes += size
        else:
            mf_missing = MediaFile(
                abs_path=ext_path,
                rel_path=ext_p.name,
                name=ext_p.name,
                folder=str(ext_p.parent),
                extension=ext_p.suffix.lower(),
                size_bytes=0,
                status=FileStatus.MISSING,
                used_by_projects=sorted(list(projs)),
                is_selected=False,
            )
            summary.missing_files.append(mf_missing)

    # 3. Detect duplicate files across internal files (>15 chars exact name)
    _detect_internal_duplicates(summary, min_dup_len)

    return summary


def _detect_internal_duplicates(summary: ScanSummary, min_dup_len: int = 15):
    """
    Detects duplicated media files that have exact same name and stem length >= min_dup_len.
    """
    all_files = summary.internal_used_files + summary.internal_unused_files
    name_groups: dict[str, list[MediaFile]] = {}

    for f in all_files:
        name_groups.setdefault(f.name.lower(), []).append(f)

    for name_lower, group in name_groups.items():
        if len(group) > 1 and len(Path(group[0].name).stem) >= min_dup_len:
            # Primary instance: prefer one used in project or larger size
            group.sort(key=lambda x: (x.status == FileStatus.INTERNAL_USED, x.size_bytes), reverse=True)
            primary = group[0]
            for dup in group[1:]:
                dup.is_duplicate = True
                dup.duplicate_of = primary.abs_path
                if dup not in summary.duplicate_files:
                    summary.duplicate_files.append(dup)
                    summary.total_duplicate_bytes += dup.size_bytes


def get_folder_tree(files: list[MediaFile], ignored_folders: set[str] = None) -> dict:
    """
    Build a hierarchical flat dict of folder statistics for the sidebar.
    Returns: { folder_path: { 'label', 'total', 'deletable', 'collect', 'path', 'is_protected' } }
    """
    ignored_folders = ignored_folders or set()
    tree: dict = {}

    for f in files:
        folder = f.folder
        parts = folder.replace('\\', '/').split('/')
        cumulative = ''
        for part in parts:
            cumulative = (cumulative + '/' + part).lstrip('/')
            if cumulative not in tree:
                tree[cumulative] = {
                    'label': part,
                    'total': 0,
                    'deletable': 0,
                    'collect': 0,
                    'path': cumulative,
                    'is_protected': (cumulative in ignored_folders or any(cumulative.startswith(ig + '/') for ig in ignored_folders)),
                }
            tree[cumulative]['total'] += 1
            if f.status == FileStatus.INTERNAL_UNUSED and not f.is_folder_ignored:
                tree[cumulative]['deletable'] += 1
            elif f.status == FileStatus.EXTERNAL_USED:
                tree[cumulative]['collect'] += 1

    return tree


def _bytes_display(b: int) -> str:
    if b >= 1024 ** 3:
        return f"{b / 1024**3:.2f} GB"
    elif b >= 1024 ** 2:
        return f"{b / 1024**2:.1f} MB"
    elif b >= 1024:
        return f"{b / 1024:.1f} KB"
    return f"{b} B"
