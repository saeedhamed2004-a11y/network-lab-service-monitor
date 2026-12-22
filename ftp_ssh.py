"""Requirement 2: login verification, file transfer and predefined commands."""

import ftplib
import hashlib
import io

import paramiko

from lab_config import (
    HOST,
    FTP_PORT,
    SSH_PORT,
    USER,
    PASSWORD,
    TIMEOUT,
    KNOWN_HOSTS,
    TRANSFER_DIR,
    TRANSFER_NAME,
    TRANSFER_DATA,
    COMMANDS,
)


def ftp_interaction(audit, password=PASSWORD):
    """Verify one login; upload and retrieve one fixed harmless sample."""
    with ftplib.FTP(timeout=TIMEOUT) as ftp:
        ftp.connect(HOST, FTP_PORT)
        ftp.login(USER, password)
        print("FTP login: verified")
        audit.write("FTP target=127.0.0.1 port=%d login=verified" % FTP_PORT)
        ftp.storbinary("STOR " + TRANSFER_NAME, io.BytesIO(TRANSFER_DATA))
        received = io.BytesIO()
        ftp.retrbinary("RETR " + TRANSFER_NAME, received.write)
        data = received.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        expected_digest = hashlib.sha256(TRANSFER_DATA).hexdigest()
        if data != TRANSFER_DATA or digest != expected_digest:
            raise RuntimeError("FTP integrity check failed")
        TRANSFER_DIR.mkdir(parents=True, exist_ok=True)
        (TRANSFER_DIR / TRANSFER_NAME).write_bytes(data)
        print("FTP upload/download: verified (%d bytes)" % len(data))
        print("SHA-256:", digest)
        audit.write("FTP transfer bytes=%d integrity=verified" % len(data))
        return digest


def ssh_interaction(audit, command="lab-info", password=PASSWORD):
    """Verify the pinned host and one login, then run one allowlisted command."""
    if command not in COMMANDS:
        raise ValueError("Command must be one of the predefined choices")
    if not KNOWN_HOSTS.is_file():
        raise RuntimeError("Start phase2_lab.py first to initialize the SSH host key")
    with paramiko.SSHClient() as client:
        client.load_host_keys(str(KNOWN_HOSTS))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(
            HOST,
            port=SSH_PORT,
            username=USER,
            password=password,
            allow_agent=False,
            look_for_keys=False,
            timeout=TIMEOUT,
            auth_timeout=TIMEOUT,
            banner_timeout=TIMEOUT,
        )
        print("SSH login: verified (pinned host key)")
        audit.write("SSH target=127.0.0.1 port=%d login=verified" % SSH_PORT)
        # Only values in this fixed mapping can reach the authorized lab service.
        _, stdout, stderr = client.exec_command(COMMANDS[command], timeout=TIMEOUT)
        output = stdout.read().decode("utf-8", "replace").strip()
        if stdout.channel.recv_exit_status() != 0:
            raise RuntimeError("SSH command failed")
        print("SSH predefined command [%s]: %s" % (command, output))
        audit.write("SSH command=%s outcome=success" % command)
        return output
