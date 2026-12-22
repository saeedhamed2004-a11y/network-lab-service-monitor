"""Run one Phase 2 module and write its audit log."""

from pathlib import Path

from demo import educational_demo
from ftp_ssh import ftp_interaction, ssh_interaction
from lab_config import PASSWORD
from recon import reconnaissance
from server import Logger

LOGS = Path(__file__).resolve().parent / "logs"


def run_module(action, command="lab-info", password=PASSWORD):
    audit = Logger(str(LOGS))
    try:
        if action == "recon":
            reconnaissance(audit)
        elif action == "ftp":
            ftp_interaction(audit, password)
        elif action == "ssh":
            ssh_interaction(audit, command, password)
        elif action == "demo":
            educational_demo(audit)
        else:
            raise ValueError("Unknown module")
        return 0
    except Exception as exc:
        # Do not put passwords or user-controlled data in logs.
        audit.write(
            "Phase2 module=%s outcome=failure exception=%s"
            % (action, type(exc).__name__)
        )
        print("Error: %s: %s" % (type(exc).__name__, exc))
        return 1
    finally:
        audit.close()
