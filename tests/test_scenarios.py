import unittest

from tests import support  # noqa: F401
from config import DISCIPLINES, LEVELS, MODES
from scenarios import SCENARIOS


class ScenarioTests(unittest.TestCase):
    def test_every_scenario_is_consistent_with_the_app_configuration(self):
        for sc in SCENARIOS:
            with self.subTest(title=sc.title):
                self.assertIn(sc.discipline, DISCIPLINES)
                self.assertIn(sc.level, LEVELS)
                self.assertIn(sc.mode, MODES)
                self.assertTrue(sc.steps and all(step.strip() for step in sc.steps))

    def test_scenarios_cover_all_modes_and_the_context_test(self):
        self.assertEqual({sc.mode for sc in SCENARIOS}, set(MODES))
        self.assertTrue(any(len(sc.steps) >= 2 for sc in SCENARIOS))

    def test_scenarios_span_several_disciplines(self):
        self.assertGreaterEqual(len({sc.discipline for sc in SCENARIOS}), 6)


if __name__ == "__main__":
    unittest.main()
