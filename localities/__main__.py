"""Unified command line entry point for repository-wide locality operations."""

from __future__ import annotations

import argparse
import json

from .layout import REPOSITORY_ROOT, load_catalog, validate_catalog
from .materialize import materialize_country
from .country import add_cli, run_cli


def materialization_roots() -> dict[str, str]:
    catalog = load_catalog()
    return {
        entry["id"]: entry["path"]
        for entry in catalog["registries"]
        if entry.get("split_materialization")
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("layout", help="validate registry paths and duplicate-code rules")
    add_cli(commands)
    profiles = commands.add_parser("profile-refs", help="export country references for World-Profiles")
    profiles.add_argument("--world-profiles", metavar="FILE", help="cross-check a local world-profiles/v1 snapshot")
    update = commands.add_parser("update-check", help="select impacted countries and replay pinned inputs")
    update.add_argument("--country", action="append", default=[], help="country code (repeatable)")
    update.add_argument("--source", action="append", default=[], help="postal source ID (repeatable)")
    update.add_argument("--changed-path", action="append", default=[], help="repository path (repeatable)")
    update.add_argument("--baseline", help="previous catalogue checkout for automatic change selection")
    update.add_argument("--resume", choices=("retry_source", "permission_review", "extraction_review"))
    update.add_argument("--world-profiles", metavar="FILE")
    update.add_argument("--all", action="store_true", help="replay all countries and postal inputs")
    update.add_argument("--verify", action="store_true", help="run selected offline verifiers")
    balkan = commands.add_parser("balkan", help="audit and index the 11-country Balkan/Central Europe layer")
    balkan.add_argument("balkan_args", nargs=argparse.REMAINDER)
    microstates = commands.add_parser("microstates", help="audit and build six sovereign European microstates")
    microstates.add_argument("microstate_args", nargs=argparse.REMAINDER)
    eastern = commands.add_parser("eastern", help="audit Moldova, Ukraine, Belarus and Russia locality evidence")
    eastern.add_argument("eastern_args", nargs=argparse.REMAINDER)
    crown = commands.add_parser("crown", help="audit Jersey, Guernsey, Isle of Man and Gibraltar")
    crown.add_argument("crown_args", nargs=argparse.REMAINDER)
    restore = commands.add_parser("materialize", help="restore split files for one country")
    roots = materialization_roots()
    restore.add_argument("--registry", choices=sorted(roots), required=True)
    restore.add_argument("--country", required=True)
    args = parser.parse_args()

    if args.command == "update-check":
        from .update_check import update_check
        try:
            result = update_check(countries=args.country, sources=args.source, paths=args.changed_path,
                                  baseline=args.baseline, resume=args.resume, world_profiles=args.world_profiles,
                                  full=args.all, verify=args.verify)
        except (ValueError, OSError, KeyError, TypeError) as error:
            parser.exit(2, str(error) + "\n")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
        if result["status"] == "failed":
            parser.exit(1)
        return

    if args.command == "profile-refs":
        from .world_profiles import export_references
        try:
            result = export_references(world_profiles=args.world_profiles)
        except (ValueError, OSError, KeyError, TypeError) as error:
            parser.exit(2, str(error) + "\n")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
        return

    if args.command == "country":
        try:
            result = run_cli(args)
        except (ValueError, OSError, KeyError) as error:
            parser.exit(2, str(error) + "\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("status") in {"failed", "unsupported"}:
            parser.exit(1)
        return

    if args.command == "layout":
        print(json.dumps(validate_catalog(), sort_keys=True))
        return

    if args.command == "microstates":
        import sqlite3
        from scripts.europe_microstates import main as microstates_main
        try:
            microstates_main(args.microstate_args)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError) as error:
            parser.exit(2, str(error) + "\n")
        return

    if args.command == "eastern":
        import sqlite3
        import zipfile
        import xml.etree.ElementTree as ET
        from scripts.eastern_four_localities import cli as eastern_cli
        try:
            eastern_cli(args.eastern_args)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError,
                zipfile.BadZipFile, ET.ParseError) as error:
            parser.exit(2, str(error) + "\n")
        return

    if args.command == "crown":
        import sqlite3
        from scripts.crown_four_localities import cli as crown_cli
        try:
            crown_cli(args.crown_args)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError) as error:
            parser.exit(2, str(error) + "\n")
        return

    if args.command == "balkan":
        import sqlite3
        import zipfile
        from scripts.balkan_11_localities import cli as balkan_cli
        try:
            balkan_cli(args.balkan_args)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, zipfile.BadZipFile) as error:
            parser.exit(2, str(error) + "\n")
        return

    registry_root = REPOSITORY_ROOT / roots[args.registry]
    for path in materialize_country(registry_root, args.country):
        print(path.relative_to(registry_root))


if __name__ == "__main__":
    main()
