"""
test_collector.py - Comprehensive verification test suite for Project Collector.
Tests Premiere Pro (ShotRemove sequence graph) and After Effects independent parsing & unused detection.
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
from core.file_scanner import scan_workspace, discover_projects, parse_all_projects, FileStatus


def create_mock_prproj(prproj_path: str, sequence_used_paths: list[str], bin_only_paths: list[str] = None):
    """
    Generate a valid Premiere Pro XML matching ShotRemove graph architecture:
    - ClipProjectItem definitions with ObjectID and ActualMediaFilePath
    - Sequence definitions with track items referencing used clip ObjectURefs
    """
    bin_only_paths = bin_only_paths or []
    all_paths = sequence_used_paths + bin_only_paths

    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<PremiereData Version="3">\n'

    # 1. Top-level ClipProjectItem definitions
    for i, p in enumerate(all_paths, 1):
        xml += f'  <ClipProjectItem ObjectID="clip_{i}">\n'
        xml += f'    <ActualMediaFilePath>{p.replace("\\", "/")}</ActualMediaFilePath>\n'
        xml += f'  </ClipProjectItem>\n'

    # 2. Sequence timeline definition referencing ONLY sequence_used_paths
    xml += '  <Sequence ObjectURef="seq_main">\n'
    for i, p in enumerate(sequence_used_paths, 1):
        xml += f'    <TrackItem ObjectID="track_{i}">\n'
        xml += f'      <ClipProjectItem ObjectURef="clip_{i}"/>\n'
        xml += f'    </TrackItem>\n'
    xml += '  </Sequence>\n'

    xml += '</PremiereData>'

    with gzip.open(prproj_path, 'wb') as f:
        f.write(xml.encode('utf-8'))


def test_premiere_unused_detection():
    print("=== 1. Testing Premiere Pro: 50 Unused Files + 5 Used Files ===")
    temp_dir = tempfile.mkdtemp(prefix="test_pr_unused_")
    try:
        # Create 5 USED files (placed on sequence)
        used_files = []
        for i in range(1, 6):
            p = os.path.join(temp_dir, "Footage", f"used_scene_{i:02d}.mp4")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(b"USED" * 10)
            used_files.append(p)

        # Create 50 UNUSED files (sitting in folder or imported into bin)
        unused_files = []
        for i in range(1, 51):
            p = os.path.join(temp_dir, "Raw_Takes", f"take_broll_{i:02d}.mp4")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(b"UNUSED" * 10)
            unused_files.append(p)

        # Create Premiere Project referencing ONLY the 5 used files on timeline
        prproj_path = os.path.join(temp_dir, "Main_Edit.prproj")
        create_mock_prproj(prproj_path, sequence_used_paths=used_files, bin_only_paths=unused_files[:20])

        projects = discover_projects(temp_dir)
        parse_all_projects(projects)
        summary = scan_workspace(temp_dir, projects)

        print(f"Internal USED count: {len(summary.internal_used_files)} (Expected: 5)")
        print(f"Internal UNUSED count: {len(summary.internal_unused_files)} (Expected: 50)")

        assert len(summary.internal_used_files) == 5, f"Expected 5 used files, got {len(summary.internal_used_files)}"
        assert len(summary.internal_unused_files) == 50, f"Expected 50 unused files, got {len(summary.internal_unused_files)}"

        used_names = {f.name for f in summary.internal_used_files}
        for p in used_files:
            assert Path(p).name in used_names, f"{Path(p).name} must be in internal_used"

        unused_names = {f.name for f in summary.internal_unused_files}
        for p in unused_files:
            assert Path(p).name in unused_names, f"{Path(p).name} must be in internal_unused"

        print("[OK] Premiere Pro 50 Unused Files Detection PASSED 100%!")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_after_effects_unused_detection():
    print("\n=== 2. Testing After Effects: 30 Unused Files + 3 Used Files ===")
    temp_dir = tempfile.mkdtemp(prefix="test_ae_unused_")
    try:
        # Create 3 USED files
        used_files = []
        for i in range(1, 4):
            p = os.path.join(temp_dir, "VFX_Footage", f"vfx_plate_{i:02d}.mov")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(b"AE USED" * 10)
            used_files.append(p)

        # Create 30 UNUSED files
        unused_files = []
        for i in range(1, 31):
            p = os.path.join(temp_dir, "Render_Passes", f"render_pass_{i:02d}.exr")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(b"AE UNUSED" * 10)
            unused_files.append(p)

        # Create After Effects project referencing ONLY the 3 used files
        aep_path = os.path.join(temp_dir, "VFX_Compositions.aep")
        aep_binary = b"RIFX\x00\x00\x02\x00Egg!"
        for p in used_files:
            aep_binary += b"PinP\x00\x00\x00\x10" + p.encode('utf-8') + b"\x00cdta\x00\x00"
        with open(aep_path, "wb") as f:
            f.write(aep_binary)

        projects = discover_projects(temp_dir)
        parse_all_projects(projects)
        summary = scan_workspace(temp_dir, projects)

        print(f"Internal USED count: {len(summary.internal_used_files)} (Expected: 4 -> 3 media + 1 AEP project file)")
        print(f"Internal UNUSED count: {len(summary.internal_unused_files)} (Expected: 30)")

        assert len(summary.internal_used_files) == 4, f"Expected 4 used, got {len(summary.internal_used_files)}"
        assert len(summary.internal_unused_files) == 30, f"Expected 30 unused, got {len(summary.internal_unused_files)}"

        print("[OK] After Effects 30 Unused Files Detection PASSED 100%!")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_combined_premiere_and_after_effects():
    print("\n=== 3. Testing Combined Workspace (Premiere + After Effects) ===")
    temp_dir = tempfile.mkdtemp(prefix="test_combined_")
    try:
        # PR used file
        pr_used = os.path.join(temp_dir, "Footage", "interview_a_roll.mp4")
        # AE used file
        ae_used = os.path.join(temp_dir, "Footage", "lower_third_graphic.mov")
        # Unused file on disk
        disk_unused = os.path.join(temp_dir, "Footage", "unused_broll_cut.mp4")

        for p in (pr_used, ae_used, disk_unused):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(b"DATA" * 10)

        # Create PR project
        prproj_path = os.path.join(temp_dir, "Premiere_Project.prproj")
        create_mock_prproj(prproj_path, sequence_used_paths=[pr_used])

        # Create AE project
        aep_path = os.path.join(temp_dir, "AfterEffects_Project.aep")
        with open(aep_path, "wb") as f:
            f.write(b"RIFX\x00\x00Egg!PinP\x00\x00" + ae_used.encode('utf-8') + b"\x00")

        projects = discover_projects(temp_dir)
        parse_all_projects(projects)
        summary = scan_workspace(temp_dir, projects)

        used_names = {f.name for f in summary.internal_used_files}
        unused_names = {f.name for f in summary.internal_unused_files}

        print("Internal USED files:", used_names)
        print("Internal UNUSED files:", unused_names)

        assert "interview_a_roll.mp4" in used_names, "PR used file must be in used"
        assert "lower_third_graphic.mov" in used_names, "AE used file must be in used"
        assert "AfterEffects_Project.aep" in used_names, "AE project file must be protected"
        assert "unused_broll_cut.mp4" in unused_names, "Unreferenced file must be in unused"
        assert len(summary.internal_unused_files) == 1

        print("[OK] Combined Premiere & After Effects pipeline PASSED 100%!")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == '__main__':
    test_premiere_unused_detection()
    test_after_effects_unused_detection()
    test_combined_premiere_and_after_effects()
