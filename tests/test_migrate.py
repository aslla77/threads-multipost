import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from threads_cli import cli, config, migrate


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.legacy = os.path.join(self.root, "old")
        self.new = os.path.join(self.root, "new")
        os.makedirs(os.path.join(self.legacy, "drafts"))
        with open(os.path.join(self.legacy, "accounts.json"), "w") as f:
            f.write('{"active": null, "accounts": {}}')
        with open(os.path.join(self.legacy, "drafts", "x.json"), "w") as f:
            f.write('{"a": 1}')
        env = {"THREADS_MULTIPOST_HOME": self.new, "THREADS_MULTIPOST_LEGACY_HOME": self.legacy}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        p2 = mock.patch.object(config, "CONF_DIR", self.new)
        p2.start()
        self.addCleanup(p2.stop)

    def test_copies_legacy_once(self):
        msg = migrate.maybe_migrate()
        self.assertIn("migrated", msg)
        with open(os.path.join(self.new, "accounts.json")) as f:
            self.assertEqual(f.read(), '{"active": null, "accounts": {}}')
        with open(os.path.join(self.new, "drafts", "x.json")) as f:
            self.assertEqual(f.read(), '{"a": 1}')
        self.assertEqual(mode(self.new), 0o700)
        self.assertEqual(mode(os.path.join(self.new, "drafts")), 0o700)
        self.assertEqual(mode(os.path.join(self.new, "accounts.json")), 0o600)
        self.assertEqual(mode(os.path.join(self.new, "drafts", "x.json")), 0o600)
        self.assertTrue(os.path.exists(os.path.join(self.legacy, "MIGRATED")))

    def test_marker_blocks_second_copy(self):
        migrate.maybe_migrate()
        shutil.rmtree(self.new)
        self.assertIsNone(migrate.maybe_migrate())
        self.assertFalse(os.path.exists(self.new))

    def test_existing_new_dir_untouched(self):
        os.makedirs(self.new)
        with open(os.path.join(self.legacy, "accounts.json"), "w") as f:
            f.write("{broken")
        self.assertIsNone(migrate.maybe_migrate())
        self.assertEqual(os.listdir(self.new), [])
        self.assertFalse(os.path.exists(os.path.join(self.legacy, "MIGRATED")))

    def test_legacy_left_intact(self):
        migrate.maybe_migrate()
        with open(os.path.join(self.legacy, "accounts.json")) as f:
            self.assertEqual(f.read(), '{"active": null, "accounts": {}}')
        self.assertTrue(os.path.exists(os.path.join(self.legacy, "drafts", "x.json")))

    def test_missing_legacy_returns_none(self):
        shutil.rmtree(self.legacy)
        self.assertIsNone(migrate.maybe_migrate())
        self.assertFalse(os.path.exists(self.new))

    def test_custom_home_without_legacy_env_skips(self):
        env = dict(os.environ)
        env.pop("THREADS_MULTIPOST_LEGACY_HOME")
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch.object(migrate, "LEGACY_DIR", self.legacy):
                self.assertIsNone(migrate.maybe_migrate())
        self.assertFalse(os.path.exists(self.new))
        self.assertFalse(os.path.exists(os.path.join(self.legacy, "MIGRATED")))

    def test_cli_main_prints_notice(self):
        with mock.patch("builtins.print") as pr:
            cli.main(["accounts"])
        self.assertTrue(any("migrated" in str(c.args[0]) for c in pr.call_args_list))

    def test_accounts_path_follows_conf_dir(self):
        self.assertEqual(config.ACCOUNTS_PATH, os.path.join(self.new, "accounts.json"))

    def test_copy_failure_leaves_nothing_and_retry_works(self):
        with mock.patch.object(migrate, "_tighten", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                migrate.maybe_migrate()
        self.assertFalse(os.path.exists(self.new))
        self.assertFalse(os.path.exists(self.new + ".migrating"))
        self.assertFalse(os.path.exists(os.path.join(self.legacy, "MIGRATED")))
        self.assertIn("migrated", migrate.maybe_migrate())

    def test_stale_temp_dir_is_replaced(self):
        os.makedirs(self.new + ".migrating")
        self.assertIn("migrated", migrate.maybe_migrate())
        self.assertFalse(os.path.exists(self.new + ".migrating"))

    def test_symlinks_not_dereferenced(self):
        outside = os.path.join(self.root, "outside.txt")
        with open(outside, "w") as f:
            f.write("secret")
        os.symlink(outside, os.path.join(self.legacy, "link.txt"))
        migrate.maybe_migrate()
        self.assertTrue(os.path.islink(os.path.join(self.new, "link.txt")))

    def test_cli_prog_name(self):
        self.assertEqual(cli.build_parser().prog, "threads_multipost.py")


if __name__ == "__main__":
    unittest.main()
