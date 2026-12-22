#!/usr/bin/env python3
"""Run the disposable, loopback-only Phase 2 services in one terminal.

Real protocol servers for DNS, FTP and SSH; a synthetic WHOIS registry.
The SSH server implements only two exact canned echo commands; it never
opens a shell, invokes subprocesses, or executes commands on the host.
"""

import hmac
import logging
import socketserver
import threading
from pathlib import Path

import dns.flags
import dns.message
import dns.rdata
import dns.rcode
import dns.rdatatype
import dns.rrset
import paramiko
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

from lab_config import (
    HOST,
    DOMAIN,
    DNS_PORT,
    FTP_PORT,
    SSH_PORT,
    WHOIS_PORT,
    DNS_RECORDS,
    USER,
    PASSWORD,
    FTP_ROOT,
    HOST_KEY,
    KNOWN_HOSTS,
    TIMEOUT,
    COMMANDS,
)
from server import Logger


class ThreadedTCP(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class ThreadedUDP(socketserver.ThreadingUDPServer):
    allow_reuse_address = True
    daemon_threads = True


class DNSHandler(socketserver.BaseRequestHandler):
    def handle(self):
        packet, sock = self.request
        try:
            query = dns.message.from_wire(packet)
            response = dns.message.make_response(query)
            response.flags |= dns.flags.AA
            response.flags &= ~dns.flags.RA
            if len(query.question) != 1:
                response.set_rcode(dns.rcode.FORMERR)
            else:
                question = query.question[0]
                name = str(question.name).rstrip(".").lower()
                kind = dns.rdatatype.to_text(question.rdtype)
                value = DNS_RECORDS.get((name, kind))
                if value is not None:
                    response.answer.append(
                        dns.rrset.from_text(question.name, 60, "IN", kind, value)
                    )
                elif name not in {n for n, _ in DNS_RECORDS}:
                    response.set_rcode(dns.rcode.NXDOMAIN)
            sock.sendto(response.to_wire(), self.client_address)
        except Exception:
            # An invalid packet is ignored, never forwarded.
            return


class WhoisHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(TIMEOUT)
        try:
            requested = self.rfile.readline(128).decode("ascii").strip().lower()
            if requested == DOMAIN:
                reply = (
                    "Domain Name: LAB.TEST\r\n"
                    "Registry: UNIVERSITY TRAINING FIXTURE (synthetic)\r\n"
                    "Registrant: Local Lab Demo\r\n"
                    "Name Server: NS.LAB.TEST\r\n"
                    "Status: educational-only\r\n"
                )
            else:
                reply = "No match in local training registry.\r\n"
            self.wfile.write(reply.encode("ascii"))
        except (OSError, UnicodeError):
            pass


class RestrictedSSH(paramiko.ServerInterface):
    def __init__(self, audit):
        self.audit = audit
        self.ready = threading.Event()
        self.command = None

    def get_allowed_auths(self, username):
        return "password"

    def check_auth_password(self, username, password):
        valid = hmac.compare_digest(
            username.encode("utf-8"), USER.encode("utf-8")
        ) and hmac.compare_digest(password.encode("utf-8"), PASSWORD.encode("utf-8"))
        self.audit.write("SSH login outcome=" + ("accepted" if valid else "denied"))
        return paramiko.AUTH_SUCCESSFUL if valid else paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return (
            paramiko.OPEN_SUCCEEDED
            if kind == "session"
            else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
        )

    def check_channel_exec_request(self, channel, command):
        # Exact matches only, no OS command invocation of any kind.
        allowed = {v.encode("ascii"): v for v in COMMANDS.values()}
        if command not in allowed:
            self.audit.write("SSH policy outcome=denied (command not in allowlist)")
            return False
        self.command = allowed[command]
        self.ready.set()
        return True

    def check_channel_shell_request(self, channel):
        self.audit.write("SSH policy outcome=denied (interactive shell)")
        return False


def make_ssh_handler(key, audit):
    class SSHHandler(socketserver.BaseRequestHandler):
        def handle(self):
            transport = paramiko.Transport(self.request)
            transport.local_version = "SSH-2.0-LabMonitor"
            # A banner-only read deliberately ends before SSH negotiation.
            # The lab audit records this as an incomplete handshake.
            transport.set_log_channel("phase2.lab.ssh")
            logging.getLogger("phase2.lab.ssh").setLevel(logging.CRITICAL)
            transport.add_server_key(key)
            server = RestrictedSSH(audit)
            try:
                transport.start_server(server=server)
                channel = transport.accept(TIMEOUT)
                if channel is not None:
                    if server.ready.wait(TIMEOUT):
                        # The output is a fixed response corresponding to the
                        # approved echo command; no real shell is started.
                        output = server.command.removeprefix("echo ") + "\n"
                        channel.sendall(output.encode("ascii"))
                        channel.send_exit_status(0)
                        audit.write("SSH approved command outcome=success")
                    channel.close()
            except (OSError, EOFError, paramiko.SSHException):
                # Banner-only connections and failed authentication are expected.
                audit.write("SSH session outcome=incomplete handshake or disconnected")
            finally:
                transport.close()

    return SSHHandler


def prepare_runtime():
    FTP_ROOT.mkdir(parents=True, exist_ok=True)
    if not HOST_KEY.exists():
        paramiko.RSAKey.generate(2048).write_private_key_file(str(HOST_KEY))
    key = paramiko.RSAKey.from_private_key_file(str(HOST_KEY))
    # Pin the generated key locally; never auto-accept an unknown SSH server.
    KNOWN_HOSTS.write_text(
        "[%s]:%d %s %s\n" % (HOST, SSH_PORT, key.get_name(), key.get_base64()),
        encoding="ascii",
    )
    return key


def main():
    key = prepare_runtime()
    audit = Logger(str(Path(__file__).resolve().parent / "logs"))
    servers = []
    threads = []
    ftp = None
    try:
        servers.append(ThreadedUDP((HOST, DNS_PORT), DNSHandler))
        servers.append(ThreadedTCP((HOST, WHOIS_PORT), WhoisHandler))
        servers.append(ThreadedTCP((HOST, SSH_PORT), make_ssh_handler(key, audit)))
        authorizer = DummyAuthorizer()
        authorizer.add_user(USER, PASSWORD, str(FTP_ROOT), perm="elrw")

        # No anonymous login, no deletes, no paths outside the lab FTP root.
        class LabFTP(FTPHandler):
            def on_login(self, username):
                audit.write("FTP login outcome=accepted")

            def on_login_failed(self, username, password):
                audit.write("FTP login outcome=denied")

            def on_file_received(self, file):
                audit.write("FTP upload outcome=success")

            def on_file_sent(self, file):
                audit.write("FTP download outcome=success")

        LabFTP.authorizer = authorizer
        LabFTP.banner = "University Lab FTP ready"
        LabFTP.auth_failed_timeout = 0
        ftp = FTPServer((HOST, FTP_PORT), LabFTP)
        for srv in servers:
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            threads.append(thread)
        thread = threading.Thread(
            target=ftp.serve_forever,
            kwargs={"timeout": 0.2, "handle_exit": False},
            daemon=True,
        )
        thread.start()
        threads.append(thread)
        print("Phase 2 lab ready on 127.0.0.1", flush=True)
        print(
            "DNS UDP %d | WHOIS TCP %d | FTP TCP %d | SSH TCP %d"
            % (DNS_PORT, WHOIS_PORT, FTP_PORT, SSH_PORT),
            flush=True,
        )
        print(
            "Training login: student / lab-training-only (local lab only)", flush=True
        )
        print("Press Ctrl+C to stop.", flush=True)
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nStopping lab.")
    except OSError as exc:
        raise SystemExit("Cannot start local lab: %s" % exc)
    finally:
        if ftp is not None:
            ftp.close_all()
        for srv in servers:
            # shutdown only for instances that reached serve_forever.
            if threads:
                srv.shutdown()
            srv.server_close()
        for thread in threads:
            thread.join(timeout=2)
        audit.close()


if __name__ == "__main__":
    main()
