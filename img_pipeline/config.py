"""Configuration loader for img-pipeline.

Reads a YAML config file that defines processing profiles, watched
directories, and output directory patterns.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


# ---------------------------------------------------------------------------
# Operation dataclass
# ---------------------------------------------------------------------------

@dataclass
class Operation:
    """A single image-processing operation with its parameters."""
    name: str
    params: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Profile dataclass
# ---------------------------------------------------------------------------

@dataclass
class Profile:
    """A named sequence of operations applied to every image."""
    name: str
    operations: list[Operation] = field(default_factory=list)


# ---------------------------------------------------------------------------
# WatchDir dataclass
# ---------------------------------------------------------------------------

@dataclass
class WatchDir:
    """A directory to watch and the profile to apply to new images."""
    path: Path
    profile: str


# ---------------------------------------------------------------------------
# PipelineConfig
# ---------------------------------------------------------------------------

@dataclass
class PipelineConfig:
    """Top-level configuration object."""
    profiles: dict[str, Profile] = field(default_factory=dict)
    watch_dirs: list[WatchDir] = field(default_factory=list)
    output_dir: str = "./output/{profile}/{date}"

    # -- helpers -------------------------------------------------------------

    def get_profile(self, name: str) -> Profile:
        if name not in self.profiles:
            available = ", ".join(self.profiles) or "(none)"
            raise KeyError(f"Unknown profile '{name}'. Available: {available}")
        return self.profiles[name]

    def resolve_output_dir(self, profile_name: str) -> Path:
        """Expand placeholders in *output_dir* and return a Path."""
        from datetime import date as _date

        today = _date.today().isoformat()
        rendered = self.output_dir.replace("{profile}", profile_name).replace(
            "{date}", today
        )
        return Path(rendered)


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

VALID_OPERATIONS = {"resize", "thumbnail", "convert", "strip_exif", "watermark"}

RESIZE_STRATEGIES = {"fit", "fill", "crop"}

WATERMARK_POSITIONS = {
    "center",
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
}


def _parse_operation(raw: dict[str, Any]) -> Operation:
    """Parse a single operation dict from YAML."""
    name = raw.get("name") or raw.get("op")
    if not name or name not in VALID_OPERATIONS:
        raise ValueError(
            f"Invalid operation '{name}'. Must be one of {VALID_OPERATIONS}"
        )
    params = {k: v for k, v in raw.items() if k not in ("name", "op")}

    # Validate specific operation params
    if name == "resize":
        strategy = params.get("strategy", "fit")
        if strategy not in RESIZE_STRATEGIES:
            raise ValueError(
                f"resize strategy must be one of {RESIZE_STRATEGIES}, got '{strategy}'"
            )

    if name == "watermark":
        pos = params.get("position", "bottom-right")
        if pos not in WATERMARK_POSITIONS:
            raise ValueError(
                f"watermark position must be one of {WATERMARK_POSITIONS}, got '{pos}'"
            )

    return Operation(name=name, params=params)


def _parse_profile(name: str, raw_ops: list[dict[str, Any]]) -> Profile:
    """Parse a profile entry from YAML."""
    operations = [_parse_operation(op) for op in raw_ops]
    return Profile(name=name, operations=operations)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

DEFAULT_CONFIG_NAME = "img_pipeline.yaml"


def load_config(path: str | Path | None = None) -> PipelineConfig:
    """Load and validate a pipeline config from a YAML file.

    If *path* is ``None`` the function looks for ``img_pipeline.yaml`` in the
    current working directory.
    """
    if path is None:
        path = Path.cwd() / DEFAULT_CONFIG_NAME
    else:
        path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path, "r") as fh:
        data: dict[str, Any] = yaml.safe_load(fh) or {}

    config = PipelineConfig()

    # -- profiles -----------------------------------------------------------
    for prof_name, raw_ops in (data.get("profiles") or {}).items():
        config.profiles[prof_name] = _parse_profile(prof_name, raw_ops)

    # -- watch dirs ---------------------------------------------------------
    for entry in data.get("watch_dirs") or []:
        config.watch_dirs.append(
            WatchDir(path=Path(entry["path"]), profile=entry["profile"])
        )

    # -- output dir pattern -------------------------------------------------
    if "output_dir" in data:
        config.output_dir = data["output_dir"]

    return config


def default_config_yaml() -> str:
    """Return a ready-to-use example configuration as a YAML string."""
    return """\
# img-pipeline configuration
# See README.md for full documentation.

output_dir: "./output/{profile}/{date}"

profiles:
  web:
    - name: strip_exif
    - name: resize
      max_width: 1920
      max_height: 1080
      strategy: fit
    - name: convert
      format: webp
      quality: 85
    - name: watermark
      text: "(c) My Brand"
      position: bottom-right
      opacity: 0.3

  thumbnail:
    - name: strip_exif
    - name: thumbnail
      sizes:
        - [150, 150]
        - [300, 300]
        - [600, 600]
    - name: convert
      format: webp
      quality: 80

  print:
    - name: strip_exif
    - name: resize
      max_width: 4096
      max_height: 4096
      strategy: fit
    - name: convert
      format: png
      quality: 100

watch_dirs:
  - path: ./inbox
    profile: web
"""
