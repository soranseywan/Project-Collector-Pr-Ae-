"""
build_app.py - Automated PyInstaller Build Script for Project Collector.
"""

import os
import shutil
import subprocess
import sys
import customtkinter

base_dir = os.path.dirname(os.path.abspath(__file__))
assets_dir = os.path.join(base_dir, 'assets')
ctk_dir = os.path.dirname(customtkinter.__file__)

# Prepare PyInstaller command arguments
# On Windows, add-data format is "source;destination"
cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onedir",
    "--windowed",
    "--name=Project Collector",
    f"--icon={os.path.join(assets_dir, 'icon.ico')}",
    f"--add-data={assets_dir};assets",
    f"--add-data={ctk_dir};customtkinter",
    "--collect-all=customtkinter",
    "--hidden-import=PIL",
    "--hidden-import=PIL.Image",
    "--hidden-import=PIL.ImageTk",
    "--hidden-import=windnd",
    "--hidden-import=cv2",
    "main.py"
]

print("Building Project Collector...")
print("Command:", " ".join(cmd))
res = subprocess.run(cmd, cwd=base_dir)
if res.returncode == 0:
    print("\n[SUCCESS] Project Collector built successfully!")
    print(f"Output folder: {os.path.join(base_dir, 'dist', 'Project Collector')}")
    print(f"Executable: {os.path.join(base_dir, 'dist', 'Project Collector', 'Project Collector.exe')}")
else:
    print("\n[ERROR] Build failed with code", res.returncode)
    sys.exit(res.returncode)
