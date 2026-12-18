import unittest

from jobtuiner.filters import FilterRules, classify_title, evaluate_job, evaluate_location

CFG = {
    "general": {"max_age_days": 45},
    "filters": {
        "role_families": ["swe", "devops", "linux"],
        "onsite_cities": ["mumbai", "navi mumbai", "nagpur", "pune", "thane", "pimpri", "chinchwad"],
        "salary_floor_inr": 800000,
        "title_exclude": ["senior", "staff", "lead", "intern", "manager", "sales", "data scientist"],
        "remote_restrict_geo": ["united states", "usa", "us", "canada", "europe", "germany", "singapore", "americas"],
        "remote_allow_geo": ["india", "asia", "apac", "worldwide", "anywhere", "global", "international"],
    },
}


def rules():
    return FilterRules.from_config(CFG)


class TestTitle(unittest.TestCase):
    def test_devops(self):
        fam, reason = classify_title("DevOps Engineer", rules())
        self.assertEqual((fam, reason), ("devops", ""))

    def test_swe(self):
        fam, reason = classify_title("Software Engineer", rules())
        self.assertEqual((fam, reason), ("swe", ""))

    def test_linux(self):
        fam, reason = classify_title("Linux System Administrator", rules())
        self.assertEqual((fam, reason), ("linux", ""))

    def test_senior_rejected(self):
        fam, reason = classify_title("Senior DevOps Engineer", rules())
        self.assertIsNone(fam)
        self.assertEqual(reason, "title_excluded")

    def test_manager_rejected(self):
        fam, reason = classify_title("Engineering Manager - Platform", rules())
        self.assertIsNone(fam)

    def test_wrong_function(self):
        fam, reason = classify_title("Data Scientist II", rules())
        self.assertIsNone(fam)

    def test_no_family(self):
        fam, reason = classify_title("Growth Associate", rules())
        self.assertIsNone(fam)
        self.assertEqual(reason, "title_no_family")


class TestLocation(unittest.TestCase):
    def test_onsite_city_ok(self):
        ok, reason = evaluate_location("Pune, Maharashtra, India", False, rules())
        self.assertTrue(ok)

    def test_navi_mumbai_ok(self):
        ok, reason = evaluate_location("Navi Mumbai, India", False, rules())
        self.assertTrue(ok)

    def test_other_city_onsite_rejected(self):
        ok, reason = evaluate_location("Bengaluru, India", False, rules())
        self.assertFalse(ok)
        self.assertEqual(reason, "location_onsite_not_allowed")

    def test_worldwide_remote_ok(self):
        ok, reason = evaluate_location("Worldwide", True, rules())
        self.assertTrue(ok)

    def test_remote_us_rejected(self):
        ok, reason = evaluate_location("Remote - US", True, rules())
        self.assertFalse(ok)
        self.assertEqual(reason, "location_remote_restricted")

    def test_remote_india_ok(self):
        ok, reason = evaluate_location("Remote, India", True, rules())
        self.assertTrue(ok)

    def test_remote_germany_rejected(self):
        ok, reason = evaluate_location("Remote, Germany", True, rules())
        self.assertFalse(ok)

    def test_remote_bare_ok(self):
        ok, reason = evaluate_location("Remote", True, rules())
        self.assertTrue(ok)


class TestEvaluateJob(unittest.TestCase):
    def _kw(self, **over):
        base = dict(
            title="DevOps Engineer",
            location="Remote",
            remote=True,
            posted_at="2026-12-17",
            salary_annual_inr=None,
            rules=rules(),
        )
        base.update(over)
        return base

    def test_pass(self):
        ok, reason, fam = evaluate_job(**self._kw())
        self.assertTrue(ok)
        self.assertEqual(fam, "devops")

    def test_salary_below_floor(self):
        ok, reason, fam = evaluate_job(**self._kw(salary_annual_inr=600000))
        self.assertFalse(ok)
        self.assertEqual(reason, "salary_below_floor")

    def test_salary_unknown_passes(self):
        ok, reason, fam = evaluate_job(**self._kw(salary_annual_inr=None))
        self.assertTrue(ok)

    def test_too_old(self):
        ok, reason, fam = evaluate_job(**self._kw(posted_at="2026-10-01"))
        self.assertFalse(ok)
        self.assertEqual(reason, "too_old")


if __name__ == "__main__":
    unittest.main()
