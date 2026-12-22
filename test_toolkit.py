#!/usr/bin/env python3
"""Reproducible, loopback-only integration tests (no external targets).

Run after installing requirements. Stop manually running lab services first.
"""

from concurrent.futures import ThreadPoolExecutor
import argparse
import shutil
import ftplib
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

import dns.message
import dns.query
import dns.rcode
import paramiko

from lab_config import (
    HOST,
    DNS_PORT,
    FTP_PORT,
    SSH_PORT,
    KNOWN_HOSTS,
    USER,
    PASSWORD,
    TRANSFER_DATA,
    TRANSFER_DIR,
    TRANSFER_NAME,
)
from protocol import send_request

ROOT = Path(__file__).resolve().parent
passed = []


def verify(label, condition):
    if not condition:
        raise AssertionError(label)
    passed.append(label)
    print("PASS:", label, flush=True)


def cli(*args, expect=0):
    result = subprocess.run(
        [sys.executable, "toolkit.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if result.returncode != expect:
        raise AssertionError("%s: %s\n%s" % (args, result.stdout, result.stderr))
    return result.stdout + result.stderr


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def launch(stack, output, *args):
    f = stack.enter_context(open(output, "w", encoding="utf-8"))
    p = subprocess.Popen(
        [sys.executable, "-u", "toolkit.py", *args],
        cwd=ROOT,
        stdout=f,
        stderr=subprocess.STDOUT,
    )
    stack.callback(stop, p)
    return p


def wait_ready(process, file, marker):
    for _ in range(100):
        if marker in Path(file).read_text(encoding="utf-8", errors="replace"):
            return
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise RuntimeError("Lab startup failed: " + Path(file).read_text())


def request(command):
    return send_request(HOST, 19000, command, timeout=10)


def test_phase1(stack, directory):
    tcp = launch(stack, directory / "tcp.out", "test-service", "tcp", "19101")
    udp = launch(stack, directory / "udp.out", "test-service", "udp", "19102")
    wait_ready(tcp, directory / "tcp.out", "TCP test service listening")
    wait_ready(udp, directory / "udp.out", "UDP echo service listening")
    silent = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
    silent.bind((HOST, 19103))  # receives but never replies
    logs = directory / "logs"
    server = launch(
        stack,
        directory / "server.out",
        "server",
        "--port",
        "19000",
        "--log-dir",
        str(logs),
        "--service",
        "tcp-test:127.0.0.1:19101:tcp",
        "--service",
        "udp-echo:127.0.0.1:19102:udp",
        "--service",
        "silent:127.0.0.1:19103:udp",
    )
    wait_ready(server, directory / "server.out", "Log file:")
    verify(
        "CHECK client TCP responding",
        "Responding" in cli("check", HOST, "19000", "tcp-test"),
    )
    verify("CHECK UDP responding", request("CHECK udp-echo") == ["OK Responding"])
    verify("Unknown service", request("CHECK unknown") == ["OK Unknown service"])
    verify(
        "MEASURE client three successful TCP attempts",
        "Successful attempts: 3 / 3" in cli("measure", HOST, "19000", "tcp-test", "3"),
    )
    verify(
        "MEASURE UDP three successful attempts",
        "successful=3" in request("MEASURE udp-echo 3")[-1],
    )
    with ThreadPoolExecutor(max_workers=3) as executor:
        slow = executor.submit(request, "MEASURE silent 2")
        time.sleep(0.15)
        before = time.perf_counter()
        hist = request("HISTORY tcp-test")
        fast_time = time.perf_counter() - before
        fast_check = executor.submit(request, "CHECK udp-echo")
        verify(
            "HISTORY and CHECK remain responsive during slow MEASURE",
            fast_time < 1.5
            and hist[0].startswith("OK ")
            and fast_check.result() == ["OK Responding"]
            and not slow.done(),
        )
        verify("MEASURE reports two UDP timeouts", "timeouts=2" in slow.result()[-1])
    stop(tcp)
    stop(udp)
    verify(
        "Stopped TCP service refused",
        request("CHECK tcp-test") == ["OK Connection refused"],
    )
    verify(
        "Stopped UDP service not responding",
        request("CHECK udp-echo")[0] in ("OK Connection refused", "OK No response"),
    )
    history = cli("history", HOST, "19000", "--service", "tcp-test")
    verify(
        "HISTORY client filters service and shows state change",
        "Responding" in history
        and "Connection refused" in history
        and "udp-echo" not in history,
    )
    verify(
        "Invalid port rejected",
        "invalid port" in cli("check", HOST, "99999", "tcp-test", expect=2),
    )
    verify(
        "Invalid attempts rejected",
        "attempts must be" in cli("measure", HOST, "19000", "tcp-test", "21", expect=2),
    )
    for cmd in ("MEASURE tcp-test ²", "CHECK bad|name", "UNKNOWN"):
        try:
            request(cmd)
        except Exception as exc:
            verify("Invalid request rejected: " + cmd, "Server error" in str(exc))
        else:
            raise AssertionError("Invalid request accepted")
    with ThreadPoolExecutor(max_workers=40) as executor:
        responses = list(executor.map(lambda _: request("CHECK tcp-test"), range(40)))
    verify(
        "40 concurrent requests return complete responses",
        responses == [["OK Connection refused"]] * 40,
    )
    log = next(logs.glob("*.log")).read_text()
    verify(
        "Individual check log includes target port protocol result and attempts",
        "target=127.0.0.1 | port=19101 | protocol=tcp | attempt=1 | outcome=Responding"
        in log
        and "attempt=2 | outcome=No response" in log,
    )
    verify(
        "Concurrent log entries are complete",
        sum("request='CHECK tcp-test'" in line for line in log.splitlines()) == 42,
    )
    (directory / "phase1_sample.log").write_text(log, encoding="utf-8")


def test_phase2(stack, directory):
    lab = launch(stack, directory / "lab.out", "lab")
    wait_ready(lab, directory / "lab.out", "Phase 2 lab ready")
    recon = cli("recon")
    print("\n" + recon)
    verify(
        "DNS enumeration, two banners and synthetic WHOIS",
        all(
            s in recon
            for s in (
                "lab.test",
                "AAAA",
                "MX",
                "NS",
                "TXT",
                "ftp.lab.test",
                "220 University Lab FTP ready",
                "SSH-2.0-LabMonitor",
                "Domain Name: LAB.TEST",
            )
        ),
    )
    query = dns.message.make_query("not-in-profile.lab.test.", "A")
    answer = dns.query.udp(query, HOST, port=DNS_PORT, timeout=4)
    verify(
        "Unknown DNS name returns NXDOMAIN without forwarding",
        answer.rcode() == dns.rcode.NXDOMAIN,
    )
    ftp_result = cli("ftp")
    print(ftp_result)
    verify(
        "FTP login and round-trip transfer match original bytes",
        "verified (52 bytes)" in ftp_result
        and (TRANSFER_DIR / TRANSFER_NAME).read_bytes() == TRANSFER_DATA,
    )
    with ftplib.FTP(timeout=4) as ftp:
        ftp.connect(HOST, FTP_PORT)
        try:
            ftp.login(USER, "incorrect-training-password")
        except ftplib.error_perm:
            verify("FTP rejects invalid password", True)
        else:
            raise AssertionError("Unexpected FTP login")
    ssh = cli("ssh")
    print(ssh)
    verify("SSH pinned key, valid login and approved command", "LAB-SSH-OK" in ssh)
    verify(
        "Second approved SSH command",
        "ALLOWED-COMMANDS" in cli("ssh", "--command", "help"),
    )

    def connect(password):
        client = paramiko.SSHClient()
        client.load_host_keys(str(KNOWN_HOSTS))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(
            HOST,
            port=SSH_PORT,
            username=USER,
            password=password,
            allow_agent=False,
            look_for_keys=False,
            timeout=4,
            auth_timeout=4,
        )
        return client

    with paramiko.SSHClient() as client:
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        try:
            client.connect(
                HOST,
                port=SSH_PORT,
                username=USER,
                password=PASSWORD,
                allow_agent=False,
                look_for_keys=False,
                timeout=4,
            )
        except paramiko.SSHException:
            verify("SSH refuses untrusted host key", True)
        else:
            raise AssertionError("Unknown host accepted")
    try:
        connect("incorrect-training-password")
    except paramiko.AuthenticationException:
        verify("SSH rejects invalid password", True)
    else:
        raise AssertionError("Unexpected SSH login")
    with connect(PASSWORD) as client:
        try:
            client.exec_command("not-approved-demo-command", timeout=4)
        except paramiko.SSHException:
            verify("SSH server rejects non-allowlisted command", True)
        else:
            raise AssertionError("Unexpected command accepted")
    demo = cli("demo")
    print(demo)
    verify(
        "Marker simulation accepts only approved inert JSON",
        "approved marker: ACCEPTED" in demo and demo.count("BLOCKED") == 2,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        help="optional directory for actual Phase 1 sample log",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        directory = Path(tmp)
        test_phase1(stack, directory)
        print("\nPhase 2")
        test_phase2(stack, directory)
        print("\nTOTAL: %d checks passed." % len(passed))
        if args.evidence_dir:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(
                directory / "phase1_sample.log", args.evidence_dir / "phase1_sample.log"
            )


if __name__ == "__main__":
    main()
