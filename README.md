<p align="center">
  <img src="assets/icon.png" width="140" height="140" alt="Project Collector Logo" />
</p>

<h1 align="center">Project Collector</h1>

<p align="center">
  <b>Smart Media Collector & Cleaner for Adobe Premiere Pro & After Effects</b><br>
  Consolidate external assets, eliminate wasted disk space, and safely protect your video production media.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white" alt="Platform" />
  <img src="https://img.shields.io/badge/Adobe%20Premiere%20Pro-PR-9999FF?logo=adobe-premiere-pro&logoColor=white" alt="Premiere Pro" />
  <img src="https://img.shields.io/badge/Adobe%20After%20Effects-AE-9999FF?logo=adobe-after-effects&logoColor=white" alt="After Effects" />
  <img src="https://img.shields.io/badge/License-MIT-amber.svg" alt="License" />
  <img src="https://img.shields.io/badge/Release-v1.0.0-f59e0b" alt="Release" />
</p>

---

## 🚀 Download Ready-to-Run Executable (No Python Required)

[![Download for Windows](https://img.shields.io/badge/⬇_Download_Latest_Release-Windows_64--bit_(83_MB)-f59e0b?style=for-the-badge)](https://github.com/soranseywan/Project-Collector-Pr-Ae-/releases/download/v1.0.0/Project-Collector-v1.0.0-Windows.zip)

1. **[Download Project-Collector-v1.0.0-Windows.zip](https://github.com/soranseywan/Project-Collector-Pr-Ae-/releases/download/v1.0.0/Project-Collector-v1.0.0-Windows.zip)**
2. Extract the zip folder anywhere on your PC.
3. Double-click `Project Collector.exe` to launch immediately!

---

## ✨ Key Features

- **🎬 Multi-Project Discovery**: Automatically detects all `.prproj` (Premiere Pro) and `.aep` / `.aepx` (After Effects) project files in your directory tree.
- **🛡️ 100% Asset Protection**:
  - Deep binary scanner for RIFX After Effects project files (ASCII, UTF-8, UTF-16LE, UTF-16BE).
  - Preserves all Dynamic Link comps, Mogrts, 3D assets, image sequences, and audio layers.
  - 1-Click **Folder Protection Shield (`🛡️`)** in sidebar to lock entire directories from cleanup.
- **📥 Smart External Asset Collection**:
  - Finds files stored outside the project folder (Desktop, Downloads, other drives).
  - Copies or Moves (Cuts) external files directly into organized subfolders (`Video/`, `Audio/`, `Image/`).
- **👥 Intelligent Duplicate Detection**: Detects identical media across multiple locations (stem length > 15 chars) and keeps a single clean reference.
- **⚡ 1-Click Smart Clean & Collect**: Simultaneously cleans unreferenced junk and gathers all external footage in one click.
- **🎨 Dynamic 3-Theme Switcher (Live Re-Skin)**:
  - 🎬 **DaVinci Gold**: Cinema Amber & Metallic Gold on deep Obsidian.
  - 🌟 **Creative Studio**: Adobe Modern Indigo / Violet & Premiere Orange.
  - ⚡ **Cyber Emerald**: Slate Dark & Neon Mint / Cyan.
- **👁️ Spacebar Quick Look**: Press `Space` or double-click to instantly preview videos, audio waveforms, and high-resolution images.
- **⚡ 60fps High Performance Grid**: Chunked batch rendering handles 10,000+ files smoothly with zero lag.

---

## 📸 Workflow Overview

```
1. Drag & Drop Project Folder / .prproj / .aep
       │
       ▼
2. Multi-Project Analysis (Premiere & After Effects)
       │
       ├── 📥 External Files   ➜ Copy or Move into Project Subfolders
       ├── 🔒 Protected Files  ➜ Referenced by Sequences/Compositions (Untouched)
       ├── 🗑 Unused Files     ➜ Safely Move to Recycle Bin / Delete
       └── 👥 Duplicate Files  ➜ Consolidated to prevent redundant copies
```

---

## 🛠️ Running from Source (Development)

### Requirements
- Python 3.10+
- Windows 10 / 11

### Setup
```bash
# Clone the repository
git clone https://github.com/soranseywan/Project-Collector-Pr-Ae-.git
cd Project-Collector-Pr-Ae-

# Install dependencies
pip install -r requirements.txt

# Run application
python main.py
```

### Build Standalone Executable
```bash
python build_app.py
```

---

## 📄 License
Released under the [MIT License](LICENSE).
