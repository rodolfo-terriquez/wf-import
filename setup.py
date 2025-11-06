"""Setup configuration for Workflowy Markdown Importer."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="wf-import",
    version="0.1.0",
    author="Workflowy Importer",
    description="A CLI tool to import markdown files into Workflowy",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.7",
    install_requires=[
        "requests>=2.31.0",
        "mistletoe>=1.3.0",
    ],
    entry_points={
        "console_scripts": [
            "wf-import=wf_import.cli:main",
        ],
    },
)

