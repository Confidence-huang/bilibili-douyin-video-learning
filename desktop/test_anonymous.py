import json
from unittest import TestCase
from unittest.mock import Mock, patch, MagicMock
import providers
import sites
from browser import Problem
import engine


class Anonymous(TestCase):
    def test_public_resolution(self):
        item = dict(aweme_id="7696473323475176739",desc="lesson",
                    video=dict(duration=237239,play_addr={"uri":"example"}))
        data = {"loaderData":{"video":{"videoInfoRes":{"item_list":[item]}}}}
        page = Mock(content=("window._ROUTER_DATA = "+json.dumps(data)).encode())
        visitor = MagicMock()
        visitor.__enter__.return_value.get.return_value = page
        with patch.object(providers.guest,"get_ttwid",return_value=None), \
             patch.object(providers.guest,"create_public_session",return_value=visitor), \
             patch.object(providers.guest,"choose_play_url",return_value={
                 "ratio":"720p","probe":{"final_url":"https://v.douyinvod.com/lesson"}}) as pick:
            info=providers.dy_public(sites.parse(item["aweme_id"]),720)
            self.assertEqual(info.duration,237.239)
            self.assertEqual(pick.call_args.args[1],"720p")
            with self.assertRaises(Problem):
                providers.dy_public(sites.parse("1234567890123456789"))

    def test_hard_stop(self):
        with patch.object(engine,"dy_public",side_effect=providers.Restricted("私密")), \
             patch.object(engine,"direct") as direct,patch.object(engine,"assist") as assist:
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(providers.Restricted):
                    engine.download("7696473323475176739",Path(d),"auto",1080,print,lambda:None,None)
                direct.assert_not_called()
                assist.assert_not_called()

    def test_portrait(self):
        def run(args, check, on_line):
            on_line("720,1280")
            return 0
        with patch.object(engine,"command",run):
            self.assertIsNone(engine.output_resolution("sample",dict(width=720,height=1280),1080,None))
            self.assertEqual(engine.output_resolution("sample",dict(width=720,height=1280),480,None),480)
