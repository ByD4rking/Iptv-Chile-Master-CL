import tempfile
import unittest
from pathlib import Path

from scripts.proteger_incorporaciones import audit


def m3u(*entries):
    lines = ["#EXTM3U"]
    for name, url, category, logo in entries:
        lines.append(
            f'#EXTINF:-1 tvg-id="channel.one" tvg-name="{name}" '
            f'tvg-logo="{logo}" group-title="{category}",{name}'
        )
        lines.append(url)
    return "\n".join(lines) + "\n"


class ProtectionTests(unittest.TestCase):
    def run_audit(self, before, after):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "before.m3u"
            new = Path(tmp) / "after.m3u"
            old.write_text(before, encoding="utf-8")
            new.write_text(after, encoding="utf-8")
            return audit(old, new)

    def test_blocks_missing_channel(self):
        with self.assertRaisesRegex(AssertionError, "desapareció"):
            self.run_audit(
                m3u(("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a")),
                "#EXTM3U\n",
            )

    def test_blocks_lost_option_two_or_three(self):
        with self.assertRaisesRegex(AssertionError, "alternativas distintas"):
            self.run_audit(
                m3u(
                    ("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a"),
                    ("Canal Uno (OPCIÓN 2)", "https://b.example/live.m3u8", "Noticias", "logo-a"),
                    ("Canal Uno (OPCIÓN 3)", "https://c.example/live.m3u8", "Noticias", "logo-a"),
                ),
                m3u(
                    ("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a"),
                    ("Canal Uno (OPCIÓN 2)", "https://b.example/live.m3u8", "Noticias", "logo-a"),
                ),
            )

    def test_allows_pluto_jwt_rotation(self):
        result = self.run_audit(
            m3u(("Canal Uno", "https://pluto.example/channel/abc.m3u8?jwt=old", "Noticias", "logo-a")),
            m3u(("Canal Uno", "https://pluto.example/channel/abc.m3u8?jwt=new", "Deportes", "logo-a")),
        )
        self.assertEqual(result["families"], 1)

    def test_allows_category_reclassification(self):
        self.run_audit(
            m3u(("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a")),
            m3u(("Canal Uno", "https://a.example/live.m3u8", "Chile", "logo-a")),
        )

    def test_blocks_lost_historical_logo(self):
        with self.assertRaisesRegex(AssertionError, "logos históricos perdidos"):
            self.run_audit(
                m3u(("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a")),
                m3u(("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-b")),
            )

    def test_exact_duplicate_does_not_fake_an_alternative(self):
        with self.assertRaisesRegex(AssertionError, "alternativas distintas"):
            self.run_audit(
                m3u(
                    ("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a"),
                    ("Canal Uno (OPCIÓN 2)", "https://b.example/live.m3u8", "Noticias", "logo-a"),
                ),
                m3u(
                    ("Canal Uno", "https://a.example/live.m3u8", "Noticias", "logo-a"),
                    ("Canal Uno (OPCIÓN 2)", "https://a.example/live.m3u8", "Noticias", "logo-a"),
                ),
            )


if __name__ == "__main__":
    unittest.main()
