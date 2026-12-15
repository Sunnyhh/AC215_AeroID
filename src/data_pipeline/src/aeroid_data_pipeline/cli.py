"""Command-line entry point: `aeroid-data-pipeline {ingest|preprocess|run|convert-2026}`."""

import argparse
import hashlib
import logging
import os
import tempfile
from pathlib import Path

from aeroid_data_pipeline import gcs
from aeroid_data_pipeline.aeroid_2026 import convert_2026
from aeroid_data_pipeline.common import (
    ARCHIVE_NAME,
    DATASET_NAME,
    EXPECTED_IMAGES,
    count_images,
    default_data_dir,
)
from aeroid_data_pipeline.ingest import ingest
from aeroid_data_pipeline.preprocess import preprocess


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aeroid-data-pipeline",
        description="Ingest and preprocess FGVC-Aircraft for AeroID.")
    parser.add_argument("--data-dir", default=str(default_data_dir()),
                        help="Data root containing archive/, raw/ and processed/ "
                             "(local path or gs://bucket/prefix; default: $AEROID_DATA_DIR "
                             "or <repo>/data)")
    parser.add_argument("--cache-dir", type=Path,
                        default=Path(os.environ.get("AEROID_CACHE_DIR",
                                                    str(Path(tempfile.gettempdir()) / "aeroid-data"))),
                        help="Local cache for gs:// inputs (default: $AEROID_CACHE_DIR or "
                             "the system temporary directory/aeroid-data)")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_ingest_args(p):
        p.add_argument("--archive", type=Path, default=None,
                       help="Path to fgvc-aircraft-2013b.tar.gz (default: <data-dir>/archive/)")
        p.add_argument("--download", action="store_true",
                       help="Download the archive from Oxford if it is missing (2.75 GB)")

    def add_preprocess_args(p):
        p.add_argument("--shortest-side", type=int, default=320,
                       help="Resize so the shortest side is this many pixels (default 320)")
        p.add_argument("--quality", type=int, default=90, help="JPEG quality (default 90)")
        p.add_argument("--workers", type=int, default=None,
                       help="Worker processes (default: all CPUs)")

    p_ingest = sub.add_parser("ingest", help="Verify and extract the raw archive")
    add_ingest_args(p_ingest)
    p_ingest.add_argument("--force", action="store_true", help="Re-extract even if present")

    p_pre = sub.add_parser("preprocess", help="Validate, crop, resize and version the data")
    add_preprocess_args(p_pre)
    p_pre.add_argument("--force", action="store_true", help="Re-process existing images")

    p_run = sub.add_parser("run", help="Run ingest then preprocess")
    add_ingest_args(p_run)
    add_preprocess_args(p_run)
    p_run.add_argument("--force", action="store_true", help="Redo both stages")

    p_convert = sub.add_parser(
        "convert-2026",
        help="Build the FGVC-style dataset from contributed photos in <data-dir>/aeroid_2026/uploads")
    p_convert.add_argument("--version", default="v1",
                         help="Output folder under <data-dir>/aeroid_2026 (default v1)")
    return parser


def run_2026_cloud(args) -> None:
    """Copy the uploads from GCS, convert locally, publish the dataset back."""
    bucket, prefix = gcs.split_uri(args.data_dir)
    root = f"gs://{bucket}" + (f"/{prefix}" if prefix else "") + "/aeroid_2026"
    cache_key = hashlib.sha256(root.encode()).hexdigest()[:16]
    root_dir = args.cache_dir / cache_key
    try:
        gcs.download_prefix(f"{root}/uploads", root_dir / "uploads")
    except gcs.EmptyPrefixError:
        raise SystemExit(f"no uploads found at {root}/uploads") from None
    convert_2026(root_dir, version=args.version)
    gcs.upload_dir(root_dir / args.version, f"{root}/{args.version}")


def run_cloud(args) -> None:
    bucket, prefix = gcs.split_uri(args.data_dir)
    root = f"gs://{bucket}" + (f"/{prefix}" if prefix else "")
    # Separate roots cannot accidentally reuse one another's raw data.
    cache_key = hashlib.sha256(root.encode()).hexdigest()[:16]
    data_dir = args.cache_dir / cache_key
    raw_uri = f"{root}/raw"
    try:
        gcs.download_prefix(raw_uri, data_dir / "raw", skip_existing=not args.force)
    except gcs.EmptyPrefixError:
        if args.command == "preprocess":
            raise SystemExit(f"raw dataset not found at {raw_uri}; use run --download "
                             "or ingest --archive <local archive> first") from None
        # Bootstrap a previously empty cloud root from a verified local archive.
        ingest(data_dir, archive=args.archive, download=args.download, force=args.force)
        gcs.upload_dir(data_dir / "raw", raw_uri, marker="INGEST.json")
    if not (data_dir / "raw" / "INGEST.json").is_file():
        raise SystemExit(f"{raw_uri}/INGEST.json is missing; restore the ingestion "
                         "record to preserve dataset provenance")
    # The cloud raw prefix holds the verified archive and INGEST.json, not the
    # extracted tree. Verify the archive checksum and extract it when needed.
    images_dir = data_dir / "raw" / DATASET_NAME / "data" / "images"
    if count_images(images_dir) != EXPECTED_IMAGES:
        ingest(data_dir, archive=data_dir / "raw" / ARCHIVE_NAME, force=args.force)
    if args.command in ("preprocess", "run"):
        # Cloud raw objects can change between executions. Recreate processed
        # images from the synchronized raw files instead of trusting old JPEGs.
        preprocess(data_dir, shortest_side=args.shortest_side, quality=args.quality,
                   workers=args.workers, force=True)
        gcs.upload_dir(data_dir / "processed", f"{root}/processed")


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    if gcs.is_gcs(args.data_dir):
        try:
            gcs.split_uri(args.data_dir)
        except ValueError as exc:
            parser.error(str(exc))
        if args.command == "convert-2026":
            run_2026_cloud(args)
        else:
            run_cloud(args)
        return
    if args.data_dir.startswith("gs:"):
        parser.error("GCS data roots must start with gs://")
    args.data_dir = Path(args.data_dir).expanduser()
    if args.command == "convert-2026":
        convert_2026(args.data_dir / "aeroid_2026", version=args.version)
        return
    if args.command in ("ingest", "run"):
        ingest(args.data_dir, archive=args.archive, download=args.download, force=args.force)
    if args.command in ("preprocess", "run"):
        preprocess(args.data_dir, shortest_side=args.shortest_side, quality=args.quality,
                   workers=args.workers, force=args.force)


if __name__ == "__main__":
    main()
