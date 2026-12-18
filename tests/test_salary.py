import unittest

from jobtuiner.textutil import annual_inr, parse_salary_text

FX = {"INR": 1.0, "USD": 83.0, "EUR": 90.0, "GBP": 105.0, "AUD": 55.0, "CAD": 60.0, "SGD": 62.0}


class TestParseSalary(unittest.TestCase):
    def test_lpa_range(self):
        mn, mx, cur, iv = parse_salary_text("8-12 LPA")
        self.assertEqual((mn, mx, cur, iv), (800000.0, 1200000.0, "INR", "year"))

    def test_lpa_single(self):
        mn, mx, cur, iv = parse_salary_text("8 LPA")
        self.assertEqual((mn, mx, cur, iv), (800000.0, 800000.0, "INR", "year"))

    def test_inr_symbols(self):
        mn, mx, cur, iv = parse_salary_text("Rs. 8,00,000 - Rs. 12,00,000")
        self.assertEqual((mn, mx, cur, iv), (800000.0, 1200000.0, "INR", "year"))

    def test_usd_k(self):
        mn, mx, cur, iv = parse_salary_text("$120k - $160k")
        self.assertEqual((mn, mx, cur, iv), (120000.0, 160000.0, "USD", "year"))

    def test_usd_plain(self):
        mn, mx, cur, iv = parse_salary_text("USD 120,000 - 160,000")
        self.assertEqual((mn, mx, cur, iv), (120000.0, 160000.0, "USD", "year"))

    def test_hourly(self):
        mn, mx, cur, iv = parse_salary_text("$25 - $40 per hour")
        self.assertEqual((mn, mx, cur, iv), (25.0, 40.0, "USD", "hour"))

    def test_monthly(self):
        mn, mx, cur, iv = parse_salary_text("50,000 - 80,000 per month")
        self.assertEqual(iv, "month")
        self.assertEqual((mn, mx), (50000.0, 80000.0))

    def test_k_no_currency_india_monthly(self):
        mn, mx, cur, iv = parse_salary_text("50k - 80k")
        self.assertEqual((mn, mx), (50000.0, 80000.0))
        self.assertEqual(iv, "month")

    def test_unknown(self):
        mn, mx, cur, iv = parse_salary_text("Not disclosed")
        self.assertIsNone(mn)
        self.assertIsNone(cur)


class TestAnnualInr(unittest.TestCase):
    def test_inr(self):
        v = annual_inr(800000, 1200000, "INR", "year", FX)
        self.assertEqual(v, 1200000.0)

    def test_usd_year(self):
        v = annual_inr(120000, 160000, "USD", "year", FX)
        self.assertAlmostEqual(v, 160000 * 83.0)

    def test_hourly(self):
        v = annual_inr(30, 30, "USD", "hour", FX)
        self.assertAlmostEqual(v, 30 * 2080 * 83.0)

    def test_inr_monthly(self):
        v = annual_inr(50000, 80000, "INR", "month", FX)
        self.assertAlmostEqual(v, 80000 * 12)

    def test_unknown_currency(self):
        self.assertIsNone(annual_inr(1, 2, None, "year", FX))


if __name__ == "__main__":
    unittest.main()
