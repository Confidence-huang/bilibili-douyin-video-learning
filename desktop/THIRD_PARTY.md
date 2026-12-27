# Windows distribution notices

The application source is provided under Apache-2.0. The archive includes
separately licensed dependencies. See components.txt for the exact versions
and the runtime/Lib/site-packages metadata directories for Python notices.

* [CPython](https://www.python.org/downloads/source/) is packaged from
  [python-build-standalone](https://github.com/astral-sh/python-build-standalone)
  with the PSF license in runtime/LICENSE.txt.
* [Qt](https://download.qt.io/archive/qt/6.12/6.12.1/submodules/) and
  [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/)
  6.12.1, copyright The Qt Company Ltd and contributors, are used under LGPLv3.
  See LGPL-3.0.txt and the accompanying GPLv3 text. Qt, PySide6 and Shiboken
  are dynamically loaded and may be replaced with compatible modified builds
  under runtime/Lib/site-packages. Reverse engineering to debug such changes
  is permitted. Source tags [qtbase](https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.12.1)
  and [pyside-setup](https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.12.1).
* [Node.js](https://nodejs.org/dist/) is invoked as a separate executable.
  See node-LICENSE.txt for MIT and bundled notices.
* FFmpeg and FFprobe are independent command-line programs distributed
  under GPLv3. See ffmpeg-GPL.txt, [FFmpeg sources](https://github.com/FFmpeg/FFmpeg/tree/aa9f7a5289),
  [build recipes and dependency sources](https://github.com/FFmpeg-Builds/FFmpeg-Builds)
  and [binary release](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-12-27-12-42).
  The archive includes unmodified tools and shared libraries from that build.
* yt-dlp is run via the Python module entry point in a separate process.
  Python packages include their upstream license documents and links to source
  distributions. No browser, profile, account data or downloaded video is bundled.
