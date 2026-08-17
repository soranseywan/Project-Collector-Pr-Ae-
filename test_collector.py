"""
test_collector.py - Comprehensive test suite for PrCollector.
"""

import gzip
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Force UTF-8 output on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.prproj_parser import parse_prproj, MEDIA_EXTENSIONS
from core.aep_parser import parse_aep
from core.file_scanner import scan_workspace, discover_projects, FileStatus
from core.collector_engine import CollectorEngine


def create_mock_prproj(prproj_path: str, referenced_paths: list[str]):
    """Generate a valid gzip-compressed Premiere Pro XML with media paths."""
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n<PremiereData Version="3">\n'
    for i, p in enumerate(referenced_paths, 1):
        xml_content += f'  <Media ObjectID="{i}">\n'
        xml_content += f'    <ActualMediaFilePath>{p}</ActualMediaFilePath>\n'
        xml_content += f'    <ClipName>{Path(p).name}</ClipName>\n'
        xml_content += f'  </Media>\n'
    xml_content += '</PremiereData>'

    with gzip.open(prproj_path, 'wb') as f:
        f.write(xml_content.encode('utf-8'))


def test_simulation_with_folder_protection():
    print("=== Running PrCollector Test with Folder Protection (Ignore) ===")

    temp_dir = tempfile.mkdtemp(prefix="prcollector_test_")
    external_dir = tempfile.mkdtemp(prefix="prcollector_ext_")

    try:
        # 1. Internal used file
        internal_used = os.path.join(temp_dir, "Footage", "intro.mp4")
        os.makedirs(os.path.dirname(internal_used), exist_ok=True)
        with open(internal_used, "wb") as f:
            f.write(b"INTRO DATA" * 50)

        # 2. Internal unused file in "SoundFX" folder
        internal_sfx = os.path.join(temp_dir, "SoundFX", "whoosh.wav")
        os.makedirs(os.path.dirname(internal_sfx), exist_ok=True)
        with open(internal_sfx, "wb") as f:
            f.write(b"SFX DATA" * 50)

        # 3. Internal unused file in a folder we want to PROTECT / IGNORE ("Archive")
        protected_file = os.path.join(temp_dir, "Archive", "old_raw_footage.mp4")
        os.makedirs(os.path.dirname(protected_file), exist_ok=True)
        with open(protected_file, "wb") as f:
            f.write(b"RAW DATA" * 100)

        # 4. Project references only internal_used
        prproj_file = os.path.join(temp_dir, "Main.prproj")
        create_mock_prproj(prproj_file, [internal_used])

        # 5. Scan workspace WITH "Archive" folder in ignored_folders
        projects = discover_projects(temp_dir)
        summary = scan_workspace(temp_dir, projects, ignored_folders={"Archive"})

        print(f"Internal used (protected): {len(summary.internal_used_files)}")
        print(f"Internal unused (deletable): {len(summary.internal_unused_files)}")

        # Verification
        # 'intro.mp4' is used in project -> in internal_used
        # 'old_raw_footage.mp4' is in 'Archive' (protected folder) -> MUST be in internal_used with is_folder_ignored=True
        # 'whoosh.wav' is unused in 'SoundFX' -> in internal_unused
        assert len(summary.internal_used_files) == 2, "Both project-used file and protected folder file must be protected"
        assert len(summary.internal_unused_files) == 1, "Only unreferenced and unprotected folder files can be deletable"

        arch_file = next(f for f in summary.internal_used_files if f.name == "old_raw_footage.mp4")
        assert arch_file.is_folder_ignored is True, "Must have is_folder_ignored=True"
        assert arch_file.status == FileStatus.INTERNAL_USED, "Must have status INTERNAL_USED"

        print("[OK] Folder Protection verified! Files in protected folders are safely preserved.")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        shutil.rmtree(external_dir, ignore_errors=True)


def test_after_effects_media_extraction():
    print("\n=== Running After Effects Media Extraction & Protection Test ===")
    temp_dir = tempfile.mkdtemp(prefix="aep_test_")
    try:
        # 1. Create media files in workspace
        vfx_bg = os.path.join(temp_dir, "Footage", "vfx_background.mov")
        logo_png = os.path.join(temp_dir, "Assets", "company_logo.png")
        os.makedirs(os.path.dirname(vfx_bg), exist_ok=True)
        os.makedirs(os.path.dirname(logo_png), exist_ok=True)
        with open(vfx_bg, "wb") as f:
            f.write(b"VFX BG DATA" * 10)
        with open(logo_png, "wb") as f:
            f.write(b"LOGO DATA" * 10)

        # 2. Create mock binary AEP containing ASCII, UTF-16LE, and relative paths to these files
        aep_path = os.path.join(temp_dir, "VFX_Composition.aep")
        binary_data = (
            b"RIFX\x00\x00\x01\x00Egg!PinP"
            + b"\x00\x00\x00\x20" + vfx_bg.encode('utf-8') + b"\x00"
            + b"cdta\x00\x00"
            + "company_logo.png".encode('utf-16le') + b"\x00\x00"
            + b"LIST\x00\x00\x00\x10"
        )
        with open(aep_path, "wb") as f:
            f.write(binary_data)

        # 3. Parse AEP and verify extracted assets
        parsed = parse_aep(aep_path)
        print("Parsed AEP referenced names:", parsed['referenced_names'])
        assert "vfx_background.mov" in parsed['referenced_names'], "vfx_background.mov must be extracted from AEP binary"
        assert "company_logo.png" in parsed['referenced_names'], "company_logo.png must be extracted from AEP binary"

        # 4. Scan workspace with AE project
        projects = discover_projects(temp_dir)
        summary = scan_workspace(temp_dir, projects)

        print(f"Total internal used files: {len(summary.internal_used_files)}")
        print(f"Total internal unused files: {len(summary.internal_unused_files)}")

        # Both vfx_background.mov, company_logo.png, and VFX_Composition.aep itself must be in internal_used!
        used_names = {f.name for f in summary.internal_used_files}
        print("Used file names:", used_names)

        assert "vfx_background.mov" in used_names, "vfx_background.mov must be marked as INTERNAL_USED"
        assert "company_logo.png" in used_names, "company_logo.png must be marked as INTERNAL_USED"
        assert "VFX_Composition.aep" in used_names, "VFX_Composition.aep project file must be protected"
        assert len(summary.internal_unused_files) == 0, "No AE-used media should be marked as unused"

        print("[OK] After Effects parsing and asset protection verified 100%!")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == '__main__':
    test_simulation_with_folder_protection()
    test_after_effects_media_extraction()
