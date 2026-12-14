# img-pipeline

AI-assisted prototype &middot; [Download source](https://github.com/KyleBuildsAI/img-pipeline-public/archive/refs/heads/main.zip)

Run the setup commands from the extracted project folder in a Python virtual environment.

Automated image processing pipeline. Watch folders for new images and
automatically resize, generate thumbnails, convert formats, strip EXIF
metadata, and apply watermarks.

## Installation

```bash
pip install -e .
```

Or install dependencies directly:

```bash
pip install -r requirements.txt
```

## Quick Start

```bash
# Create a default configuration file
img-pipeline init

# Edit img_pipeline.yaml to your liking, then process images
img-pipeline process ./photos --profile web --output ./output

# Or watch a directory for new images
img-pipeline watch ./inbox --profile web
```

## Configuration

The pipeline is driven by a YAML configuration file (`img_pipeline.yaml`).
Run `img-pipeline init` to generate an annotated example.

### Profiles

A profile is a named list of operations applied sequentially to each image.

```yaml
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
```

### Operations

| Operation    | Parameters | Description |
|---|---|---|
| `resize`     | `max_width`, `max_height`, `strategy` (fit/fill/crop) | Scale or crop to target dimensions |
| `thumbnail`  | `sizes` (list of [w, h]) | Generate multiple thumbnail sizes |
| `convert`    | `format` (webp/jpeg/png), `quality` (0-100) | Convert to target format |
| `strip_exif` | *(none)* | Remove all EXIF and metadata |
| `watermark`  | `text` or `image`, `position`, `opacity` | Overlay a text or image watermark |

### Resize Strategies

- **fit** -- Scale down to fit within the bounding box, preserving aspect ratio.
- **fill** -- Scale so the shortest side fills the box, then center-crop.
- **crop** -- Center-crop to the target dimensions without scaling.

### Watermark Positions

`center`, `top-left`, `top-right`, `bottom-left`, `bottom-right`

### Watch Directories

```yaml
watch_dirs:
  - path: ./inbox
    profile: web
```

### Output Directory Pattern

```yaml
output_dir: "./output/{profile}/{date}"
```

Placeholders: `{profile}` is replaced with the profile name, `{date}` with
today's date in ISO format (YYYY-MM-DD).

## Supported Formats

Input: JPEG, PNG, TIFF, BMP, WebP

Output: WebP, JPEG, PNG (configurable per profile)

## CLI Reference

```
img-pipeline process FILE|DIR [--profile web] [--output ./out] [--config path]
img-pipeline watch DIR [--profile web] [--output ./out] [--config path]
img-pipeline init [--force]
img-pipeline --version
```

## License

MIT
