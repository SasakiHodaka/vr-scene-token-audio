import importlib.util
from pathlib import Path
import unittest

MODULE_PATH = Path(__file__).parents[1] / "scene_quota.py"
spec = importlib.util.spec_from_file_location("scene_quota", MODULE_PATH)
quota = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quota)


class SceneQuotaTests(unittest.TestCase):
    def test_boundary_message_exits_without_switch_advice(self):
        import contextlib
        import io
        for remaining, elapsed, should_exit in ((10,300,True),(11,300,False),(11,0,False)):
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                quota.main(["--remaining",str(remaining),"--elapsed",str(elapsed)])
            message=output.getvalue()
            if should_exit:
                self.assertIn("通常運転を終了",message)
                self.assertNotIn("切替",message)
            else:
                self.assertNotIn("通常運転を終了",message)
    def test_implicit_remaining_counts_elapsed_consumption_once(self):
        for rates, elapsed, expected in [([], 0, 0), ([], 300, 0), ([15], None, 0),
                                         ([15, 50], None, 0)]:
            self.assertAlmostEqual(quota.calculate(rates, None, elapsed)[3], expected)

    def test_reported_remaining_overrides_completed_costs(self):
        self.assertEqual(quota.calculate([15, 50, 25, 10], 7, None)[3], 7)

    def test_reserve_boundary_is_ten_percent(self):
        self.assertEqual(quota.RESERVE, 10.0)

    def test_default_elapsed_after_completed_stages(self):
        elapsed, rows, forecast, predicted = quota.calculate([24.0], 80.0, None)
        self.assertEqual(elapsed, 45.0)
        self.assertEqual(rows[0]["区分"], "実測")
        self.assertEqual(rows[1]["区分"], "推計")
        self.assertAlmostEqual(forecast, 50 + 25 + 10)
        self.assertAlmostEqual(predicted, -5)

    def test_partial_stage_projection(self):
        elapsed, rows, forecast, predicted = quota.calculate([], 100, 7.5)
        self.assertEqual(elapsed, 7.5)
        self.assertAlmostEqual(rows[0]["今後消費_pct"], 12.5)
        self.assertAlmostEqual(forecast, 12.5 + 50 + 25 + 10)
        self.assertAlmostEqual(predicted, 2.5)

    def test_reject_elapsed_before_completed(self):
        with self.assertRaises(ValueError):
            quota.calculate([20], 90, 14)

    def test_reject_invalid_ranges(self):
        for rates, remaining, elapsed in [([-1], 50, 15), ([101], 50, 15), ([], 101, 0), ([], 50, 301)]:
            with self.subTest(rates=rates, remaining=remaining, elapsed=elapsed):
                with self.assertRaises(ValueError):
                    quota.calculate(rates, remaining, elapsed)


if __name__ == "__main__":
    unittest.main()
