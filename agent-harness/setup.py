#!/usr/bin/env python3
from pathlib import Path

from setuptools import find_namespace_packages, setup

ROOT = Path(__file__).parent
README = ROOT / "README.md"

def read_readme():
    try:
        return README.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""

setup(
    name="cli-anything-whatsapp",
    version="1.0.0",
    author="CLI Anything Contributors",
    description="CLI harness for WhatsApp Web via Brave/OpenCLI",
    long_description=read_readme(),
    long_description_content_type="text/markdown",
    license="MIT",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    python_requires=">=3.10",
    install_requires=["click>=8.1,<9.0"],
    entry_points={
        "console_scripts": [
            "cli-anything-whatsapp=cli_anything.whatsapp.whatsapp_cli:main",
        ],
    },
    package_data={
        "cli_anything.whatsapp": ["skills/*.md"],
    },
    include_package_data=True,
    zip_safe=False,
    keywords="cli whatsapp opencli brave ai-agent",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3 :: Only",
        "Programming Language :: Python :: 3.10",
    ],
)
