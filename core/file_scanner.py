"""
file_scanner.py - Multi-project asset scanner and comparator for Premiere Pro & After Effects.
Based on ShotRemove sequence/timeline classification engine.

Features:
- Independent parsing pipelines for Premiere Pro (.prproj) and After Effects (.aep / .aepx).
- Sequence Timeline vs Bin-only unreferenced footage classification.
- Accurately classifies all unreferenced media on disk as INTERNAL_UNUSED (deletable).
- Directly organizes external files into root_folder / {media_type} / {filename}.
- Duplicate detection for identical files with stem length > 15 characters.
- In-memory disk cache for instant 0.002s UI re-evaluations.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from core.prproj_parser import (
    parse_prproj,
    MEDIA_EXTENSIONS,
    _norm,
    _basename,
)
from core.aep_parser import parse_aep


@dataclass
class ProjectInfo:
    path: str
    name: str
    app_type: str  # 'pr' or 'ae'
    is_enabled: bool = True
    referenced_paths: set = field(default_factory=set)   # All media paths in project
    referenced_names: set = field(default_factory=set)   # All media basenames in project
    sequence_paths: set = field(default_factory=set)     # Media paths used on sequence timeline
    sequence_names: set = field(default_factory=set)     # Media basenames used on sequence timeline
    errors: list = field(default_factory=list)


class FileStatus:
    class _Status:
        def __init__(self, value, display_name, badge_color):
            self.value = value
            self.display_name = display_name
            self.badge_color = badge_color

        def __eq__(self, other):
            if isinstance(other, FileStatus._Status):
                return self.value == other.value
            return self.value == other

        def __hash__(self):
            return hash(self.value)

        def __repr__(self):
            return f"FileStatus.{self.value}"

    EXTERNAL_USED   = _Status("EXTERNAL_USED",   "External to Collect", "#f59e0b")
    INTERNAL_USED   = _Status("INTERNAL_USED",   "Protected in Project", "#10b981")
    INTERNAL_UNUSED = _Status("INTERNAL_UNUSED", "Unused in Folder",     "#f87171")
    MISSING         = _Status("MISSING",         "Missing / Offline",   "#fbbf24")


@dataclass
class MediaFile:
    abs_path: str
    rel_path: str
    name: str
    folder: str
    extension: str
    size_bytes: int
    status: FileStatus._Status
    used_by_projects: list[str] = field(default_factory=list)
    target_collect_rel_path: str = ""
    is_selected: bool = False
    is_proxy: bool = False
    is_duplicate: bool = False
    duplicate_of: str = ""
    is_folder_ignored: bool = False

    def __post_init__(self):
        # Auto-detect proxy status from filename, folder, or relative path
        if not self.is_proxy:
            n = self.name.lower()
            f = self.folder.lower()
            r = self.rel_path.lower()
            if any(p in n for p in ('_proxy', '-proxy', '.proxy', 'proxy_', '_prx', 'proxies')) or \
               any(p in f for p in ('proxy', 'proxies', 'prx')) or \
               any(p in r for p in ('/proxy/', '\\proxy\\', '/proxies/', '\\proxies\\')) or \
               'proxy' in n:
                self.is_proxy = True

    @property
    def type_display(self) -> str:
        """Friendly type display, showing '⚡ Proxy' if proxy file."""
        if self.is_proxy:
            return "⚡ Proxy"
        return self.media_type

    @property
    def size_display(self) -> str:
        return _bytes_display(self.size_bytes)

    @property
    def ext_display(self) -> str:
        return self.extension.lstrip('.').upper()

    @property
    def media_type(self) -> str:
        ext = self.extension.lower()
        if ext in ('.mp4', '.mov', '.avi', '.mkv', '.mxf', '.wmv', '.flv', '.webm', '.mpg', '.mpeg', '.m4v', '.ts', '.mts', '.m2ts', '.r3d', '.braw', '.prores', '.3gp', '.dv', '.dnxhd', '.dnxhr'):
            return 'Video'
        elif ext in ('.wav', '.mp3', '.aac', '.flac', '.ogg', '.aiff', '.aif', '.m4a', '.wma', '.ac3', '.opus', '.mid', '.midi'):
            return 'Audio'
        elif ext in ('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif', '.webp', '.psd', '.psb', '.ai', '.eps', '.exr', '.dpx', '.tga', '.cr2', '.cr3', '.nef', '.orf', '.rw2', '.raf', '.svg', '.cin', '.hdr'):
            return 'Image'
        elif ext in ('.mogrt', '.aep', '.aepx', '.c4d', '.obj', '.gltf', '.glb', '.fbx', '.prfpset'):
            return 'Project/3D'
        return 'Other'


def _bytes_display(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    elif num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    elif num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    else:
        return f"{num_bytes / (1024 ** 3):.2f} GB"


@dataclass
class ScanSummary:
    root_folder: str = ""
    discovered_projects: list = field(default_factory=list)  # list[ProjectInfo]
    external_files: list = field(default_factory=list)       # list[MediaFile]
    internal_used_files: list = field(default_factory=list)  # list[MediaFile]
    internal_unused_files: list = field(default_factory=list)# list[MediaFile]
    missing_files: list = field(default_factory=list)        # list[MediaFile]
    duplicate_files: list = field(default_factory=list)      # list[MediaFile]
    ignored_folders: set = field(default_factory=set)        # Protected/Ignored folder paths
    cached_disk_files: list = field(default_factory=list)    # In-memory disk cache
    total_collect_bytes: int = 0
    total_unused_bytes: int = 0
    total_used_bytes: int = 0
    total_duplicate_bytes: int = 0

    @property
    def stats(self) -> dict:
        return {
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
    'Adobe After Effects Auto-Save', 'Auto-Save', 'Autosave', 'auto-save',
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
    """
    Parse each enabled project independently:
    - Premiere Pro (.prproj): Pure XML object graph resolution of timeline sequences & bin.
    - After Effects (.aep/.aepx): RIFX footage item resolution.
    """
    for proj in projects:
        if not proj.is_enabled:
            continue
        if proj.app_type == 'pr':
            res = parse_prproj(proj.path)
            proj.referenced_paths = res['all_referenced_paths']
            proj.referenced_names = res['all_referenced_names']
            proj.sequence_paths = res['sequence_paths']
            proj.sequence_names = res['sequence_names']
            proj.errors = res['errors']
        else: # 'ae'
            res = parse_aep(proj.path)
            proj.referenced_paths = res['referenced_paths']
            proj.referenced_names = res['referenced_names']
            proj.sequence_paths = res['referenced_paths']
            proj.sequence_names = res['referenced_names']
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
    Multi-project scan based on ShotRemove sequence/timeline classification engine:
    1. Reads authoritative media references from each enabled project independently.
    2. Compares disk files against sequence timeline usage.
    3. Accurately flags unreferenced and bin-only files as INTERNAL_UNUSED.
    4. Gathers external references into EXTERNAL_USED.
    """
    root = Path(root_folder).resolve()
    summary = ScanSummary(root_folder=str(root))
    ignored_folders = ignored_folders or set()
    summary.ignored_folders = set(ignored_folders)

    # 1. Discover & Parse Projects Independently
    if projects is None:
        projects = discover_projects(str(root))
        parse_all_projects(projects)
    else:
        unparsed = [p for p in projects if p.is_enabled and not p.referenced_paths and not p.referenced_names]
        if unparsed:
            parse_all_projects(unparsed)
    summary.discovered_projects = projects

    root_norm = _norm(str(root)).rstrip('/') + '/'

    # 2. Build Authoritative Project Lookup Maps
    seq_paths_to_projects: dict[str, set] = {}
    seq_names_to_projects: dict[str, set] = {}
    external_candidates: dict[str, set] = {}

    for proj in projects:
        if not proj.is_enabled:
            continue
        pname = proj.name

        # Sequence usage maps (Protected)
        for p in proj.sequence_paths:
            seq_paths_to_projects.setdefault(p, set()).add(pname)
        for n in proj.sequence_names:
            seq_names_to_projects.setdefault(n, set()).add(pname)

        # External candidate paths (files outside root)
        for p in proj.referenced_paths:
            if not p.startswith(root_norm):
                external_candidates.setdefault(p, set()).add(pname)

    # 3. Read / Reuse Disk Files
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

                # Ignore premiere project files from media list (they are projects, not clips)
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

    internal_found_paths: set[str] = set()
    internal_found_names: set[str] = set()

    # 4. Classify Internal Disk Files
    for abs_p, rel_p, fname, folder_rel, ext, size, norm_abs, norm_name in disk_file_tuples:
        internal_found_paths.add(norm_abs)
        internal_found_names.add(norm_name)

        used_projects = set()

        # Check sequence usage (timeline match)
        if norm_abs in seq_paths_to_projects:
            used_projects |= seq_paths_to_projects[norm_abs]
        elif norm_name in seq_names_to_projects:
            used_projects |= seq_names_to_projects[norm_name]

        # Protect any project files (.aep, .aepx) in workspace
        is_project_file = ext in ('.aep', '.aepx') or any(_norm(p.path) == norm_abs for p in projects if p.is_enabled)
        if is_project_file:
            used_projects.add("AE Project File (Protected)")

        # Folder Protection Shield check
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
                is_selected=True,  # Default selected for cleaning
                is_folder_ignored=False,
            )
            summary.internal_unused_files.append(mf)
            summary.total_unused_bytes += size

    # 5. Process External Files (outside root_folder)
    seen_external_basenames: dict[str, MediaFile] = {}

    for ext_path, projs in external_candidates.items():
        bname = _basename(ext_path)

        # Skip if file with identical basename is already present internally
        if bname in internal_found_names:
            continue

        ext_p = Path(ext_path)
        ext = ext_p.suffix.lower()
        exists = ext_p.exists()

        if exists:
            try:
                size = ext_p.stat().st_size
            except OSError:
                size = 0
            status = FileStatus.EXTERNAL_USED
        else:
            size = 0
            status = FileStatus.MISSING

        dummy_mf = MediaFile(
            abs_path=ext_path,
            rel_path=ext_path,
            name=ext_p.name,
            folder='(External)',
            extension=ext,
            size_bytes=size,
            status=status,
        )
        target_subfolder = dummy_mf.media_type
        target_rel = f"{target_subfolder}/{ext_p.name}"

        stem = ext_p.stem
        is_dup = False
        dup_of = ""

        if len(stem) >= min_dup_len:
            if bname in seen_external_basenames:
                primary = seen_external_basenames[bname]
                is_dup = True
                dup_of = primary.abs_path
                summary.total_duplicate_bytes += size

        mf = MediaFile(
            abs_path=ext_path,
            rel_path=ext_path,
            name=ext_p.name,
            folder='(External)',
            extension=ext,
            size_bytes=size,
            status=status,
            used_by_projects=sorted(list(projs)),
            target_collect_rel_path=target_rel,
            is_selected=(status == FileStatus.EXTERNAL_USED and not is_dup),
            is_proxy=_is_proxy(ext_p.name),
            is_duplicate=is_dup,
            duplicate_of=dup_of,
            is_folder_ignored=False,
        )

        if len(stem) >= min_dup_len and not is_dup:
            seen_external_basenames[bname] = mf

        if is_dup:
            summary.duplicate_files.append(mf)

        if status == FileStatus.EXTERNAL_USED:
            summary.external_files.append(mf)
            summary.total_collect_bytes += size
        else:
            summary.missing_files.append(mf)

    return summary


