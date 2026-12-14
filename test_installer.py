"""Tests for installer.py (stdlib only): python -m unittest test_installer -v"""

import io
import os
import tempfile
import unittest
from unittest import mock

import installer


class DotenvTests(unittest.TestCase):
    def test_keys_are_written_once_and_other_lines_kept(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("OTHER=1\nVIRTUAL_ENV=/old")
            for _ in range(2):
                installer.write_dotenv_key(path, "VIRTUAL_ENV", "/new/env")
                installer.write_dotenv_key(path, "PYTHON_EXECUTABLE", "/new/env/bin/python")
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertEqual(lines, ["OTHER=1", "VIRTUAL_ENV=/new/env", "PYTHON_EXECUTABLE=/new/env/bin/python"])


class PromptTests(unittest.TestCase):
    def test_no_terminal_returns_none_without_input(self):
        with mock.patch.object(installer.sys, "stdin", io.StringIO("")), \
                mock.patch("builtins.input") as fake_input, mock.patch("builtins.print"):
            self.assertIsNone(installer.prompt_for_package_name("zz_missing"))
        fake_input.assert_not_called()

    def test_eof_at_the_prompt_returns_none(self):
        tty = mock.Mock(isatty=lambda: True)
        with mock.patch.object(installer.sys, "stdin", tty), \
                mock.patch("builtins.input", side_effect=EOFError), mock.patch("builtins.print"):
            self.assertIsNone(installer.prompt_for_package_name("zz_missing"))


class RetryTests(unittest.TestCase):
    def test_same_name_is_not_retried_forever(self):
        not_found = (False, "ERROR: No matching distribution found for zz_missing")
        with mock.patch.object(installer, "run_pip_install", return_value=not_found) as pip, \
                mock.patch.object(installer, "prompt_for_package_name", return_value="zz_missing"), \
                mock.patch("builtins.print"):
            self.assertIsNone(installer.install_package_with_user_retry("zz_missing", "python"))
        self.assertEqual(pip.call_count, 1)

    def test_a_new_name_is_tried(self):
        results = [(False, "No matching distribution found for cv2"), (True, "")]
        with mock.patch.object(installer, "run_pip_install", side_effect=results) as pip, \
                mock.patch.object(installer, "prompt_for_package_name", return_value="opencv-python"), \
                mock.patch("builtins.print"):
            self.assertEqual(installer.install_package_with_user_retry("cv2_wrong", "python"), "opencv-python")
        self.assertEqual(pip.call_count, 2)


class InstallationTests(unittest.TestCase):
    def test_stops_when_a_module_stays_missing(self):
        with mock.patch.object(installer, "check_requirements_txt_exists", return_value=False), \
                mock.patch.object(installer, "package_missing", return_value=(True, "zz_missing")), \
                mock.patch.object(installer, "install_package_with_user_retry") as install, \
                mock.patch("builtins.print"):
            self.assertFalse(installer.installation_handling())
        self.assertEqual(install.call_count, 1)

    def test_success_when_nothing_is_missing(self):
        with mock.patch.object(installer, "check_requirements_txt_exists", return_value=False), \
                mock.patch.object(installer, "package_missing", return_value=(False, None)), \
                mock.patch("builtins.print"):
            self.assertTrue(installer.installation_handling())

    def test_main_exit_code(self):
        for ok, code in [(True, 0), (False, 1)]:
            with mock.patch.object(installer, "venv_handling"), \
                    mock.patch.object(installer, "check_and_install_dotenv"), \
                    mock.patch.object(installer, "installation_handling", return_value=ok), \
                    mock.patch("builtins.print"):
                self.assertEqual(installer.main(), code)


if __name__ == "__main__":
    unittest.main()
