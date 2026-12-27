from unittest import TestCase
from providers import dy_media, bili_media, valid_cdn, Restricted
from browser import Problem


class MediaTests(TestCase):
    def test_works(self):
        example = dict(aweme_id="123",video=dict(duration=42230,width=720,height=1280,
            play_addr=dict(url_list=["https://v.example.douyinvod.com/sample.mp4"]),
            bit_rate=[dict(gear_name="high",play_addr=dict(width=1080,height=1920,
                url_list=["https://v.douyinvod.com/1080"]))]))
        choices = dy_media(example,"123")
        self.assertEqual(choices.duration,42.23)
        self.assertEqual(choices.choose(1080).size,1080)
        self.assertEqual(choices.choose(720).size,720)
        with self.assertRaises(Problem):
            dy_media(example,"456")
        self.assertFalse(valid_cdn("https://douyinvod.com.localhost/movie", "抖音"))

    def test_dash(self):
        data = dict(timelength=22000,dash=dict(
            video=[dict(width=1280,height=720,base_url="https://b.bilivideo.com/sample")],
            audio=[dict(base_url="https://a.bilivideo.com/sample")]))
        self.assertEqual(bili_media(data,"test").choose(0).size,720)
        with self.assertRaises(Restricted):
            bili_media(dict(data,is_preview=True),"test")
