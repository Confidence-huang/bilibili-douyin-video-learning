"""Run the real Qt window with explicit public test URLs. Never log their parameters."""
from pathlib import Path
import argparse
import time

from PySide6.QtCore import QTimer, QEventLoop
from PySide6.QtTest import QTest

from app import create, Window, Qt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("links", nargs="+")
    parser.add_argument("--mode", choices=["direct", "auto", "browser"], default="direct")
    args = parser.parse_args()
    output = Path("outputs/verification").resolve() / str(time.time_ns())
    output.mkdir(parents=True)
    print(output, flush=True)
    app = create()
    window = Window()
    window.show()
    app.processEvents()
    assert window.grab().save(str(output/"home.png"))
    window.directory.setText(str(output))
    window.mode.setCurrentIndex(window.mode.findData(args.mode))
    window.url.setText("\n".join(args.links))
    QTest.mouseClick(window.start, Qt.LeftButton)
    loop = QEventLoop()
    timer = QTimer()
    start = time.monotonic()
    saved = False

    def tick():
        nonlocal saved
        if not window.job:
            loop.quit()
            return
        if 20 <= window.bar.value() < 88 and not saved:
            saved = window.grab().save(str(output/"progress.png"))
        if time.monotonic()-start > 360 or window.start.text()=="继续下载":
            window.stop()

    timer.timeout.connect(tick)
    timer.start(100)
    loop.exec()
    timer.stop()
    app.processEvents()
    print(window.status.text(), flush=True)
    assert window.grab().save(str(output/"result.png"))
    assert len(window.files) == len(window.items) > 0
    assert all(Path(path).is_file() for path in window.files.values())
    assert window.play.isVisible() and window.bar.value()==100
    assert window.start.isEnabled() and not window.cancel.isVisible()
    window.close()


if __name__ == "__main__":
    main()
