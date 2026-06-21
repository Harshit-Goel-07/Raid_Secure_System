"""Setup script for the storage system."""

from setuptools import setup, find_packages

setup(
    name="raid-secure-storage",
    version="0.1.0",
    description="Self-Healing Distributed Secure Storage System",
    author="Your Name",
    packages=find_packages(),
    install_requires=[
        "typer>=0.9.0",
        "rich>=13.7.0",
        "pydantic>=2.5.0",
        "pyyaml>=6.0.1",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.3",
            "pytest-cov>=4.1.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "storage=storage.cli:app",
        ],
    },
    python_requires=">=3.11",
)
