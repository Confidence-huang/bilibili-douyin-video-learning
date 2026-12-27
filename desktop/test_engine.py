import http.server
import functools
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import browser
import engine


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Tests(unittest.TestCase):
    def test_ids(self):
        for base in ["https://youtu.be/", "https://www.youtube.com/shorts/",
                     "https://www.youtube.com/watch?v="]:
            self.assertEqual(browser.youtube_id(base+"YJNs1FGckpc"),"YJNs1FGckpc")
        self.assertIsNone(browser.youtube_id("https://fake.youtube.com/watch?v=YJNs1FGckpc"))
        self.assertEqual(engine.clean_name(".. /? CON"),"_CON")

    def test_cancel(self):
        def stop():
            raise engine.Cancelled("已取消")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(engine.Cancelled):
                engine.download("https://youtu.be/YJNs1FGckpc",Path(tmp),"auto",0,print,stop,stop)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_login(self):
        events = []
        def fake(job):
            events.append(job["action"])
            if job["action"]=="open":
                return dict(label="p2",wait=True)
            if job["action"]=="resume":
                return dict(label="p2",duration=10,title="sample")
            return dict(error="protected")
        with patch.object(browser,"call_browser",fake):
            with self.assertRaisesRegex(engine.Problem,"加密"):
                browser.capture("YJNs1FGckpc",Path.cwd(),print,lambda:None,lambda:events.append("confirm"))
        self.assertEqual(events,["open","confirm","resume","start","finish"])

    def test_quality_switch(self):
        def sample(args, check, on_line):
            for height in ("1080","720","1080"):
                on_line(height)
            return 0
        with patch.object(engine,"command",sample):
            for limit, result in [(0,720),(1080,720),(480,480)]:
                self.assertEqual(engine.output_resolution("sample",dict(height=1080),limit,None),result)

    def test_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(engine,"direct",side_effect=engine.Problem("offline")), patch.object(engine,"capture",side_effect=engine.Problem("browser")) as capture:
            with self.assertRaisesRegex(engine.Problem,"browser"):
                engine.download("https://youtu.be/YJNs1FGckpc",Path(tmp),"auto",1080,print,lambda:None,None)
            self.assertEqual(capture.call_args.args[0],"YJNs1FGckpc")

    def test_direct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "sample.mp4"
            subprocess.run([browser.executable("ffmpeg"),"-loglevel","error","-n",
                            "-f","lavfi","-i","testsrc2=size=1280x720:rate=24",
                            "-f","lavfi","-i","anullsrc","-t","2","-c:v","libx264",
                            "-c:a","aac",str(src)],check=True)
            server = http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=tmp))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                dest = root / "成片"
                dest.mkdir()
                url = f"http://127.0.0.1:{server.server_port}/sample.mp4"
                path,height = engine.download(url,dest,"direct",480,print,lambda:None,None)
                self.assertEqual(height,480)
                self.assertTrue(path.is_file())
                saved = path.read_bytes()
                new = engine.publish(src,dest,path.stem)
                self.assertNotEqual(path,new)
                self.assertEqual(saved,path.read_bytes())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
