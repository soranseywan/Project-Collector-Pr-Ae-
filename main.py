"""
main.py - Entry point for PrCollector.
"""

import sys
import os
import ctypes

# Force UTF-8 output on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Silence OpenCV and FFmpeg C-level stderr console warnings
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"
os.environ["AV_LOG_FORCE_NOCOLOR"] = "1"
os.environ["FFREPORT"] = "level=-8"



# Enable High DPI Awareness and Taskbar AppID on Windows
if sys.platform == 'win32':
    try:
        myappid = 'adobe.projectcollector.studio.1.0'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.app_window import PrCollectorApp


def main():
    app = PrCollectorApp()
    app.mainloop()


if __name__ == '__main__':
    main()
