import unittest
from src.predict import predict_single_url, predict_hybrid_url_and_html
from src.homepage import homepage
import pandas as pd


class HomepageTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(homepage("https://www.example.org/"),"example.org/")
        for tail in ["/login","/?x","/#test",":123","@evil.test/path"]:
            self.assertIsNone(homepage("https://example.org"+tail))

    def test_explanation(self):
        r = predict_single_url("https://example.org/", use_whitelist=False)
        self.assertTrue(any("LightGBM" in s for s in r["reasons"]))
        self.assertFalse(any("✅" in s for s in r["reasons"]))
        self.assertIn("門檻",r["reasons"][0])

    def test_warning(self):
        url = "https://" + pd.read_csv("outputs/homepage_test.csv").url.iloc[437]
        self.assertEqual(predict_single_url(url)["verdict"],"suspicious")
        self.assertEqual(predict_hybrid_url_and_html(url,html_extra={"HiddenIframes":0})["verdict"],"suspicious")
        r = predict_hybrid_url_and_html(url,html_extra={"CrossDomainPasswordForms":1})
        self.assertEqual(r["verdict"],"phishing")
        self.assertFalse(r["homepage_warning"])
