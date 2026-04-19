"""Compatibility setup file for editable installs on older pip versions."""

from setuptools import find_packages, setup


setup(
    name="open-content-framework",
    version="0.1.0",
    description="Generic local-first scaffold for creator content agent systems.",
    packages=find_packages(include=["content_agent_framework", "content_agent_framework.*"]),
    python_requires=">=3.9",
    entry_points={
        "console_scripts": [
            "ocf=content_agent_framework.__main__:main",
        ],
    },
)
