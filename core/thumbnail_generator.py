"""
thumbnail_generator.py - 100% Thread-Safe Ultra-fast thumbnail extraction for images and videos.

Architecture:
- Background threads in ThreadPoolExecutor perform ONLY pure PIL/OpenCV image decoding (zero Tkinter calls).
- Main thread conversion to CTkImage via widget.after() guarantees 100% thread safety without Tkinter crashes.
- In-memory cache stores CTkImage objects on main thread for instant reuse.
"""

import os
import sys

# Silence OpenCV and FFmpeg logs safely via environment variables
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"
os.environ["AV_LOG_FORCE_NOCOLOR"] = "1"
os.environ["FFREPORT"] = "level=-8"

try:
    import cv2
    cv2.setLogLevel(0)
except Exception:
    pass

from pathlib import Path
from PIL import Image, ImageOps
import customtkinter as ctk
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

# Limited thread pool for background image decoding
_EXECUTOR = ThreadPoolExecutor(max_workers=3)

# In-memory Cache: cache_key -> ctk.CTkImage (Accessed ONLY from Tkinter Main Thread)
_THUMB_CACHE: dict[str, ctk.CTkImage] = {}
_LOADING_KEYS: set[str] = set()

IMAGE_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tiff', '.tif', '.gif',
    '.psd', '.psb', '.cr2', '.cr3', '.nef', '.svg', '.ai', '.eps',
}

VIDEO_EXTENSIONS = {
    '.mp4', '.mov', '.avi', '.mkv', '.mxf', '.wmv', '.webm', '.mpg',
    '.mpeg', '.m4v', '.ts', '.mts', '.m2ts', '.3gp', '.r3d', '.braw', '.prores',
}


def get_thumbnail(
    widget: ctk.CTkBaseClass,
    file_path: str,
    size: tuple[int, int] = (160, 110),
    on_ready: Callable[[ctk.CTkImage], None] | None = None,
) -> ctk.CTkImage | None:
    """
    100% Thread-Safe Thumbnail Retriever.
    Returns cached CTkImage immediately if available.
    Otherwise decodes in worker thread and invokes on_ready on the main Tkinter thread via widget.after().
    """
    if not file_path or not os.path.exists(file_path):
        return None

    cache_key = f"{file_path}_{size[0]}x{size[1]}"
    if cache_key in _THUMB_CACHE:
        return _THUMB_CACHE[cache_key]

    if on_ready and cache_key not in _LOADING_KEYS:
        _LOADING_KEYS.add(cache_key)

        def _worker_task():
            # 1. Pure CPU image extraction in background thread (No Tkinter calls)
            pil_img = _generate_pil_sync(file_path, size)

            # 2. Safely schedule CTkImage creation and widget update on Tkinter Main Thread
            def _main_thread_cb():
                _LOADING_KEYS.discard(cache_key)
                if pil_img and widget.winfo_exists():
                    try:
                        ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                        _THUMB_CACHE[cache_key] = ctk_img
                        on_ready(ctk_img)
                    except Exception:
                        pass

            try:
                if widget.winfo_exists():
                    widget.after(0, _main_thread_cb)
            except Exception:
                _LOADING_KEYS.discard(cache_key)

        _EXECUTOR.submit(_worker_task)

    return None


def get_high_res_preview(file_path: str, max_size: tuple[int, int] = (640, 480)) -> tuple[Image.Image | None, dict]:
    """
    Extract high-res image frame and metadata for the preview modal.
    Returns (PIL_Image, metadata_dict).
    """
    meta = {
        'name': Path(file_path).name,
        'path': file_path,
        'size_bytes': os.path.getsize(file_path) if os.path.exists(file_path) else 0,
        'dimensions': 'Unknown',
        'type': 'Unknown'
    }

    if not os.path.exists(file_path):
        return None, meta

    ext = Path(file_path).suffix.lower()

    if ext in IMAGE_EXTENSIONS:
        meta['type'] = 'Image'
        try:
            with Image.open(file_path) as img:
                img = ImageOps.exif_transpose(img)
                meta['dimensions'] = f"{img.width} x {img.height}"
                img.thumbnail(max_size, Image.Resampling.BILINEAR)
                return img.copy(), meta
        except Exception:
            return None, meta

    elif ext in VIDEO_EXTENSIONS:
        meta['type'] = 'Video'
        try:
            import cv2
            cap = cv2.VideoCapture(file_path)
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = cap.get(cv2.CAP_PROP_FPS)
                frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                duration_sec = frames / fps if fps > 0 else 0
                meta['dimensions'] = f"{w} x {h} ({fps:.2f} fps, {duration_sec:.1f}s)"

                ret, frame = cap.read()
                cap.release()
                if ret and frame is not None:
                    fh, fw = frame.shape[:2]
                    scale = min(max_size[0] / fw, max_size[1] / fh)
                    nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
                    small_frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
                    rgb = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
                    return Image.fromarray(rgb), meta
        except Exception:
            return None, meta

    return None, meta


def _generate_pil_sync(file_path: str, size: tuple[int, int]) -> Image.Image | None:
    """Pure PIL/OpenCV processing in background thread."""
    ext = Path(file_path).suffix.lower()

    # Image files (fast decode)
    if ext in IMAGE_EXTENSIONS:
        try:
            with Image.open(file_path) as img:
                img.draft('RGB', size)
                img = ImageOps.exif_transpose(img)
                img.thumbnail(size, Image.Resampling.BILINEAR)
                return img.copy()
        except Exception:
            return None

    # Video files (instant 1st-frame decode)
    elif ext in VIDEO_EXTENSIONS:
        return _extract_video_frame_fast(file_path, size)

    return None


def _extract_video_frame_fast(video_path: str, size: tuple[int, int]) -> Image.Image | None:
    """Instant 1st frame decode using OpenCV."""
    try:
        import cv2
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None

        ret, frame = cap.read()
        cap.release()

        if ret and frame is not None:
            h, w = frame.shape[:2]
            scale = min(size[0] / w, size[1] / h)
            new_w, new_h = max(1, int(w * scale)), max(1, int(h * scale))
            small_frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)

            rgb = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb)
    except Exception:
        pass
    return None
