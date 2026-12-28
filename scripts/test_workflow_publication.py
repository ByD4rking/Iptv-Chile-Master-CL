"""Regresión: principal y Pluto deben serializar sus publicaciones en main."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkflowPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.updater = (ROOT / ".github/workflows/actualizar.yml").read_text(encoding="utf-8-sig")
        cls.pluto = (ROOT / ".github/workflows/pluto.yml").read_text(encoding="utf-8-sig")

    def test_both_writers_share_one_non_cancelling_queued_group(self):
        for workflow in (self.updater, self.pluto):
            self.assertIn("  group: iptv-maintenance", workflow)
            self.assertIn("  queue: max", workflow)
            self.assertIn("  cancel-in-progress: false", workflow)

    def test_production_pluto_checkout_remains_on_main_and_principal_tests_proposed_ref(self):
        self.assertIn(
            "          ref: ${{ github.event.pull_request.head.sha || 'main' }}",
            self.pluto,
        )
        self.assertIn(
            "          ref: ${{ github.event.pull_request.head.sha || github.ref }}",
            self.updater,
        )

    def test_branch_validation_never_publishes_to_main(self):
        self.assertIn(
            "if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'",
            self.updater,
        )

    def test_pluto_hourly_schedule_is_preserved(self):
        self.assertIn('    - cron: "0 * * * *"', self.pluto)


if __name__ == "__main__":
    unittest.main()
