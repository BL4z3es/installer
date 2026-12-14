"""Tests for installer.py (stdlib only): python -m unittest test_installer -v"""

import io
import os
import sys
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

    def test_non_utf8_lines_from_old_installer_survive(self):
        # the old installer wrote .env in the Windows code page: cp1254 on Turkish Windows
        old_line = "VIRTUAL_ENV=C:\\Users\\\u00dcnal\\proj\\env".encode("cp1254")
        other = "NOTE=\u015eube".encode("cp1254")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            with open(path, "wb") as f:
                f.write(other + b"\n" + old_line + b"\n")
            installer.write_dotenv_key(path, "VIRTUAL_ENV", "C:\\new\\env")
            with open(path, "rb") as f:
                lines = f.read().splitlines()
            self.assertEqual(lines, [other, b"VIRTUAL_ENV=C:\\new\\env"])


class PromptTests(unittest.TestCase):
    def test_ci_never_prompts(self):
        with mock.patch.dict(os.environ, {"CI": "true"}), \
                mock.patch("builtins.input") as fake_input, mock.patch("builtins.print"):
            self.assertIsNone(installer.prompt_for_package_name("zz_missing"))
        fake_input.assert_not_called()

    def test_ide_console_without_tty_can_answer(self):
        not_a_tty = mock.Mock(isatty=lambda: False)
        env = {k: v for k, v in os.environ.items() if k != "CI"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(installer.sys, "stdin", not_a_tty), \
                mock.patch("builtins.input", return_value="PyYAML"), mock.patch("builtins.print"):
            self.assertEqual(installer.prompt_for_package_name("yaml_wrong"), "PyYAML")

    def test_closed_stdin_returns_none(self):
        env = {k: v for k, v in os.environ.items() if k != "CI"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(installer.sys, "stdin", io.StringIO("")), \
                mock.patch("builtins.print"):
            self.assertIsNone(installer.prompt_for_package_name("zz_missing"))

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


class DotenvCheckTests(unittest.TestCase):
    def test_checks_the_venv_interpreter(self):
        ok = mock.Mock(returncode=0)
        with mock.patch.object(installer, "get_local_venv_python_executable", return_value="/p/env/bin/python"), \
                mock.patch.object(installer.subprocess, "run", return_value=ok) as run, \
                mock.patch.object(installer, "install_dotenv") as install, mock.patch("builtins.print"):
            installer.check_and_install_dotenv()
        self.assertEqual(run.call_args[0][0][0], "/p/env/bin/python")
        install.assert_not_called()


class MainPyTests(unittest.TestCase):
    def _run_in(self, main_source):
        with tempfile.TemporaryDirectory() as d:
            if main_source is not None:
                with open(os.path.join(d, "main.py"), "w", encoding="utf-8") as f:
                    f.write(main_source)
            cwd = os.getcwd()
            os.chdir(d)
            try:
                with mock.patch.object(installer, "get_local_venv_python_executable", return_value=sys.executable), \
                        mock.patch.object(installer, "check_requirements_txt_exists", return_value=False), \
                        mock.patch("builtins.print"):
                    return installer.installation_handling()
            finally:
                os.chdir(cwd)

    def test_main_py_error_is_a_failure(self):
        self.assertFalse(self._run_in("raise RuntimeError('broken setup')\n"))

    def test_main_py_success(self):
        self.assertTrue(self._run_in("print('ok')\n"))

    def test_no_main_py_skips_the_check(self):
        self.assertTrue(self._run_in(None))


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
