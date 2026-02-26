"""Typer CLI for img-pipeline."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .config import PipelineConfig, default_config_yaml, load_config
from .processor import is_supported, process_image
from .watcher import watch

app = typer.Typer(
    name="img-pipeline",
    help="Automated image processing pipeline.",
    add_completion=False,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("img_pipeline.cli")


def _load(config: Optional[Path]) -> PipelineConfig:
    """Load config, falling back to cwd default."""
    try:
        return load_config(config)
    except FileNotFoundError as exc:
        typer.echo(f"Error: {exc}", err=True)
        typer.echo("Run 'img-pipeline init' to create a default config.", err=True)
        raise typer.Exit(1)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"img-pipeline {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", "-V", callback=version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """Automated image processing pipeline."""


# ---------------------------------------------------------------------------
# process
# ---------------------------------------------------------------------------

@app.command()
def process(
    target: Path = typer.Argument(..., help="Image file or directory to process."),
    profile: str = typer.Option("web", "--profile", "-p", help="Processing profile name."),
    output: Path = typer.Option(None, "--output", "-o", help="Output directory (overrides config)."),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to config YAML."),
) -> None:
    """Process one or more images through a named profile."""
    cfg = _load(config)
    prof = cfg.get_profile(profile)

    out_dir = output if output else cfg.resolve_output_dir(profile)
    out_dir.mkdir(parents=True, exist_ok=True)

    files: list[Path] = []
    if target.is_file():
        files.append(target)
    elif target.is_dir():
        files.extend(sorted(p for p in target.iterdir() if is_supported(p)))
    else:
        typer.echo(f"Error: '{target}' is not a file or directory.", err=True)
        raise typer.Exit(1)

    if not files:
        typer.echo("No supported images found.", err=True)
        raise typer.Exit(1)

    total = 0
    for f in files:
        results = process_image(f, prof, out_dir)
        total += len(results)
        for r in results:
            typer.echo(f"  -> {r}")

    typer.echo(f"\nProcessed {len(files)} image(s), wrote {total} file(s) to {out_dir}")


# ---------------------------------------------------------------------------
# watch
# ---------------------------------------------------------------------------

@app.command(name="watch")
def watch_cmd(
    directory: Path = typer.Argument(..., help="Directory to watch for new images."),
    profile: str = typer.Option("web", "--profile", "-p", help="Processing profile name."),
    output: Path = typer.Option(None, "--output", "-o", help="Output directory (overrides config)."),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to config YAML."),
) -> None:
    """Watch a directory and process new images automatically."""
    cfg = _load(config)
    prof = cfg.get_profile(profile)

    out_dir = output if output else cfg.resolve_output_dir(profile)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not directory.is_dir():
        typer.echo(f"Error: '{directory}' is not a directory.", err=True)
        raise typer.Exit(1)

    def on_new_image(path: Path) -> None:
        results = process_image(path, prof, out_dir)
        for r in results:
            typer.echo(f"  -> {r}")

    typer.echo(f"Watching '{directory}' with profile '{profile}' ...")
    typer.echo(f"Output: {out_dir}")
    typer.echo("Press Ctrl+C to stop.\n")

    observer = watch(directory, on_new_image)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        typer.echo("\nStopping watcher ...")
    finally:
        observer.stop()
        observer.join()


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------

@app.command()
def init(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing config."),
) -> None:
    """Create an example img_pipeline.yaml in the current directory."""
    dest = Path.cwd() / "img_pipeline.yaml"
    if dest.exists() and not force:
        typer.echo(f"Config already exists: {dest}", err=True)
        typer.echo("Use --force to overwrite.", err=True)
        raise typer.Exit(1)

    dest.write_text(default_config_yaml())
    typer.echo(f"Created example config: {dest}")
    typer.echo("Edit it to suit your needs, then run:")
    typer.echo("  img-pipeline process ./photos --profile web")
