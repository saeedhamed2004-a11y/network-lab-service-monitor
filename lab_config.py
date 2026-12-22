"""Shared, deliberately closed Phase 2 lab profile.

All Phase 2 clients and test services are restricted to loopback. The example
account is only for the disposable lab; it must never be used on a real system.
"""

from pathlib import Path

HOST = "127.0.0.1"
DOMAIN = "lab.test"
DNS_PORT = 1053
FTP_PORT = 2121
SSH_PORT = 2222
WHOIS_PORT = 9043
TIMEOUT = 4
USER = "student"
PASSWORD = "lab-training-only"
RUNTIME = Path(__file__).resolve().parent / "lab_runtime"
FTP_ROOT = RUNTIME / "ftp"
HOST_KEY = RUNTIME / "ssh_host_key"
KNOWN_HOSTS = RUNTIME / "known_hosts"
TRANSFER_DIR = RUNTIME / "transfers"
TRANSFER_NAME = "phase2_demo.txt"
TRANSFER_DATA = b"University of Petra - harmless lab transfer sample.\n"
COMMANDS = {
    "lab-info": "echo LAB-SSH-OK",
    "help": "echo ALLOWED-COMMANDS: lab-info help",
}
# Only fixed synthetic records are served; no public DNS lookups or discovery.
DNS_RECORDS = {
    (DOMAIN, "A"): "127.0.0.1",
    (DOMAIN, "AAAA"): "::1",
    (DOMAIN, "MX"): "10 mail.lab.test.",
    (DOMAIN, "NS"): "ns.lab.test.",
    (DOMAIN, "TXT"): '"authorized-local-lab"',
    ("ftp.lab.test", "A"): "127.0.0.1",
    ("ssh.lab.test", "A"): "127.0.0.1",
    ("mail.lab.test", "A"): "127.0.0.1",
    ("ns.lab.test", "A"): "127.0.0.1",
}
# Explicit authorized hostnames/record types to query. The client does not
# derive its answers or query list from the DNS server's record dictionary.
DNS_QUERIES = [(DOMAIN, kind) for kind in ("A", "AAAA", "MX", "NS", "TXT")]
DNS_QUERIES += [(name + "." + DOMAIN, "A") for name in ("ftp", "ssh", "mail", "ns")]
MARKER = {"type": "educational-demo", "message": "LAB-MARKER"}
