"""Validate fixture or downloaded OpenRCA layout without exposing labels."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from inspect_rca_eval.dataset import load_fixture_dataset, load_openrca_dataset


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_root", nargs="?", help="OpenRCA repository or dataset directory")
    parser.add_argument("--system", default="Bank", help="Bank, Telecom, or Market/cloudbed-N")
    parser.add_argument(
        "--fixtures", action="store_true", help="validate bundled contract fixtures"
    )
    parser.add_argument("--limit", type=int, default=None)
    return parser


def main() -> None:
    """Run validation and print a machine-readable, non-label summary."""

    args = _parser().parse_args()
    if args.fixtures:
        dataset = load_fixture_dataset()
    elif args.data_root:
        dataset = load_openrca_dataset(Path(args.data_root), args.system, args.limit)
    else:
        raise SystemExit("provide data_root or pass --fixtures")
    metadata = [sample.metadata or {} for sample in dataset]
    source_kinds = sorted({item["source_kind"] for item in metadata})
    fingerprints = sorted({item["dataset_sha256"] for item in metadata})
    scopes = sorted({item["fingerprint_scope"] for item in metadata})
    print(
        json.dumps(
            {
                "valid": True,
                "dataset": dataset.name,
                "samples": len(dataset),
                "source_kinds": source_kinds,
                "dataset_sha256": fingerprints,
                "fingerprint_scope": scopes,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
