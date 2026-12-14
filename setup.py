"""Setup script for img-pipeline."""

from setuptools import find_packages, setup

setup(
    name="img-pipeline",
    version="0.1.0",
    description="Automated image processing pipeline - watch folders, resize, thumbnail, convert to WebP, strip EXIF, and watermark.",
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    author="OpenClaw",
    license="MIT",
    python_requires=">=3.10",
    packages=find_packages(),
    install_requires=[
        "pillow>=10.0.0",
        "watchdog>=3.0.0",
        "typer>=0.9.0",
        "pyyaml>=6.0",
    ],
    entry_points={
        "console_scripts": [
            "img-pipeline=img_pipeline.cli:app",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Multimedia :: Graphics",
    ],
)