def _is_proxy(filename: str) -> bool:
    name_l = filename.lower()
    return any(p in name_l for p in ('_proxy', 'proxy_', '.proxy.', '-proxy', '_prx', 'proxies'))


def get_folder_tree(all_files: list[MediaFile], ignored_folders: set[str] = None) -> dict:
    """
    Build a nested dict structure representing the folder hierarchy on disk.
    Each folder entry contains: path, label, count, total, deletable, collect, is_protected.
    """
    tree: dict[str, dict] = {}
    ignored_folders = ignored_folders or set()

    for f in all_files:
        folder = f.folder
        if folder not in tree:
            folder_is_protected = False
            for ig in ignored_folders:
                ig_norm = ig.replace('\\', '/')
                f_norm = folder.replace('\\', '/')
                if f_norm == ig_norm or f_norm.startswith(ig_norm + '/') or (ig_norm == '(Root)' and f_norm == '(Root)'):
                    folder_is_protected = True
                    break

            label = '(Root)' if folder == '(Root)' else Path(folder).name
            tree[folder] = {
                'path': folder,
                'label': label,
                'count': 0,
                'total': 0,
                'total_size': 0,
                'used_count': 0,
                'unused_count': 0,
                'deletable': 0,
                'collect': 0,
                'is_protected': folder_is_protected,
            }

        tree[folder]['count'] += 1
        tree[folder]['total'] += 1
        tree[folder]['total_size'] += f.size_bytes
        if f.status == FileStatus.INTERNAL_USED:
            tree[folder]['used_count'] += 1
        elif f.status == FileStatus.INTERNAL_UNUSED:
            tree[folder]['unused_count'] += 1
            tree[folder]['deletable'] += 1
        elif f.status == FileStatus.EXTERNAL_USED:
            tree[folder]['collect'] += 1

    return tree
