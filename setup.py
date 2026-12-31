"""Compatibility shim for tools that still invoke setup.py.

All package metadata lives in pyproject.toml; `pip install -e .` and
`pip install .` both work with the PEP 621 configuration there.
"""

from setuptools import setup

setup()
