# YT Clipper

A lightweight, dark-mode desktop app for downloading full YouTube videos or specific timestamp clips using `yt-dlp` and `ffmpeg`. Works on **Windows** and **macOS**.

## Features
- **Full Video or Timestamp Clips:** Toggle timestamps on to clip a specific `[Start]` – `[End]` range, or leave off to download the full video.
- **Fast Stream-Copy (`--fast`):** Enabled by default for near-instant clipping without re-encoding.
- **Resolution Selector:** Choose `Best`, `1080p`, `720p`, `480p`, or `360p`.
- **Custom File Name:** Optionally set a custom output filename (defaults to the YouTube title).
- **History Tab:** Tracks downloaded files, sizes, directories, and links (double-click any row to open its folder).
- **Built-in Updater:** Check for and install updates for **YT Clipper**, `yt-dlp`, and `ffmpeg` directly from the **Update** tab.
- **Auto Start Menu Shortcut (Windows):** Automatically creates a **YT Clipper** Start Menu shortcut on first launch.

## Requirements
- **Python 3.10+** (includes `tkinter`)
- `yt-dlp` and `ffmpeg` *(if not installed, open the **Update** tab in the app and click **Check for Updates** → **Download & Install Updates**)*

## Download

[![Download YT Clipper (ZIP)](https://img.shields.io/badge/Download-YT%20Clipper%20(.zip)-4f8ff7?style=for-the-badge&logo=python&logoColor=white)](https://github.com/kyky2005/YT-Clipper/archive/refs/heads/main.zip)

*(Or right-click [yt_clipper_app.pyw](https://github.com/kyky2005/YT-Clipper/raw/main/yt_clipper_app.pyw) → **Save Link As...** to save just the app file.)*

## Quick Start
1. Download `yt_clipper_app.pyw` from this repository.
2. **Windows:** Double-click `yt_clipper_app.pyw` to launch (no terminal window). On first run, it automatically adds **YT Clipper** to your Start Menu so you can open it from Windows Search.
3. **macOS:** Run:
   ```bash
   python3 yt_clipper_app.pyw
   ```
