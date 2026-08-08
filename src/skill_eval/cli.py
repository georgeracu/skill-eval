"""Command line surface. iterate and feedback arrive with the judge."""

import argparse
import json
import sys
from pathlib import Path

from . import SkillEvalError, __version__, adapters, evalpack, preflight, workspace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skill-eval")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", metavar="command")

    flight = commands.add_parser(
        "preflight", help="report the skill, its workspace, and its eval pack as JSON"
    )
    flight.add_argument("skill_path", type=Path)
    flight.set_defaults(handler=_preflight)

    check = commands.add_parser("validate", help="schema-check a skill's eval pack")
    check.add_argument("skill_path", type=Path)
    check.set_defaults(handler=_validate)

    snap = commands.add_parser(
        "snapshot", help="copy the skill into its workspace as the next iteration's baseline"
    )
    snap.add_argument("--skill", dest="skill_path", required=True, type=Path)
    snap.set_defaults(handler=_snapshot)

    health = commands.add_parser("doctor", help="check the runtime the runs will go through")
    health.add_argument("--adapter", default=adapters.DEFAULT_ADAPTER)
    health.add_argument(
        "--model",
        help="also spend one very small run on this model to confirm the response shape",
    )
    health.add_argument(
        "--bare",
        action="store_true",
        help="check the isolated mode, which keeps user-level context out of a run "
        "but needs an API key because it never reads OAuth or the keychain",
    )
    health.set_defaults(handler=_doctor)

    return parser


def _preflight(args: argparse.Namespace) -> int:
    print(json.dumps(preflight.run(args.skill_path).as_dict(), indent=2))
    return 0


def _validate(args: argparse.Namespace) -> int:
    path = evalpack.pack_path(preflight.resolve_skill(args.skill_path))
    pack = evalpack.load(path)
    print(f"{path}: {len(pack['evals'])} case(s), schema ok")
    return 0


def _snapshot(args: argparse.Namespace) -> int:
    result = preflight.run(args.skill_path)
    destination = workspace.snapshot(Path(result.skill_path), Path(result.workspace))
    print(f"snapshot written to {destination}")
    return 0


def _doctor(args: argparse.Namespace) -> int:
    options = {"bare": True} if args.bare else {}
    try:
        adapter = adapters.get(args.adapter, **options)
    except TypeError as exc:
        raise adapters.AdapterError(f"{args.adapter} has no bare mode") from exc
    health = adapter.check(model=args.model)
    print(json.dumps(health.as_dict(), indent=2))
    return 0 if health.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 1
    try:
        return args.handler(args)
    except SkillEvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
