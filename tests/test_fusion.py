"""Regression checks for the interaction between site trust and DOM signals."""
import unittest
from unittest.mock import patch

import numpy as np

from src.predict import predict_hybrid_url_and_html
from src.evaluate_url_html_fusion import compare, select_weight


class FusionTests(unittest.TestCase):
    @patch("src.predict.load_best_model", return_value={"meta_learner": None, "optimal_threshold": .635})
    @patch("src.predict._predict_with_hybrid_artifact", return_value=(.80, {}))
    def test_whitelist_override(self, *_):
        url = "https://www.google.com/"
        trusted = predict_hybrid_url_and_html(url, html_extra={"HiddenIframes": 1})
        self.assertTrue(trusted["whitelisted"])
        self.assertEqual(trusted["verdict"], "safe")
        for extra, enabled in [({"CrossDomainPasswordForms": 1}, True), ({"HiddenIframes": 1}, False)]:
            result = predict_hybrid_url_and_html(url, html_extra=extra, use_whitelist=enabled)
            self.assertTrue(result["whitelist_matched"])
            self.assertFalse(result["whitelisted"])
            self.assertEqual(result["url_score"], 80)
            self.assertEqual(result["verdict"], "phishing")
            self.assertFalse(any("已通過防偽" in line for line in result["reasons"]))

    def test_first_stage_is_irreversible(self):
        y = np.array([0, 1, 0, 1])
        u = np.array([.55, .45, .40, .90])
        h = np.array([0., 1., 1., .80])
        w, grid = select_weight(y, u, h, 42)
        self.assertEqual(len(grid), 21)
        results = {r["model"]: r for r in compare(y, u, h, w, 42)}
        self.assertEqual(results["Fixed65"]["fixed_FP"], 1)
        stage = results["TwoStage65"]
        self.assertEqual((stage["fixed_FP"], stage["fixed_FN"], stage["new_FP"]), (0, 1, 1))
        self.assertEqual(stage["FP"], 2)


if __name__ == "__main__":
    unittest.main()
