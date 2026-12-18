import unittest

from jobtuiner.tailor import keep_top_n_bullets, trim_tailored, validate_rewrite, validate_summary

PROFILE = (
    "DevOps engineer. Own Jenkins CI/CD pipelines for 12+ services. Docker Swarm on Linux."
    " PostgreSQL WAL archiving and point-in-time recovery. 216 GB image store migration."
)
RESUME_KW = {
    "jenkins", "ci/cd", "docker", "docker swarm", "linux", "postgresql", "backup",
    "wal", "point-in-time recovery", "devops", "migration", "sre",
}


class TestValidateRewrite(unittest.TestCase):
    def test_safe_rewrite_ok(self):
        original = "Own CI/CD across 12+ product repositories: wrote and maintain the Jenkins pipelines."
        ok, why = validate_rewrite(original, "Maintain the Jenkins pipelines behind 12+ product repositories.")
        self.assertTrue(ok, why)

    def test_new_number_rejected(self):
        original = "Own CI/CD across 12+ product repositories with Jenkins pipelines."
        ok, why = validate_rewrite(original, "Own CI/CD across 13+ product repositories with Jenkins pipelines.")
        self.assertFalse(ok)
        self.assertEqual(why, "new_number")

    def test_new_keyword_rejected(self):
        original = "Own CI/CD across 12+ product repositories with Jenkins pipelines."
        ok, why = validate_rewrite(original, "Own CI/CD across 12+ product repositories with Jenkins and Kubernetes.")
        self.assertFalse(ok)
        self.assertTrue(why.startswith("new_keyword"))

    def test_placeholder_rejected(self):
        original = "Own CI/CD across 12+ product repositories with Jenkins pipelines."
        ok, why = validate_rewrite(original, "Own CI/CD across 12+ repositories [X] pipelines.")
        self.assertFalse(ok)

    def test_too_long_rejected(self):
        original = "Own CI/CD with Jenkins."
        ok, why = validate_rewrite(original, "Own the entire CI/CD " + "and lots of extra padding words " * 10 + "with Jenkins.")
        self.assertFalse(ok)


class TestValidateSummary(unittest.TestCase):
    def test_good(self):
        cand = "DevOps engineer who owns Jenkins CI/CD for 12+ services and runs a Docker Swarm estate on Linux."
        ok, why = validate_summary(PROFILE, RESUME_KW, cand)
        self.assertTrue(ok, why)

    def test_new_skill_rejected(self):
        cand = "DevOps engineer who owns Jenkins CI/CD and manages production Kubernetes clusters."
        ok, why = validate_summary(PROFILE, RESUME_KW, cand)
        self.assertFalse(ok)
        self.assertTrue(why.startswith("new_keyword"))

    def test_new_number_rejected(self):
        cand = "DevOps engineer who owns Jenkins CI/CD for 40+ services on Linux."
        ok, why = validate_summary(PROFILE, RESUME_KW, cand)
        self.assertFalse(ok)


class TestTrim(unittest.TestCase):
    def _t(self):
        return {
            "experience": [
                {
                    "company": "A",
                    "bullets": [
                        {"id": "a1", "score": 0.9, "text": "x"},
                        {"id": "a2", "score": 0.5, "text": "y"},
                        {"id": "a3", "score": 0.7, "text": "z"},
                    ],
                },
                {
                    "company": "B",
                    "bullets": [{"id": "b1", "score": 0.4, "text": "p"}],
                },
            ],
            "projects": [
                {"name": "P1", "bullets": [{"id": "p1", "score": 0.8, "text": "q"}, {"id": "p2", "score": 0.2, "text": "r"}]},
                {"name": "P2", "bullets": [{"id": "p3", "score": 0.6, "text": "s"}]},
                {"name": "P3", "bullets": [{"id": "p4", "score": 0.1, "text": "t"}]},
            ],
        }

    def test_trim_current_org(self):
        t = trim_tailored(self._t(), current_org_bullets=2)
        self.assertEqual([b["id"] for b in t["experience"][0]["bullets"]], ["a1", "a3"])

    def test_trim_projects(self):
        t = trim_tailored(self._t(), max_projects=2, project_bullets=1)
        self.assertEqual(len(t["projects"]), 2)
        self.assertEqual([b["id"] for b in t["projects"][0]["bullets"]], ["p1"])

    def test_drops_empty(self):
        t = trim_tailored(self._t(), older_org_bullets=0)
        self.assertEqual([e["company"] for e in t["experience"]], ["A"])


if __name__ == "__main__":
    unittest.main()
