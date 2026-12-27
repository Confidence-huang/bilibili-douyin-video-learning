"""Run with the extracted runtime, no system Python, Node, Qt or FFmpeg on PATH."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.executable).resolve().parent.parent
os.environ["PATH"] = os.path.join(os.environ["SystemRoot"], "System32")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import app
import browser
import engine
import shared

assert sys.flags.isolated
assert all(Path(m.__file__).is_relative_to(root) for m in (browser, app, shared.guest))
for name in ("ffmpeg", "ffprobe", "node"):
    path = Path(browser.executable(name))
    assert path.is_relative_to(root)
    subprocess.run([path, "-version" if name != "node" else "-v"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([sys.executable, "-B", "-m", "yt_dlp", "--version"], check=True)
qt = app.create()
window = app.Window()
window.show()
qt.processEvents()
assert window.isVisible() and app.VERSION in window.windowTitle()
assert shared.resolve_page([{"page": 2}], 2) == {"page": 2}
with tempfile.TemporaryDirectory() as directory:
    sample = Path(directory) / "sample.mp4"
    subprocess.run([browser.executable("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=160x120:rate=10", "-t", "1", "-c:v", "libx264", sample], check=True)
    assert engine.probe(sample, lambda: None)
window.close()
print("Portable UI, shared scripts, tools and media probe OK", app.VERSION)
