"""desearch_py.__version__ is the single source of truth for the version.

setup.py reads it at build time. pyproject.toml has to repeat it because
poetry-core cannot read a dynamic version, so these tests catch drift.
"""

import os
import re
import runpy
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import desearch_py


REPO_ROOT = Path(__file__).resolve().parent.parent


def pyproject_section(name):
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    section = re.search(
        rf"^\[{re.escape(name)}\]\s*$(.*?)(?=^\[|\Z)", text, re.MULTILINE | re.DOTALL
    )
    if not section:
        raise AssertionError(f"[{name}] section not found in pyproject.toml")
    return section.group(1)


def pyproject_version():
    match = re.search(
        r'^version\s*=\s*"([^"]+)"', pyproject_section("tool.poetry"), re.MULTILINE
    )
    if not match:
        raise AssertionError("version not found in [tool.poetry] of pyproject.toml")
    return match.group(1)


def setup_py_arguments():
    # Run setup.py against a stub setuptools so the test needs neither
    # setuptools nor a build, and capture the keyword arguments it passes.
    captured = {}
    fake_setuptools = types.ModuleType("setuptools")
    fake_setuptools.setup = lambda **kwargs: captured.update(kwargs)
    fake_setuptools.find_packages = lambda *args, **kwargs: []

    cwd = os.getcwd()
    os.chdir(REPO_ROOT)
    try:
        with mock.patch.dict(sys.modules, {"setuptools": fake_setuptools}):
            runpy.run_path(str(REPO_ROOT / "setup.py"), run_name="__main__")
    finally:
        os.chdir(cwd)
    return captured


class VersionConsistencyTests(unittest.TestCase):
    def test_pyproject_version_matches_package(self):
        self.assertEqual(pyproject_version(), desearch_py.__version__)

    def test_setup_py_version_matches_package(self):
        self.assertEqual(setup_py_arguments()["version"], desearch_py.__version__)

    def test_setup_py_metadata_matches_pyproject(self):
        # publish.yml builds with setup.py and `poetry build` reads pyproject.toml:
        # both must describe the same package. The values are compared as text
        # because Python 3.10 has no tomllib.
        setup_args = setup_py_arguments()
        poetry = pyproject_section("tool.poetry")
        for key in ("name", "description", "license"):
            self.assertIn(f'{key} = "{setup_args[key]}"', poetry)
        self.assertIn(
            f'authors = ["{setup_args["author"]} <{setup_args["author_email"]}>"]', poetry
        )
        urls = dict(setup_args["project_urls"])
        changelog = urls.pop("Changelog")
        self.assertIn(f'Changelog = "{changelog}"', pyproject_section("tool.poetry.urls"))
        self.assertEqual(set(urls), {"Documentation", "Repository"})
        for label, url in urls.items():
            self.assertIn(f'{label.lower()} = "{url}"', poetry)

        requirements = dict(
            re.findall(
                r'^(\S+) = "([^"]+)"$',
                pyproject_section("tool.poetry.dependencies"),
                re.MULTILINE,
            )
        )
        self.assertEqual(requirements.pop("python"), "^3.10")
        self.assertEqual(setup_args["python_requires"], ">=3.10,<4.0")
        self.assertEqual(
            sorted(setup_args["install_requires"]),
            sorted(name + version for name, version in requirements.items()),
        )

    def test_readme_links_are_absolute(self):
        # The README is the PyPI page, where a relative link does not open.
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        relative = [
            target
            for target in re.findall(r"\]\(([^)\s]+)\)", readme)
            if not target.startswith(("https://", "#"))
        ]
        self.assertEqual(relative, [])


if __name__ == "__main__":
    unittest.main()
