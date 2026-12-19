import tempfile
import unittest
import zipfile
from pathlib import Path

from moon_backup.banlist import parse_banlist, report_issue_url
from moon_backup.core import BackupError, Vault, find_ban, slugify, verify_treaty
from moon_backup.roblox_auth import build_authorize_url, make_pkce, session_from_userinfo
from moon_backup.roblox_link import RobloxGameInfo, download_place_file, parse_place_id


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vault = Vault(self.root / "vault")

    def tearDown(self):
        self.tmp.cleanup()

    def make_game(self, name="Mi Juego.rbxl", content=b"fake-roblox-place-v1"):
        path = self.root / name
        path.write_bytes(content)
        return path

    def test_add_list_verify_and_export(self):
        source = self.make_game()
        record, existed = self.vault.add_backup(
            source,
            game_name="Mi Juego",
            note="antes del boss",
            sworn=True,
            roblox_username="SoyHckrcitoo",
            roblox_user_id=12345,
        )
        self.assertFalse(existed)
        self.assertEqual(record.version, 1)
        self.assertEqual([r.id for r in self.vault.list_backups()], [record.id])
        self.assertTrue(self.vault.verify(record.id))

        exported = self.vault.export_backup(record.id, self.root / "restore")
        self.assertEqual(exported.read_bytes(), source.read_bytes())

        zipped = self.vault.export_backup(record.id, self.root / "zip", as_zip=True)
        with zipfile.ZipFile(zipped) as archive:
            self.assertIn(record.stored_filename, archive.namelist())
            self.assertIn("manifest.json", archive.namelist())

    def test_duplicate_is_not_saved_twice_and_new_content_versions(self):
        source = self.make_game()
        first, _ = self.vault.add_backup(source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345)
        duplicate, existed = self.vault.add_backup(source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345)
        self.assertTrue(existed)
        self.assertEqual(first.id, duplicate.id)

        source.write_bytes(b"fake-roblox-place-v2")
        second, existed = self.vault.add_backup(source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345)
        self.assertFalse(existed)
        self.assertEqual(second.version, 2)

    def test_requires_confirmation_and_roblox_extension(self):
        source = self.make_game()
        with self.assertRaises(BackupError):
            self.vault.add_backup(source)

        wrong = self.root / "notas.txt"
        wrong.write_text("hola", encoding="utf-8")
        with self.assertRaises(BackupError):
            self.vault.add_backup(wrong, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345)

    def test_corruption_is_detected_and_delete_is_scoped(self):
        source = self.make_game()
        record, _ = self.vault.add_backup(source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345)
        stored = self.vault.backup_file(record)
        stored.write_bytes(b"corrupt")
        self.assertFalse(self.vault.verify(record.id))
        with self.assertRaises(BackupError):
            self.vault.export_backup(record.id, self.root / "restore")

        self.vault.delete_backup(record.id)
        self.assertEqual(self.vault.list_backups(), [])
        self.assertTrue(source.exists())

    def test_treaty_saved_in_manifest_and_zip(self):
        source = self.make_game()
        record, _ = self.vault.add_backup(
            source,
            sworn=True,
            roblox_username="@SoyHckrcitoo",
            roblox_user_id=12345,
            basis="permission",
            permission_source="permiso escrito del creador",
        )
        self.assertTrue(verify_treaty(record))
        self.assertEqual(record.treaty["roblox_username"], "SoyHckrcitoo")
        self.assertEqual(record.treaty["basis"], "permission")
        zipped = self.vault.export_backup(record.id, self.root / "zip", as_zip=True)
        with zipfile.ZipFile(zipped) as archive:
            self.assertIn("treaty.json", archive.namelist())

    def test_permission_basis_requires_source_and_username(self):
        source = self.make_game()
        with self.assertRaises(BackupError):
            self.vault.add_backup(source, sworn=True, roblox_username="SoyHckrcitoo", basis="permission")
        with self.assertRaises(BackupError):
            self.vault.add_backup(source, sworn=True)

    def test_banlist_blocks_by_id_and_hash_not_ip(self):
        source = self.make_game()
        record, _ = self.vault.add_backup(
            source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345
        )
        bans = parse_banlist({"bans": [{"roblox_user_id": 12345, "game_sha256": record.sha256, "reason": "mintió"}]})
        self.assertIsNotNone(find_ban(bans, roblox_user_id=12345))
        self.assertIsNotNone(find_ban(bans, game_sha256=record.sha256))
        banned_vault = Vault(self.root / "vault", ban_entries=bans)
        with self.assertRaises(BackupError):
            banned_vault.export_backup(record.id, self.root / "zip", as_zip=True)
        other = self.make_game("Otro.rbxl", b"otro-juego")
        with self.assertRaises(BackupError):
            banned_vault.add_backup(other, sworn=True, roblox_username="OtroUser", roblox_user_id=12345)

    def test_report_created_with_treaty(self):
        source = self.make_game()
        record, _ = self.vault.add_backup(
            source, sworn=True, roblox_username="SoyHckrcitoo", roblox_user_id=12345
        )
        report = self.vault.create_report(
            record.id, self.root / "reports", reporter_username="CreadorReal", reason="es mi juego"
        )
        self.assertIn("CreadorReal", report.read_text(encoding="utf-8"))
        self.assertIn("issues/new", report_issue_url(record, "es mi juego"))

    def test_parse_roblox_link(self):
        self.assertEqual(parse_place_id("https://www.roblox.com/games/1818/Crossroads"), 1818)
        self.assertEqual(parse_place_id("https://www.roblox.com/es/games/1818/x"), 1818)
        self.assertEqual(parse_place_id("1818"), 1818)
        with self.assertRaises(BackupError):
            parse_place_id("https://example.com/games/1818")

    def test_copylocked_link_is_blocked(self):
        info = RobloxGameInfo(
            place_id=2753915549,
            universe_id=994732206,
            name="Juego copylocked",
            creator_name="Otro",
            creator_id=1,
            copying_allowed=False,
            url="https://www.roblox.com/games/2753915549",
        )
        with self.assertRaises(BackupError):
            download_place_file(info, self.root / "no.rbxl")

    def test_oauth_pkce_and_userinfo(self):
        verifier, challenge = make_pkce()
        self.assertGreaterEqual(len(verifier), 43)
        url = build_authorize_url("123", "http://localhost:8765/oauth/callback", "state", challenge)
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn("scope=openid+profile", url)
        session = session_from_userinfo({"sub": "777", "preferred_username": "SoyHckrcitoo", "name": "Hckr"})
        self.assertEqual(session.roblox_user_id, 777)
        self.assertEqual(session.username, "SoyHckrcitoo")

    def test_slugify(self):
        self.assertEqual(slugify("¡Mi Juego Épico!"), "mi-juego-epico")


if __name__ == "__main__":
    unittest.main()
