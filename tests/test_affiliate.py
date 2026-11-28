import json, os, sys, unittest, datetime as dt
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import affiliate, rakuten, threads

FIX = os.path.join(os.path.dirname(__file__), "rakuten_fixture.json")
CFG = affiliate.load_cfg()
ITEMS = [rakuten.normalize(x) for x in json.load(open(FIX, encoding="utf-8"))["Items"]]

class T(unittest.TestCase):
    def test_normalize_v1_wrapper(self):
        self.assertEqual(rakuten.normalize({"Item": {"itemCode": "a", "itemName": "n", "itemPrice": 100, "affiliateUrl": "u"}})["url"], "u")
    def test_pick_filters(self):
        it = affiliate.pick(ITEMS, CFG, [])
        self.assertEqual(it["code"], "shop:anatomy-1")            # サプリ・レビュー不足・高額・リンクなしは除外される
    def test_pick_cooldown(self):
        h = [{"date": dt.date.today().isoformat(), "code": "shop:anatomy-1"}]
        self.assertIsNone(affiliate.pick(ITEMS, CFG, h))
    def test_check_text_rules(self):
        self.assertTrue(affiliate.check_text("これは治る商品です", CFG))
        self.assertTrue(affiliate.check_text("【PR】日本一の商品 広告", CFG))
        self.assertFalse(affiliate.check_text("【PR】解剖学の図譜です。※アフィリエイト広告を含みます", CFG))
        self.assertTrue(any("PR" in e for e in affiliate.check_text("広告 解剖学", CFG)))
    def test_compose_has_disclosure_and_fits(self):
        t = affiliate.compose(ITEMS[0], "解剖学の実習前に、図で確認したい人向けの一冊です。", CFG)
        self.assertEqual(affiliate.check_text(t, CFG), [])
        self.assertIn(ITEMS[0]["url"], t); self.assertLessEqual(len(t), affiliate.MAX_LEN)
    def test_llm_banned_phrase_falls_back(self):
        calls = []
        def bad_llm(s, u, m=300): calls.append(1); return "飲めば必ず効果が出る最強の一冊です。これで絶対に合格できます。"
        self.assertEqual(affiliate.make_intro(ITEMS[0], CFG, llm=bad_llm), "")   # 3回とも不合格 → 紹介文なしの定型文
        self.assertEqual(len(calls), 3)
    def test_llm_good(self):
        good = lambda s, u, m=300: "解剖学の実習前の予習や、図でのおさらいに使いやすそうな図譜です。"
        self.assertTrue(affiliate.make_intro(ITEMS[0], CFG, llm=good))
    def test_prepare_end_to_end_with_fixture(self):
        good = lambda s, u, m=300: "解剖学の実習前の予習や、図でのおさらいに使いやすそうな図譜です。"
        affiliate.prepare(fixture=FIX, llm=good)
        p = json.load(open(os.path.join(affiliate.OUT, "post.json"), encoding="utf-8"))
        self.assertFalse(p["skip"]); self.assertIn("【PR】", p["text"]); self.assertEqual(p["link"], ITEMS[0]["url"])
    def test_threads_two_step_and_token_not_leaked(self):
        env = {"THREADS_USER_ID": "123", "THREADS_ACCESS_TOKEN": "SECRET-TOKEN"}
        with mock.patch.dict(os.environ, env), mock.patch("time.sleep"), mock.patch("requests.post") as post:
            post.side_effect = [mock.Mock(status_code=200, json=lambda: {"id": "c1"}), mock.Mock(status_code=200, json=lambda: {"id": "m1"})]
            self.assertEqual(threads.post_text("本文", "https://x"), "m1")
            self.assertTrue(post.call_args_list[0][0][0].endswith("/123/threads"))
            self.assertTrue(post.call_args_list[1][0][0].endswith("/123/threads_publish"))
            self.assertEqual(post.call_args_list[0][1]["data"]["link_attachment"], "https://x")
        with mock.patch.dict(os.environ, env), mock.patch("requests.post") as post:
            post.return_value = mock.Mock(status_code=400, text="bad SECRET-TOKEN")
            with self.assertRaises(RuntimeError) as cm: threads.post_text("本文")
            self.assertNotIn("SECRET-TOKEN", str(cm.exception))
    def test_rakuten_sends_key_in_header_not_url(self):
        env = {"RAKUTEN_APP_ID": "app-uuid", "RAKUTEN_ACCESS_KEY": "pk_secret", "RAKUTEN_AFFILIATE_ID": "aff"}
        with mock.patch.dict(os.environ, env), mock.patch("time.sleep"), mock.patch("requests.get") as get:
            get.return_value = mock.Mock(status_code=200, json=lambda: {"Items": [{"itemCode": "a", "itemName": "n", "itemPrice": 1, "affiliateUrl": "u"}]})
            items = rakuten.search("解剖学", {"referer": "https://example.com"})
            kw = get.call_args[1]; self.assertEqual(kw["headers"]["accessKey"], "pk_secret"); self.assertNotIn("accessKey", kw["params"])
            self.assertEqual(kw["headers"]["Referer"], "https://example.com"); self.assertEqual(len(items), 1)
    def test_rakuten_error_raises(self):
        env = {"RAKUTEN_APP_ID": "a", "RAKUTEN_ACCESS_KEY": "k", "RAKUTEN_AFFILIATE_ID": "f"}
        with mock.patch.dict(os.environ, env), mock.patch("time.sleep"), mock.patch("requests.get") as get:
            get.return_value = mock.Mock(status_code=400, json=lambda: {"error": "wrong_parameter", "error_description": "accessKey must be present"})
            with self.assertRaises(RuntimeError): rakuten.search("x", {})
if __name__ == "__main__": unittest.main(verbosity=2)
