from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtTest import QTest
from app import Window,create,Qt
from browser import Problem
import time


class WindowChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create()

    def setUp(self):
        self.w = Window()
        self.w.show()
        self.w.url.setText("https://youtu.be/YJNs1FGckpc")

    def tearDown(self):
        if self.w.job:
            self.w.stop()
            self.wait(lambda:not self.w.job)
        self.w.close()

    def wait(self, cond):
        for _ in range(200):
            QTest.qWait(20)
            if cond():
                return
        self.fail("window did not respond")

    def test_login_flow(self):
        def task(url, directory, mode, cap, update, check, confirm):
            self.assertEqual((mode,cap),("auto",1080))
            update(1,"start")
            confirm()
            return Path(__file__),720
        with patch("app.download",task):
            self.w.start.click()
            self.wait(lambda:self.w.start.text()=="继续下载")
            self.assertIn("登录", self.w.status.text())
            self.w.start.click()
            self.wait(lambda:not self.w.job)
            self.assertTrue(self.w.play.isVisible())
            self.assertIn("720p",self.w.status.text())

    def test_cancel_during_transfer(self):
        def task(url, directory, mode, cap, update, check, confirm):
            update(42,"transfer")
            while True:
                check()
                time.sleep(.02)
        with patch("app.download",task):
            self.w.start.click()
            self.wait(lambda:self.w.bar.value()==42)
            QTest.mouseClick(self.w.cancel,Qt.LeftButton)
            self.wait(lambda:not self.w.job)
            self.assertIn("取消",self.w.status.text())
            self.assertTrue(self.w.start.isEnabled())

    def test_batch_retry(self):
        seen=[]
        def task(url,directory,mode,cap,update,check,confirm):
            seen.append(url)
            if len(seen)==2:
                raise Problem("登录验证")
            return Path(__file__),720
        self.w.url.setText("BV1dMtqzSE1y?p=2\nhttps://youtu.be/YJNs1FGckpc\n"
                           "https://www.douyin.com/video/7696473323475176739")
        self.w.mode.setCurrentIndex(1)
        with patch("app.download",task):
            self.w.start.click()
            self.wait(lambda:not self.w.job)
            self.assertEqual(len(self.w.files),2)
            self.assertEqual(len(self.w.failed_items),1)
            self.w.retry.click()
            self.wait(lambda:not self.w.job)
            self.assertEqual(seen[1],seen[3])
            self.assertEqual(len(self.w.files),3)
            self.assertEqual(len(self.w.failed_items),0)

    def test_select_part(self):
        from sites import parse
        self.w.url.setText("BV1dMtqzSE1y")
        data=(parse("BV1dMtqzSE1y"),[dict(page=1,part="first"),dict(page=2,part="second")],[720],"")
        with patch("app.inspect_source",return_value=data):
            self.w.inspect.click()
            self.wait(lambda:not self.w.job)
            self.assertTrue(self.w.parts.isVisible())
            self.w.parts.setCurrentIndex(1)
            self.assertTrue(self.w.inputs()[0].endswith("?p=2"))
            self.assertNotIn("已检测",self.w.quality.itemText(self.w.quality.findData(720)))

    def test_invalid(self):
        self.w.url.setText("bad link")
        self.w.start.click()
        self.wait(lambda:not self.w.job)
        self.assertIn("https",self.w.status.text())
        self.assertFalse(self.w.play.isVisible())
