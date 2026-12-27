from unittest import TestCase
from unittest.mock import patch, Mock
import sites
from browser import Problem


class Parsing(TestCase):
    def test_batch(self):
        values = sites.split_input("1. 复制打开抖音 https://v.douyin.com/demo/，讲解\n"
                                   "BV1dMtqzSE1y?p=2\nhttps://youtu.be/YJNs1FGckpc?si=test\n"
                                   "https://www.douyin.com/?modal_id=7696473323475176739")
        items = list(map(sites.parse,values))
        self.assertEqual([x.site for x in items],["抖音","B 站","YouTube","抖音"])
        self.assertTrue(items[0].short)
        self.assertEqual(items[1].part,2)
        self.assertEqual(items[-1].key,"7696473323475176739")
        self.assertNotIn("si=",items[2].url)

    def test_input(self):
        for part in ("-1","0","1&p=2","","xx"):
            with self.assertRaises(Problem):
                sites.parse("https://www.bilibili.com/video/BV1dMtqzSE1y?p="+part)
        self.assertEqual(sites.parse("https://douyin.com.evil.com/video/123").site,sites.OTHER)
        with self.assertRaises(Problem):
            sites.parse("https://www.youtube.com@fake.com/")

    def test_exact(self):
        response = Mock()
        response.json.return_value = {"data":[{"page":1}]}
        with patch("sites.requests.get",return_value=response):
            with self.assertRaises(Problem):
                sites.pages(sites.parse("BV1dMtqzSE1y?p=2"))
            self.assertEqual(sites.pages(sites.parse("av123")),[{"page":1}])
