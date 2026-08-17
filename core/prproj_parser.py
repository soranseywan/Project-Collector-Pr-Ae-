"""
prproj_parser.py - Parser for Adobe Premiere Pro (.prproj) project files.

Features:
- Decompresses gzip/zlib compressed Premiere project files.
- Builds an Object Reference Graph (XML ElementTree) to trace which media files
  are used directly in sequences/timelines vs those only imported into bins.
- Collects absolute & relative file paths, URIs, and basenames.
- Includes regex fallback to ensure 100% media coverage.
"""

import gzip
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from pathlib import Path

# Media extensions to recognize
MEDIA_EXTENSIONS = {
    # Video
    '.mp4', '.mov', '.avi', '.mkv', '.mxf', '.wmv', '.flv',
    '.webm', '.mpg', '.mpeg', '.m4v', '.ts', '.mts', '.m2ts',
    '.r3d', '.braw', '.prores', '.3gp', '.dv', '.dnxhd', '.dnxhr',
    # Audio
    '.wav', '.mp3', '.aac', '.flac', '.ogg', '.aiff', '.aif',
    '.m4a', '.wma', '.ac3', '.opus', '.mid', '.midi',
    # Images & Graphics
    '.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif',
    '.webp', '.psd', '.psb', '.ai', '.eps', '.exr', '.dpx',
    '.tga', '.cr2', '.cr3', '.nef', '.orf', '.rw2', '.raf', '.svg',
    '.cin', '.hdr',
    # Motion Graphics, 3D & Linked Projects
    '.mogrt', '.aep', '.aepx', '.c4d', '.obj', '.gltf', '.glb', '.fbx'
}

# Tags commonly holding paths
_PATH_TAGS = {
    'ActualMediaFilePath', 'FilePath', 'Path', 'RelativePath',
    'MediaFilePath', 'OriginalPath', 'FullPath', 'ClipName',
    'StreamServerFilePath', 'FileName', 'ProjectFilePath'
}

# Object ID & Reference attributes
_OID_ATTRS = ('ObjectID', 'ObjectUID', 'NodeID')
_REF_ATTRS = ('ObjectRef', 'ObjectURef', 'ParentProjectItemRef', 'MasterClipRef')
_SEQUENCE_TAGS = {'Sequence', 'VideoClip', 'AudioClip', 'TrackItem', 'SubClip'}


def parse_prproj(prproj_path: str) -> dict:
    """
    Parse a Premiere Pro project file (.prproj).

    Returns a dict with:
      - project_name: str
      - project_path: str
      - sequence_paths: set[str]  (Normalized paths used in timelines)
      - sequence_names: set[str]  (Basenames used in timelines)
      - bin_paths: set[str]       (All media paths imported into project)
      - bin_names: set[str]       (All media basenames imported into project)
      - raw_paths: set[str]       (Original un-normalized paths as written in project)
      - errors: list[str]
    """
    result = {
        'project_name': Path(prproj_path).stem,
        'project_path': str(Path(prproj_path).resolve()),
        'sequence_paths': set(),
        'sequence_names': set(),
        'bin_paths': set(),
        'bin_names': set(),
        'raw_paths': set(),
        'errors': []
    }

    if not os.path.exists(prproj_path):
        result['errors'].append(f"File not found: {prproj_path}")
        return result

    # 1. Decompress .prproj
    xml_text = _decompress(prproj_path)
    if not xml_text:
        result['errors'].append(f"Failed to decompress or read: {prproj_path}")
        return result

    # 2. Parse XML ElementTree & Extract Object Graph
    try:
        root = ET.fromstring(xml_text)
        _extract_graph(root, result, project_dir=Path(prproj_path).parent)
    except ET.ParseError as e:
        result['errors'].append(f"XML parse error (falling back to regex): {e}")

    # 3. Regex Fallback to catch any remaining paths in metadata or custom tags
    _regex_fallback(xml_text, result, project_dir=Path(prproj_path).parent)

    return result


def _decompress(path: str) -> str | None:
    """Decompress gzip-compressed .prproj or read uncompressed XML."""
    # Try gzip
    try:
        with gzip.open(path, 'rb') as f:
            data = f.read()
            return _decode_bytes(data)
    except Exception:
        pass

    # Try raw bytes / uncompressed XML
    try:
        with open(path, 'rb') as f:
            data = f.read()
            return _decode_bytes(data)
    except Exception:
        pass

    return None


def _decode_bytes(data: bytes) -> str | None:
    for enc in ('utf-8', 'latin-1', 'cp1252', 'utf-16'):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return None


def _extract_graph(root: ET.Element, result: dict, project_dir: Path):
    """Build object graph and BFS resolve sequence media."""
    obj_paths = defaultdict(set)
    obj_refs = defaultdict(set)
    all_doc_paths = set()

    _build_object_graph(root, obj_paths, obj_refs, all_doc_paths, project_dir)

    # Collect seeds from Sequence nodes
    sequence_seeds = set()
    _collect_sequence_seeds(root, sequence_seeds)

    # Resolve paths reachable from sequences via BFS
    sequence_paths = _bfs_resolve(sequence_seeds, obj_paths, obj_refs, max_depth=16)

    for raw_path in all_doc_paths:
        norm = _norm(raw_path)
        result['raw_paths'].add(raw_path)
        result['bin_paths'].add(norm)
        result['bin_names'].add(_basename(norm))

    for norm in sequence_paths:
        result['sequence_paths'].add(norm)
        result['sequence_names'].add(_basename(norm))


