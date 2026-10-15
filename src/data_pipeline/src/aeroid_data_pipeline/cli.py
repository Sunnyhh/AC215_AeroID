"""Command-line entry point: `aeroid-data-pipeline {ingest|preprocess|run}`."""

import argparse
import logging
from pathlib import Path

from aeroid_data_pipeline.common import default_data_dir
from aeroid_data_pipeline.ingest import ingest
from aeroid_data_pipeline.preprocess import preprocess


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aeroid-data-pipeline",
        description="Ingest and preprocess FGVC-Aircraft for AeroID.")
    parser.add_argument("--data-dir", type=Path, default=default_data_dir(),
                        help="Data root containing archive/, raw/ and processed/ "
                             "(default: $AEROID_DATA_DIR or <repo>/data)")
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
    return parser


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    if args.command in ("ingest", "run"):
        ingest(args.data_dir, archive=args.archive, download=args.download, force=args.force)
    if args.command in ("preprocess", "run"):
        preprocess(args.data_dir, shortest_side=args.shortest_side, quality=args.quality,
                   workers=args.workers, force=args.force)


if __name__ == "__main__":
    main()
