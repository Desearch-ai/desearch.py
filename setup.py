import re
from pathlib import Path

from setuptools import find_packages, setup


def read_version():
    # Parse the file instead of importing desearch_py: the package imports
    # aiohttp, which may not be installed at build time.
    init_py = Path(__file__).parent / "desearch_py" / "__init__.py"
    match = re.search(
        r'^__version__\s*=\s*["\']([^"\']+)["\']',
        init_py.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if not match:
        raise RuntimeError(f"Unable to find __version__ in {init_py}")
    return match.group(1)


setup(
    # Keep the metadata in sync with pyproject.toml; enforced by
    # tests/test_version_consistency.py.
    name="desearch-py",
    version=read_version(),
    description="Python SDK for Desearch API.",
    author="Desearch AI",
    author_email="hello@desearch.ai",
    license="MIT",
    project_urls={
        "Documentation": "https://desearch.ai/docs",
        "Repository": "https://github.com/Desearch-ai/desearch.py",
        "Changelog": "https://github.com/Desearch-ai/desearch.py/blob/main/CHANGELOG.md",
    },
    package_data={"desearch_py": ["py.typed"]},
    packages=find_packages(),
    install_requires=["aiohttp>=3.8", "pydantic>=2.0"],
    python_requires=">=3.10,<4.0",
    long_description_content_type="text/markdown",
    long_description=(Path(__file__).parent / "README.md").read_text(encoding="utf-8"),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
)
