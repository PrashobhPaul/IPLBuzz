import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_budget import Budget


class BudgetTest(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "b.json")

    def test_stops_at_the_daily_limit_and_survives_restarts(self):
        b = Budget("x", 3, self.path, today="2027-03-20")
        self.assertTrue(b.spend(2)); b.save()
        b = Budget("x", 3, self.path, today="2027-03-20")
        self.assertEqual(b.left, 1)
        self.assertFalse(b.spend(2)); self.assertEqual(b.left, 1)     # a refused spend reserves nothing
        self.assertTrue(b.spend()); self.assertFalse(b.spend())

    def test_a_new_day_starts_a_new_budget(self):
        b = Budget("x", 3, self.path, today="2027-03-20"); b.spend(3); b.save()
        self.assertEqual(Budget("x", 3, self.path, today="2027-03-21").left, 3)

    def test_each_api_has_its_own_budget(self):
        a = Budget("a", 1, self.path, today="2027-03-20"); a.spend(); a.save()
        self.assertEqual(Budget("b", 5, self.path, today="2027-03-20").left, 5)


if __name__ == "__main__":
    unittest.main()
