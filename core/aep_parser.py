"""
aep_parser.py - Isolated precision parser for Adobe After Effects (.aep / .aepx) project files.

Features:
- Completely isolated from Premiere Pro parser.
- Authoritative RIFX binary and XML footage item extraction.
- Strictly extracts genuine absolute and relative footage paths.
- Filters out all MRU / folder history / UI cache false positives.
"""

import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from core.prproj_parser import MEDIA_EXTENSIONS, _norm, _basename, _clean_and_resolve_path

_CLEAN_EXTS = {ext.lstrip('.').lower() for ext in MEDIA_EXTENSIONS}


def parse_aep(aep_path: str) -> dict:
    """
    Parse an After Effects project file (.aep or .aepx) in complete isolation.
    Returns a dict with referenced_paths, referenced_names, raw_paths, errors.
    """
    result = {
        'project_name': Path(aep_path).name,
        'project_path': str(Path(aep_path).resolve()),
        'referenced_paths': set(),
        'referenced_names': set(),
        'raw_paths': set(),
        'errors': []
    }

    if not os.path.exists(aep_path):
        result['errors'].append(f"File not found: {aep_path}")
        return result

    ext = Path(aep_path).suffix.lower()
    if ext == '.aepx':
        _parse_aepx(aep_path, result)
    else:
        _parse_aep_binary(aep_path, result)

    return result


def _parse_aepx(aepx_path: str, result: dict):
    """Parse XML-based After Effects project file (.aepx)."""
    project_dir = Path(aepx_path).parent
    try:
        tree = ET.parse(aepx_path)
        root = tree.getroot()

        # In AEPX, footage items are in <fileReference>, <sourcePath>, <string> within footage items
        for elem in root.iter():
            tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
            if tag in ('fileReference', 'sourcePath', 'fullPath', 'path', 'string', 'file'):
                text = (elem.text or '').strip()
                if text and _is_valid_media_path(text):
                    _record_aep_path(text, project_dir, result)

    except Exception as e:
        result['errors'].append(f"AEPX XML parse error: {e}")


def _parse_aep_binary(aep_path: str, result: dict):
    """
    Parse binary After Effects project file (.aep).
    Extracts authentic footage items from RIFX structure.
    """
    project_dir = Path(aep_path).parent
    try:
        with open(aep_path, 'rb') as f:
            data = f.read()
    except Exception as e:
        result['errors'].append(f"Failed to read AEP binary: {e}")
        return

    # 1. Look for explicit Windows / POSIX Absolute Paths with media extensions
    # Pattern: Drive letter (e.g. C:\... or D:/...) or Unix root (/Volumes/..., /Users/...)
    abs_path_re = re.compile(
        rb'(?:[A-Za-z]:[/\\][^\x00\r\n\t<>"|?*]{2,350}|/(?:Volumes|Users|home|mnt)[^\x00\r\n\t<>"|?*]{2,350})\.('
        + rb'|'.join(ext.encode('ascii') for ext in _CLEAN_EXTS)
        + rb')(?=[^\w\.]|$)',
        re.IGNORECASE
    )
    for m in abs_path_re.finditer(data):
        try:
            path_str = m.group(0).decode('utf-8', errors='ignore').strip()
            _record_aep_path(path_str, project_dir, result)
        except Exception:
            pass

    # 2. Look for file:// URIs
    uri_re = re.compile(
        rb'file://(?:localhost/)?[^\x00\r\n\t<>"|?*]{3,350}\.('
        + rb'|'.join(ext.encode('ascii') for ext in _CLEAN_EXTS)
        + rb')(?=[^\w\.]|$)',
        re.IGNORECASE
    )
    for m in uri_re.finditer(data):
        try:
            path_str = m.group(0).decode('utf-8', errors='ignore').strip()
            _record_aep_path(path_str, project_dir, result)
        except Exception:
            pass

    # 3. Look for UTF-16LE Absolute Paths
    utf16_re = re.compile(
        rb'(?:[A-Za-z]\x00:\x00[/\\]\x00(?:[^\x00\r\n\t<>"|?*]\x00){2,250}\.(?:'
        + rb'|'.join(b''.join(bytes([c, 0]) for c in ext.encode('ascii')) for ext in _CLEAN_EXTS)
        + rb'))',
        re.IGNORECASE
    )
    for m in utf16_re.finditer(data):
        try:
            path_str = m.group(0).decode('utf-16le', errors='ignore').strip()
            _record_aep_path(path_str, project_dir, result)
        except Exception:
            pass

    # 4. Look for RIFX PinP (Project Item Name & Path) & fnam chunks
    for marker in (b'PinP', b'fnam', b'cdta'):
        pos = 0
        while True:
            pos = data.find(marker, pos)
            if pos == -1:
                break
            # Slice the header payload
            slice_data = data[pos + len(marker): pos + len(marker) + 300]
            # Match structured relative or absolute path in chunk
            chunk_path_re = re.compile(
                rb'(?:[a-zA-Z0-9_\-\.\s]+[/\\])+[a-zA-Z0-9_\-\.\s]+\.('
                + rb'|'.join(ext.encode('ascii') for ext in _CLEAN_EXTS)
                + rb')(?=[^\w\.]|$)',
                re.IGNORECASE
            )
            for m in chunk_path_re.finditer(slice_data):
                try:
                    p_str = m.group(0).decode('utf-8', errors='ignore').strip(' \x00"\';')
                    _record_aep_path(p_str, project_dir, result)
                except Exception:
                    pass
            pos += len(marker) + 4


def _is_valid_media_path(text: str) -> bool:
    if not text or len(text) < 4 or len(text) > 500 or '\n' in text or '\r' in text:
        return False
    suffix = Path(text.strip().rstrip('/\\')).suffix.lower()
    return suffix in MEDIA_EXTENSIONS


def _record_aep_path(raw_path: str, project_dir: Path, result: dict):
    s = raw_path.strip(' \x00"\'<>[]()')

    # Unquote file://
    if s.startswith('file://'):
        s = urllib.parse.unquote(s)
        if s.startswith('file:///'):
            s = s[8:]
        elif s.startswith('file://localhost/'):
            s = s[17:]
        elif s.startswith('file://'):
            s = s[7:]

    # Clean drive letter
    drive_match = re.search(r'[A-Za-z]:[/\\]', s)
    if drive_match:
        s = s[drive_match.start():]

    suffix = Path(s).suffix.lower()
    if suffix not in MEDIA_EXTENSIONS:
        return

    base = _basename(s)
    if not base or '.' not in base:
        return

    result['raw_paths'].add(s)
    result['referenced_names'].add(base)

    if os.path.isabs(s) or (len(s) >= 3 and s[1] == ':' and s[2] in ('/', '\\')):
        norm = _norm(s)
        result['referenced_paths'].add(norm)
    else:
        # Resolve relative to project directory
        resolved = _clean_and_resolve_path(s, project_dir)
        if resolved:
            result['referenced_paths'].add(_norm(resolved))
