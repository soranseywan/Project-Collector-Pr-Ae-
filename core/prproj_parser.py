"""
prproj_parser.py - Production-grade parser for Adobe Premiere Pro (.prproj) project files.
Based on ShotRemove graph architecture with robust URI decoding and path resolution.

Features:
- Decompresses gzip/zlib compressed Premiere Pro XML.
- Full URI decoding (unquoting file://, file://localhost/, %20, %3A).
- Constructs the Sequence-to-Media Object Reference Graph via BFS traversal.
- Accurately identifies sequence timeline media (USED) and bin/folder unreferenced media (UNUSED).
"""

import zlib
import re
import os
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict, deque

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
    '.mogrt', '.aep', '.aepx', '.c4d', '.obj', '.gltf', '.glb', '.fbx', '.prfpset'
}

# Tags that Premiere uses to embed file paths
_PATH_TAGS = {
    'ActualMediaFilePath', 'FilePath', 'MediaFilePath',
    'ActualPath', 'ImportedPath', 'OriginalFilePath', 'ClipFilePath',
}

# Plain ObjectID-style attribute names
_OID_ATTRS = ('ObjectID', 'objectID', 'ObjectUID', 'NodeID')

# Reference-style attribute names
_REF_ATTRS = ('ObjectRef', 'objectRef', 'NodeRef', 'FileRef', 'MasterClipRef', 'ClipRef')

# Sequence element tags
_SEQUENCE_TAGS = {'Sequence', 'VideoClip', 'AudioClip', 'TrackItem', 'SubClip', 'Timeline', 'Comp'}


