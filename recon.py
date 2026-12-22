"""Requirement 1: DNS enumeration, banner grabbing and WHOIS lookup (local lab)."""

import socket

import dns.message
import dns.query
import dns.rcode

from lab_config import (
    HOST,
    DOMAIN,
    DNS_PORT,
    FTP_PORT,
    SSH_PORT,
    WHOIS_PORT,
    DNS_QUERIES,
    TIMEOUT,
)


def get_banner(port):
    """Read a single greeting from a configured local service; never scan."""
    if port not in (FTP_PORT, SSH_PORT):
        raise ValueError("Banner target is outside the lab profile")
    with socket.create_connection((HOST, port), timeout=TIMEOUT) as conn:
        conn.settimeout(TIMEOUT)
        with conn.makefile("rb") as stream:
            banner = stream.readline(512).decode("utf-8", "replace").strip()
    if not banner:
        raise RuntimeError("No greeting received")
    return banner


def dns_enumeration():
    """Enumerate exact synthetic records using DNS on the local UDP service."""
    results = []
    for name, kind in DNS_QUERIES:
        query = dns.message.make_query(name + ".", kind)
        reply = dns.query.udp(query, HOST, port=DNS_PORT, timeout=TIMEOUT)
        if reply.rcode() != dns.rcode.NOERROR or not reply.answer:
            raise RuntimeError("DNS record missing: %s %s" % (name, kind))
        for rrset in reply.answer:
            results.extend((name, kind, str(record)) for record in rrset)
    return results


def whois_lookup():
    """Perform a WHOIS-style TCP request against the synthetic registry only."""
    with socket.create_connection((HOST, WHOIS_PORT), timeout=TIMEOUT) as conn:
        conn.sendall((DOMAIN + "\r\n").encode("ascii"))
        conn.settimeout(TIMEOUT)
        with conn.makefile("rb") as stream:
            data = stream.read(4097)
    if len(data) > 4096 or not data:
        raise RuntimeError("Invalid WHOIS response")
    return data.decode("utf-8", "replace").strip()


def reconnaissance(audit):
    print("DNS enumeration (authorized lab records):")
    records = dns_enumeration()
    for name, kind, value in records:
        print("  %-16s %-5s %s" % (name, kind, value))
    audit.write(
        "RECON DNS target=127.0.0.1 port=%d records=%d outcome=success"
        % (DNS_PORT, len(records))
    )
    print("\nBanners:")
    for name, port in (("FTP", FTP_PORT), ("SSH", SSH_PORT)):
        print("  %s: %s" % (name, get_banner(port)))
        audit.write("RECON banner target=127.0.0.1 port=%d outcome=success" % port)
    print("\nWHOIS (synthetic laboratory registry):\n" + whois_lookup())
    audit.write("RECON WHOIS target=127.0.0.1 port=%d outcome=success" % WHOIS_PORT)
