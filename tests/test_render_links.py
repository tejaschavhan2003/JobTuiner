import unittest

from jobtuiner.render import build_render_yaml, github_user, header_links, linkedin_user, location_text
from jobtuiner.resume_editor import next_bullet_id, sync_profiles


class TestLinkParsing(unittest.TestCase):
    def test_github(self):
        self.assertEqual(github_user("https://github.com/tejaschavhan2003"), "tejaschavhan2003")
        self.assertEqual(github_user("https://example.com"), "")

    def test_linkedin(self):
        self.assertEqual(linkedin_user("https://www.linkedin.com/in/john-doe-123"), "john-doe-123")
        self.assertEqual(linkedin_user("https://example.com"), "")


class TestHeaderLinks(unittest.TestCase):
    def test_no_duplicate_github(self):
        master = {
            "basics": {
                "url": "https://github.com/tejaschavhan2003",
                "profiles": [{"network": "GitHub", "username": "tejaschavhan2003", "url": "https://github.com/tejaschavhan2003"}],
            }
        }
        website, socials = header_links(master)
        self.assertEqual(website, "")
        self.assertEqual(socials, [{"network": "GitHub", "username": "tejaschavhan2003"}])

    def test_linkedin_from_url(self):
        master = {"basics": {"url": "https://www.linkedin.com/in/john-doe", "profiles": []}}
        website, socials = header_links(master)
        self.assertEqual(website, "")
        self.assertEqual(socials, [{"network": "LinkedIn", "username": "john-doe"}])

    def test_portfolio_website_kept(self):
        master = {"basics": {"url": "https://tejas.dev", "profiles": [{"network": "GitHub", "username": "tejasx"}]}}
        website, socials = header_links(master)
        self.assertEqual(website, "https://tejas.dev")
        self.assertEqual(socials, [{"network": "GitHub", "username": "tejasx"}])

    def test_no_links(self):
        website, socials = header_links({"basics": {}})
        self.assertEqual(website, "")
        self.assertEqual(socials, [])

    def test_render_yaml_has_no_duplicate(self):
        master = {
            "basics": {
                "name": "A",
                "email": "a@b.c",
                "url": "https://github.com/abc",
                "location": {"city": "Pune", "countryCode": "IN"},
            }
        }
        y = build_render_yaml({"headline": "H", "summary": {"text": "s"}, "skills": [], "experience": [], "projects": [], "education": [], "certifications": []}, master, {"resume": {"theme": "engineeringresumes"}})
        cv = y["cv"]
        self.assertNotIn("website", cv)
        self.assertEqual(cv["social_networks"], [{"network": "GitHub", "username": "abc"}])
        self.assertEqual(cv["location"], "Pune, India")


class TestLocation(unittest.TestCase):
    def test_city_country(self):
        self.assertEqual(location_text({"basics": {"location": {"city": "Navi Mumbai", "countryCode": "IN"}}}), "Navi Mumbai, India")

    def test_empty(self):
        self.assertEqual(location_text({"basics": {}}), "-")


class TestEditorHelpers(unittest.TestCase):
    def test_sync_profiles(self):
        b = {"profiles": []}
        sync_profiles(b, "https://github.com/tejasx", "https://www.linkedin.com/in/tejas-x")
        nets = {p["network"]: p["username"] for p in b["profiles"]}
        self.assertEqual(nets["GitHub"], "tejasx")
        self.assertEqual(nets["LinkedIn"], "tejas-x")

    def test_sync_profiles_clear(self):
        b = {"profiles": [{"network": "LinkedIn", "username": "old", "url": "x"}]}
        sync_profiles(b, "https://github.com/newone", None)
        nets = {p["network"] for p in b["profiles"]}
        self.assertEqual(nets, {"GitHub"})

    def test_next_bullet_id(self):
        bullets = [{"id": "acme-systems-1"}, {"id": "acme-systems-2"}]
        self.assertEqual(next_bullet_id(bullets, "Acme Systems"), "acme-systems-3")
        self.assertEqual(next_bullet_id([], "Acme Systems"), "acme-systems-1")


if __name__ == "__main__":
    unittest.main()