def parse_prproj(prproj_path: str) -> dict:
    """
    Parse a Premiere Pro project file (.prproj).

    Returns a dict with:
      - project_name: str
      - project_path: str
      - sequence_paths: set[str]  (Paths used on active timeline sequences)
      - sequence_names: set[str]  (Basenames used on active timeline sequences)
      - bin_paths: set[str]       (All media paths imported into project)
      - bin_names: set[str]       (All media basenames imported into project)
      - all_referenced_paths: set[str]
      - all_referenced_names: set[str]
      - errors: list[str]
    """
    result = {
        'project_name': Path(prproj_path).stem,
        'project_path': str(Path(prproj_path).resolve()),
        'sequence_paths': set(),
        'sequence_names': set(),
        'bin_paths': set(),
        'bin_names': set(),
        'all_referenced_paths': set(),
        'all_referenced_names': set(),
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

    project_dir = Path(prproj_path).parent

    # 2. Parse XML ElementTree & Extract Object Graph
    try:
        root = ET.fromstring(xml_text)
        _extract_graph(root, result, project_dir)
    except ET.ParseError as e:
        result['errors'].append(f"XML parse error (falling back to regex): {e}")
        _regex_fallback(xml_text, result, project_dir)

    result['all_referenced_paths'] = result['sequence_paths'] | result['bin_paths']
    result['all_referenced_names'] = result['sequence_names'] | result['bin_names']

    return result


def _decompress(path: str) -> str | None:
    """Decompress gzip/zlib compressed .prproj or read uncompressed XML."""
    try:
        with open(path, 'rb') as f:
            data = f.read()

        # Try zlib gzip header (16 + MAX_WBITS)
        try:
            decompressed = zlib.decompress(data, 16 + zlib.MAX_WBITS)
            return _decode_bytes(decompressed)
        except zlib.error:
            pass

        # Try raw zlib
        try:
            decompressed = zlib.decompress(data)
            return _decode_bytes(decompressed)
        except zlib.error:
            pass

        # Try raw bytes / uncompressed XML
        return _decode_bytes(data)

    except Exception:
        return None


def _decode_bytes(data: bytes) -> str | None:
    for enc in ('utf-8', 'latin-1', 'cp1252', 'utf-16'):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return None


def _extract_graph(root: ET.Element, result: dict, project_dir: Path):
    """
    1. Build object graph: obj_paths[id] = set of file paths
                           obj_refs[id]  = set of other IDs this object references
    2. Collect sequence seed refs
    3. BFS to find all paths reachable from sequences
    """
    obj_paths: dict[str, set] = defaultdict(set)
    obj_refs: dict[str, set] = defaultdict(set)
    all_doc_paths: set[str] = set()

    _build_object_graph(root, obj_paths, obj_refs, all_doc_paths, project_dir)

    # Collect all IDs/refs found inside or directly referenced by sequences
    sequence_seeds: set[str] = set()
    _collect_sequence_seeds(root, sequence_seeds)

    # BFS: resolve seeds -> file paths reachable from sequence timelines
    sequence_paths = _bfs_resolve(sequence_seeds, obj_paths, obj_refs, max_depth=16)

    for raw_path in all_doc_paths:
        norm = _norm(raw_path)
        base = _basename(norm)
        if base and '.' in base:
            result['bin_paths'].add(norm)
            result['bin_names'].add(base)

    for norm in sequence_paths:
        base = _basename(norm)
        if base and '.' in base:
            result['sequence_paths'].add(norm)
            result['sequence_names'].add(base)


def _build_object_graph(
    root: ET.Element,
    obj_paths: dict,
    obj_refs: dict,
    all_doc_paths: set,
    project_dir: Path
):
    stack: list[tuple[ET.Element, str | None]] = [(root, None)]

    while stack:
        elem, parent_oid = stack.pop()
        tag = _tag(elem)
        has_children = len(elem) > 0

        # Step 1: Determine this element's own ObjectID
        my_oid: str | None = None

        for attr in _OID_ATTRS:
            val = elem.get(attr)
            if val:
                my_oid = val
                break

        # ObjectURef: definition if element has children; reference otherwise
        if my_oid is None:
            uref = elem.get('ObjectURef')
            if uref:
                if has_children:
                    my_oid = uref
                else:
                    if parent_oid and uref != parent_oid:
                        obj_refs[parent_oid].add(uref)

        current_oid = my_oid or parent_oid

        # Step 2: Collect ObjectRef-style references
        for attr in _REF_ATTRS:
            ref = elem.get(attr)
            if ref and current_oid and ref != current_oid:
                obj_refs[current_oid].add(ref)

        # Step 3: Check for file paths
        text = (elem.text or '').strip()
        if tag in _PATH_TAGS and text and _is_media_path(text):
            cleaned = _clean_and_resolve_path(text, project_dir)
            if cleaned:
                all_doc_paths.add(cleaned)
                if current_oid:
                    obj_paths[current_oid].add(_norm(cleaned))

        for attr_val in elem.attrib.values():
            attr_val = attr_val.strip()
            if _is_media_path(attr_val):
                cleaned = _clean_and_resolve_path(attr_val, project_dir)
                if cleaned:
                    all_doc_paths.add(cleaned)
                    if current_oid:
                        obj_paths[current_oid].add(_norm(cleaned))

        # Step 4: Push children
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
    max_depth: int = 16,
) -> set[str]:
    found: set[str] = set()
    visited: set[str] = set()
    queue: deque = deque(seeds)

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
            cleaned = _clean_and_resolve_path(path, project_dir)
            if cleaned:
                norm = _norm(cleaned)
                base = _basename(norm)
                if base and '.' in base:
                    result['bin_paths'].add(norm)
                    result['bin_names'].add(base)


def _clean_and_resolve_path(path_str: str, project_dir: Path) -> str | None:
    s = path_str.strip(' \t\r\n"\'<>')
    if not s:
        return None

    # Unquote URI
    if s.startswith('file://'):
        s = urllib.parse.unquote(s)
        if s.startswith('file:///'):
            s = s[8:]
        elif s.startswith('file://localhost/'):
            s = s[17:]
        elif s.startswith('file://'):
            s = s[7:]
    else:
        s = urllib.parse.unquote(s)

    s = s.replace('\\', '/')

    # Clean drive letter
    drive_match = re.search(r'[A-Za-z]:[/\\]', s)
    if drive_match:
        s = s[drive_match.start():]
        s = s.replace('\\', '/')

    p = Path(s)
    if not p.is_absolute() and project_dir:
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
    # Unquote first to check extension accurately
    unquoted = urllib.parse.unquote(text.strip().rstrip('/\\'))
    suffix = Path(unquoted).suffix.lower()
    return suffix in MEDIA_EXTENSIONS
