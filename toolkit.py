#!/usr/bin/env python3
"""Unified CLI: retains the original Phase 1 programs and adds Phase 2."""

import argparse
import getpass
import importlib
import sys

PHASE1 = {
    "server": "server",
    "check": "client_status",
    "measure": "client_response_time",
    "history": "client_history",
    "test-service": "lab_services",
}


def main():
    # Existing argument contracts are preserved for each Phase 1 program.
    if len(sys.argv) > 1 and sys.argv[1] in PHASE1:
        name = sys.argv.pop(1)
        importlib.import_module(PHASE1[name]).main()
        return 0
    parser = argparse.ArgumentParser(
        description="Network Lab Service Monitor - Phases 1 and 2",
        epilog="Phase 1: server, check, measure, history, test-service. "
        "Use e.g. python toolkit.py check --help for their arguments.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("lab", help="start loopback Phase 2 services")
    sub.add_parser("recon", help="local DNS enumeration, banners and WHOIS")
    for name in ("ftp", "ssh"):
        module = sub.add_parser(
            name, help="authorized local %s interaction" % name.upper()
        )
        module.add_argument(
            "--prompt-password",
            action="store_true",
            help="prompt for the training password instead of the demo default",
        )
        if name == "ssh":
            module.add_argument(
                "--command", choices=["lab-info", "help"], default="lab-info"
            )
    sub.add_parser("demo", help="safe in-memory marker simulation")
    args = parser.parse_args()
    try:
        if args.action == "lab":
            from phase2_lab import main as run_lab

            run_lab()
            return 0
        from phase2_modules import run_module
        from lab_config import PASSWORD
    except ModuleNotFoundError as exc:
        print(
            "Install dependencies: python -m pip install -r requirements.txt (%s)" % exc
        )
        return 1
    password = (
        getpass.getpass("Lab password: ")
        if getattr(args, "prompt_password", False)
        else PASSWORD
    )
    return run_module(args.action, getattr(args, "command", "lab-info"), password)


if __name__ == "__main__":
    sys.exit(main())
