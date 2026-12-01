import re
import unittest

from threads_cli import i18n


class I18nTest(unittest.TestCase):
    def test_all_keys_in_all_langs(self):
        for key, entry in i18n._T.items():
            for lang in i18n.LANGS:
                self.assertTrue(entry.get(lang), (key, lang))
            self.assertEqual(set(entry) - set(i18n.LANGS), set(), key)
            names = {lang: set(re.findall(r"\{(\w*)\}", entry[lang])) for lang in i18n.LANGS}
            self.assertEqual(len({frozenset(v) for v in names.values()}), 1, (key, names))

    def test_plural_keys_paired(self):
        ones = [k for k in i18n._T if k.endswith("_one")]
        self.assertTrue(ones)
        for key in ones:
            self.assertIn(key[:-4] + "_other", i18n._T, key)

    def test_tn_picks_form(self):
        self.assertEqual(i18n.tn("p_count", "en", 1, n=1), "1 account")
        self.assertEqual(i18n.tn("p_count", "en", 2, n=2), "2 accounts")
        self.assertEqual(i18n.tn("p_count", "ko", 1, n=1), "1개 계정")

    def test_unknown_lang_falls_back_to_en(self):
        self.assertEqual(i18n.t("lang_name", "fr"), "English")

    def test_unknown_key_raises(self):
        with self.assertRaises(KeyError):
            i18n.t("nope", "en")

    def test_page_lang_fallbacks(self):
        def data(lang, **extra):
            d = {"accounts": {"a": {"lang": lang, "source": True}}}
            d.update(extra)
            return d
        self.assertEqual(i18n.page_lang(data("ko")), "ko")
        self.assertEqual(i18n.page_lang(data("ja")), "ja")
        self.assertEqual(i18n.page_lang(data("zh-Hant")), "zh-Hant")
        self.assertEqual(i18n.page_lang(data("zh-Hans")), "zh-Hant")
        self.assertEqual(i18n.page_lang(data("en-US")), "en")
        self.assertEqual(i18n.page_lang(data("fr")), "en")
        self.assertEqual(i18n.page_lang({"accounts": {"a": {"lang": "ko"}}}), "en")
        self.assertEqual(i18n.page_lang({}), "en")
        self.assertEqual(i18n.page_lang(data("ko", ui_lang="ja")), "ja")
        self.assertEqual(i18n.page_lang(data("ko", ui_lang="xx")), "ko")


if __name__ == "__main__":
    unittest.main()
