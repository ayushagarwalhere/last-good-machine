import argparse
from pathlib import Path

from .platform_gate import cleanup_receipt, load_settings, run_gate
from .sprites import PlatformError


def main():
    parser = argparse.ArgumentParser(prog="lgm")
    commands = parser.add_subparsers(dest="command", required=True)
    platform = commands.add_parser("platform", help="verify the real Sprite/Box gate")
    actions = platform.add_subparsers(dest="action", required=True)
    verify = actions.add_parser(
        "verify", help="write a preflight or real verification receipt"
    )
    verify.add_argument(
        "--live",
        action="store_true",
        help="create three disposable Sprites (usage charges apply), test, then delete them",
    )
    verify.add_argument("--env-file", type=Path, default=Path(".env"))
    cleanup = actions.add_parser(
        "cleanup", help="retry cleanup for one interrupted gate run"
    )
    cleanup.add_argument("receipt", type=Path)
    cleanup.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    try:
        settings = load_settings(args.env_file)
        if args.action == "cleanup":
            receipt, code = cleanup_receipt(args.receipt, settings)
        else:
            receipt, code = run_gate(settings, args.live)
    except (PlatformError, OSError, ValueError) as error:
        print(
            "Platform probe could not start:",
            error.code
            if isinstance(error, PlatformError)
            else "invalid_local_configuration",
        )
        return 2
    print("Platform gate:", receipt.data["status"])
    print("Receipt:", receipt.path)
    if receipt.data.get("blocker"):
        print("Blocked:", receipt.data["blocker"])
    if receipt.data.get("error"):
        print("Error:", receipt.data["error"])
    print("Cleanup:", receipt.data["cleanup"])
    for name, status in receipt.data["checks"].items():
        print(f"  {name}: {status}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
