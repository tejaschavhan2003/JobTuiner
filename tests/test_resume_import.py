import json
import shutil
import tempfile
import unittest
from pathlib import Path

from jobtuiner import resume_import


SAMPLE_MASTER = {
    "basics": {"name": "Test User", "summary": "Engineer.", "location": {"city": "Pune"}},
    "work": [
        {
            "name": "Acme Systems",
            "position": "DevOps Engineer",
            "location": "Pune",
            "startDate": "2025-01",
            "endDate": "present",
            "highlights": [
                "Built Jenkins CI/CD pipelines for 8 services deployed with Docker Swarm on Linux servers.",
                "Configured PostgreSQL backup with point-in-time recovery and weekly restore testing.",
            ],
        }
    ],
    "projects": [
        {
            "name": "Webshop",
            "description": "Marketplace app",
            "highlights": ["Built REST APIs in Next.js and Node.js with PostgreSQL."],
        }
    ],
    "education": [{"institution": "X College", "area": "IT", "studyType": "B.E.", "startDate": "2020", "endDate": "2024", "score": "7.5"}],
    "certificates": [],
    "skills": [{"name": "CI/CD", "keywords": ["Jenkins"]}],
}

RESUME_TEXT = (
    "Test User, DevOps Engineer at Acme Systems, Pune. Built Jenkins CI/CD pipelines for 8 services "
    "deployed with Docker Swarm on Linux servers. Configured PostgreSQL backup with point-in-time "
    "recovery and weekly restore testing. Built REST APIs in Next.js and Node.js with PostgreSQL."
)


class TestBullets(unittest.TestCase):
    def test_bullets_from_master(self):
        bullets = resume_import.bullets_from_master(SAMPLE_MASTER, RESUME_TEXT)
        self.assertEqual(len(bullets), 3)
        ids = [b["id"] for b in bullets]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(bullets[0]["section"], "experience")
        self.assertEqual(bullets[2]["section"], "project")
        self.assertIn("devops", bullets[0]["families"])
        self.assertTrue(bullets[0]["tags"])

    def test_unsourced_flagged(self):
        bullets = resume_import.bullets_from_master(SAMPLE_MASTER, RESUME_TEXT)
        invented = "Led quantum computing research at CERN across 42 supercomputers with cobol mainframes."
        master = json.loads(json.dumps(SAMPLE_MASTER))
        master["work"][0]["highlights"].append(invented)
        bullets = resume_import.bullets_from_master(master, RESUME_TEXT)
        flags = {b["text"]: b["_flag"] for b in bullets}
        self.assertTrue(flags[invented])
        self.assertFalse(flags[bullets[0]["text"] if bullets[0]["text"] in flags else bullets[0]["text"]])


class TestValidation(unittest.TestCase):
    def test_validate_master(self):
        self.assertEqual(resume_import.validate_master(SAMPLE_MASTER), [])
        bad = {"basics": {}, "work": []}
        errs = resume_import.validate_master(bad)
        self.assertTrue(any("name" in e for e in errs))
        self.assertTrue(any("work" in e for e in errs))

    def test_validate_bullets(self):
        bullets = resume_import.bullets_from_master(SAMPLE_MASTER, RESUME_TEXT)
        self.assertEqual(resume_import.validate_bullets(bullets), [])
        errs = resume_import.validate_bullets([bullets[0], bullets[0]])
        self.assertTrue(any("duplicate" in e for e in errs))


class TestDraftRoundtrip(unittest.TestCase):
    def test_write_and_apply(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            cfg = {"paths": {"resume_dir": str(tmp)}, "_root": str(tmp)}
            # seed an existing master so the backup path is exercised
            (tmp / "master.json").write_text(json.dumps({"basics": {"name": "Old"}}), encoding="utf-8")
            (tmp / "bullets.yaml").write_text("version: 1\nbullets: []\n", encoding="utf-8")
            bullets = resume_import.bullets_from_master(SAMPLE_MASTER, RESUME_TEXT)
            resume_import.write_drafts(cfg, SAMPLE_MASTER, bullets, [])
            self.assertTrue((tmp / "master.draft.json").is_file())
            self.assertTrue((tmp / "bullets.draft.yaml").is_file())
            self.assertTrue((tmp / "import_report.txt").is_file())
            report = resume_import.apply_drafts(cfg)
            self.assertEqual(report["name"], "Test User")
            self.assertEqual(report["bullets"], 3)
            self.assertTrue(len(report["backups"]) == 2)
            master = json.loads((tmp / "master.json").read_text(encoding="utf-8"))
            self.assertEqual(master["basics"]["name"], "Test User")
            self.assertFalse((tmp / "master.draft.json").exists())
            self.assertTrue((tmp / "master.md").is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_apply_without_drafts_fails(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            cfg = {"paths": {"resume_dir": str(tmp)}, "_root": str(tmp)}
            with self.assertRaises(FileNotFoundError):
                resume_import.apply_drafts(cfg)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestExtract(unittest.TestCase):
    def test_txt(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            p = tmp / "cv.txt"
            p.write_text("A resume with enough text to pass the length check. " * 5, encoding="utf-8")
            self.assertIn("resume", resume_import.extract_text(p))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unsupported(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            p = tmp / "x.exe"
            p.write_text("binary-ish", encoding="utf-8")
            with self.assertRaises(ValueError):
                resume_import.extract_text(p)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