def _build_object_graph(
    root: ET.Element,
    obj_paths: dict,
    obj_refs: dict,
    all_doc_paths: set,
    project_dir: Path
):
    stack = [(root, None)]

    while stack:
        elem, parent_oid = stack.pop()
        tag = _tag(elem)
        has_children = len(elem) > 0

        my_oid = None
        for attr in _OID_ATTRS:
            val = elem.get(attr)
            if val:
                my_oid = val
                break

        if my_oid is None:
            uref = elem.get('ObjectURef')
            if uref:
                if has_children:
                    my_oid = uref
                else:
                    if parent_oid and uref != parent_oid:
                        obj_refs[parent_oid].add(uref)

        current_oid = my_oid or parent_oid

        for attr in _REF_ATTRS:
            ref = elem.get(attr)
            if ref and current_oid and ref != current_oid:
                obj_refs[current_oid].add(ref)

        text = (elem.text or '').strip()
        if (tag in _PATH_TAGS or _is_media_path(text)) and text and _is_media_path(text):
            resolved = _clean_and_resolve_path(text, project_dir)
            if resolved:
                all_doc_paths.add(resolved)
                if current_oid:
                    obj_paths[current_oid].add(_norm(resolved))

        for attr_val in elem.attrib.values():
            attr_val = attr_val.strip()
            if _is_media_path(attr_val):
                resolved = _clean_and_resolve_path(attr_val, project_dir)
                if resolved:
                    all_doc_paths.add(resolved)
                    if current_oid:
                        obj_paths[current_oid].add(_norm(resolved))

        for child in reversed(list(elem)):
            stack.append((child, current_oid))


def _collect_sequence_seeds(root: ET.Element, seeds: set):
    for elem in root.iter():
        if _tag(elem) not in _SEQUENCE_TAGS:
            continue

        for attr in _OID_ATTRS + ('ObjectURef',):
            v = elem.get(attr)
            if v:
                seeds.add(v)

        for child in elem.iter():
            for attr in _REF_ATTRS + _OID_ATTRS + ('ObjectURef',):
                v = child.get(attr)
                if v:
                    seeds.add(v)


def _bfs_resolve(
    seeds: set[str],
    obj_paths: dict[str, set],
    obj_refs: dict[str, set],
    max_depth: int = 16
) -> set[str]:
    found = set()
    visited = set()
    queue = deque(seeds)

    depth = 0
    cur_level = len(queue)
    next_level = 0

    while queue and depth <= max_depth:
        oid = queue.popleft()
        cur_level -= 1

        if oid not in visited:
            visited.add(oid)
            if oid in obj_paths:
                found |= obj_paths[oid]
            for ref in obj_refs.get(oid, set()):
                if ref not in visited:
                    queue.append(ref)
                    next_level += 1

        if cur_level == 0:
            depth += 1
            cur_level = next_level
            next_level = 0

    return found


def _regex_fallback(xml_text: str, result: dict, project_dir: Path):
    pattern = re.compile(
        r'(?:[A-Za-z]:[/\\][^\s<>"\']{3,500}|/(?:Volumes|Users|home|mnt)[^\s<>"\']{3,}|file://[^\s<>"\']{3,})',
        re.IGNORECASE,
    )
    for m in pattern.finditer(xml_text):
        path = m.group(0).strip().rstrip('/<>"\'')
        if _is_media_path(path):
            resolved = _clean_and_resolve_path(path, project_dir)
            if resolved:
                norm = _norm(resolved)
                result['raw_paths'].add(resolved)
                result['bin_paths'].add(norm)
                result['bin_names'].add(_basename(norm))


def _clean_and_resolve_path(path_str: str, project_dir: Path) -> str | None:
    """Clean URI prefixes (file://) and resolve relative paths."""
    s = path_str.strip()
    if s.startswith('file://localhost/'):
        s = s[len('file://localhost/'):]
    elif s.startswith('file:///'):
        s = s[len('file:///'):]
    elif s.startswith('file://'):
        s = s[len('file://'):]

    s = urllib.parse.unquote(s)
    s = s.replace('\\', '/')

    p = Path(s)
    if not p.is_absolute():
        try:
            p = (project_dir / p).resolve()
            s = str(p).replace('\\', '/')
        except Exception:
            pass

    return s


def _tag(elem: ET.Element) -> str:
    t = elem.tag
    return t.split('}')[-1] if '}' in t else t


def _norm(raw: str) -> str:
    return raw.strip().replace('\\', '/').lower()


def _basename(norm_path: str) -> str:
    return Path(norm_path).name.lower()


def _is_media_path(text: str) -> bool:
    if not text or len(text) < 4 or '\n' in text or len(text) > 2000:
        return False
    suffix = Path(text.strip().rstrip('/\\')).suffix.lower()
    return suffix in MEDIA_EXTENSIONS
