"""
collector_engine.py - Core execution engine for copying (collecting), moving (cutting), and trashing files.

Features:
- Configurable Collect Mode: 'copy' (default) vs 'move' (cut).
- Safe file copying (shutil.copy2) or moving (shutil.move) directly into root_folder / {media_type}.
- Duplicate deduplication: skips copying duplicate external sources of the same file.
- Safe recycling via send2trash (Windows Recycle Bin).
- Real-time progress reporting and cancellation support.
"""

import os
import shutil
import threading
from pathlib import Path
from core.file_scanner import MediaFile

try:
    from send2trash import send2trash
    HAS_TRASH = True
except ImportError:
    HAS_TRASH = False


class CollectorEngine:
    @staticmethod
    def collect_files(
        files: list[MediaFile],
        root_folder: str,
        mode: str = "copy",  # 'copy' (default) or 'move' (cut)
        progress_callback=None,
        cancel_event: threading.Event = None,
    ) -> dict:
        """
        Collect external media files directly into root_folder / {media_type} / {filename}.
        Supports mode='copy' or mode='move'.
        """
        result = {
            'total': len(files),
            'mode': mode,
            'success_count': 0,
            'failed_count': 0,
            'skipped_count': 0,
            'errors': [],
            'processed_files': [],
        }

        root = Path(root_folder).resolve()
        total = len(files)
        copied_destinations: set[str] = set()

        for i, mf in enumerate(files, 1):
            if cancel_event and cancel_event.is_set():
                result['errors'].append("Operation cancelled by user.")
                break

            src = Path(mf.abs_path)
            if not src.exists():
                result['failed_count'] += 1
                err = f"Source not found: {mf.abs_path}"
                result['errors'].append(err)
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, err)
                continue

            # Determine destination path directly in root folder
            rel = mf.target_collect_rel_path if mf.target_collect_rel_path else f"{mf.media_type}/{src.name}"
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)

            dst_norm = str(dst).lower()

            # If this destination was already satisfied in this batch (duplicate file from separate source)
            if dst_norm in copied_destinations:
                result['skipped_count'] += 1
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, None)
                continue

            # Avoid re-copying if destination file exists with same size
            if dst.exists():
                try:
                    if dst.stat().st_size == src.stat().st_size:
                        result['skipped_count'] += 1
                        copied_destinations.add(dst_norm)
                        result['processed_files'].append((str(src), str(dst)))
                        if progress_callback:
                            progress_callback(i, total, mf.name, i / total, None)
                        continue
                    else:
                        # Collision with different file size -> add unique counter
                        stem = dst.stem
                        suffix = dst.suffix
                        counter = 1
                        while dst.exists():
                            dst = dst.parent / f"{stem}_{counter}{suffix}"
                            counter += 1
                except Exception:
                    pass

            # Perform Copy or Move (Cut)
            try:
                if mode == "move":
                    shutil.move(str(src), str(dst))
                else:
                    shutil.copy2(str(src), str(dst))

                copied_destinations.add(str(dst).lower())
                result['success_count'] += 1
                result['processed_files'].append((str(src), str(dst)))
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, None)
            except Exception as e:
                result['failed_count'] += 1
                action_name = "move" if mode == "move" else "copy"
                err = f"Failed to {action_name} {src.name}: {e}"
                result['errors'].append(err)
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, err)

        return result

    @staticmethod
    def delete_files(
        files: list[MediaFile],
        use_trash: bool = True,
        progress_callback=None,
        cancel_event: threading.Event = None,
    ) -> dict:
        """
        Safely move unused files to Windows Recycle Bin.
        """
        result = {
            'total': len(files),
            'deleted_count': 0,
            'failed_count': 0,
            'errors': [],
            'deleted_paths': [],
        }

        total = len(files)

        for i, mf in enumerate(files, 1):
            if cancel_event and cancel_event.is_set():
                result['errors'].append("Operation cancelled by user.")
                break

            target_path = mf.abs_path
            if not os.path.exists(target_path):
                result['failed_count'] += 1
                err = f"File not found: {target_path}"
                result['errors'].append(err)
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, err)
                continue

            try:
                if use_trash and HAS_TRASH:
                    send2trash(target_path)
                else:
                    os.remove(target_path)

                result['deleted_count'] += 1
                result['deleted_paths'].append(target_path)
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, None)
            except Exception as e:
                result['failed_count'] += 1
                err = f"Failed to delete {mf.name}: {e}"
                result['errors'].append(err)
                if progress_callback:
                    progress_callback(i, total, mf.name, i / total, err)

        return result
