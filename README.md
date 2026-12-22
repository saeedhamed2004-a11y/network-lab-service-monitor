# Network Lab Service Monitor — Phases 1 & 2

University of Petra — Information & Network Security Programming (605346), Group 4, 2026–2027.

## Team

| Member | Student ID | Original Phase 1 role | Phase 2 responsibility |
|---|---|---|---|
| Iyad Nader Ahmad Al-Saadi | 202211140_IS | Server, shared state and logs | Integration, lab server |
| Ahmad Rizq Dheeb Ali | 202210826_IS | CHECK client, testing | Educational simulation and validation |
| Saeed Salah Mohammad Jumaa Hamed | 202210117_IS | MEASURE client, testing | FTP and SSH interaction |
| Sarah Emad Mohammad Nabil Al-Beera | 202310119_IS | HISTORY client, report | DNS, banner and WHOIS |

Repository: https://github.com/saeedhamed2004-a11y/network-lab-service-monitor  

## 1. Setup

Install Python 3.11 or 3.12 (verified using Python 3.12). Extract the ZIP, open a terminal in the extracted project folder, then:

```sh
python --version
python -m venv .venv
```

Activate the virtual environment.

**Windows PowerShell**
```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS/Linux**
```sh
source .venv/bin/activate
```

Install the exact tested dependencies:
```sh
python -m pip install -r requirements.txt
python toolkit.py --help
```

On Windows, if PowerShell blocks activation, use `.\.venv\Scripts\python.exe` instead of `python` in each command. Phase 1 itself needs no third-party libraries. Keep all Phase 2 services on localhost.

## 2. Phase 1: service monitoring demonstration

Open separate terminals in the same project folder, activate the environment in each, and run:

```sh
# Terminal 1: TCP fixture
python toolkit.py test-service tcp 9101

# Terminal 2: UDP fixture
python toolkit.py test-service udp 9102

# Terminal 3: central monitoring server
python toolkit.py server --port 9000
```

Terminal 4 (client commands):
```sh
python toolkit.py check 127.0.0.1 9000 tcp-test
python toolkit.py check 127.0.0.1 9000 udp-echo
python toolkit.py measure 127.0.0.1 9000 tcp-test 3
python toolkit.py measure 127.0.0.1 9000 udp-echo 3
python toolkit.py history 127.0.0.1 9000
python toolkit.py history 127.0.0.1 9000 --service tcp-test
```

Run status and measurement from separate terminals while retrieving history. Stop the TCP service with Ctrl+C in Terminal 1, then run CHECK and HISTORY again. Stop the UDP fixture independently and repeat.

Expected output (timings vary):
```
Service 'tcp-test': Responding
Response times for 'tcp-test':
  Attempt 1: ... ms   Responding
Successful attempts: 3 / 3
Timeouts: 0
Other failures: 0
Service 'tcp-test': Connection refused
```

The original filenames still work:
```sh
python server.py --port 9000
python client_status.py 127.0.0.1 9000 tcp-test
python client_response_time.py 127.0.0.1 9000 tcp-test 3
python client_history.py 127.0.0.1 9000 --service tcp-test
```

Use only localhost or separately approved lab systems in Phase 1. Authorized fixtures can be configured using repeatable `--service NAME:HOST:PORT:PROTO` arguments. For example, with the local fixtures above:
```sh
python server.py --port 9000 --service tcp-test:127.0.0.1:9101:tcp --service udp-echo:127.0.0.1:9102:udp
```

### Phase 1 protocol and implementation

- TCP transport between clients and monitoring server. One bounded, newline-terminated UTF-8 request per connection. Responses start with OK or ERROR and end when the server closes the socket.
- CHECK service: status. MEASURE service attempts: one outcome and successful round-trip measurement per attempt, then success/timeout/failure totals. HISTORY [service]: recent timestamped results, optionally filtered.
- The server uses a thread per accepted client; slow checks and history reads do not block one another. Shared history and file writes use separate locks. The bounded history store retains up to 1,000 checks and returns the latest 20 matching results.
- Each service check uses a 2-second socket timeout; the client and server limit measurements to 1–20 attempts. Invalid ports, malformed requests, hostname failures, timeouts and connection errors are handled.
- Logging records every individual check with timestamp, service, target, port, protocol, attempt, outcome and successful elapsed time. Every client request also has a separate request summary in `logs/monitor_*.log`. Individual check entries and summaries intentionally differ; both are useful.

## 3. Phase 2: run the authorized local lab

In a new terminal:

```sh
python toolkit.py lab
```

This starts local DNS (UDP 1053), WHOIS (TCP 9043), FTP (TCP 2121) and SSH (TCP 2222) servers, bound to 127.0.0.1 only. It also generates an SSH host key and matching known_hosts file inside the ignored `lab_runtime/` folder. Do not copy the private key into the submission.

Keep the lab running and use another terminal for these commands.

### Automated reconnaissance

```sh
python toolkit.py recon
```

Queries synthetic DNS records for lab.test and four authorized candidate hostnames; reads FTP and SSH protocol greetings; performs a TCP WHOIS-style query to a synthetic registry. No internet queries, port scanning, or public WHOIS requests occur.

Expected:
```
lab.test          A     127.0.0.1
lab.test          MX    10 mail.lab.test.
FTP: 220 University Lab FTP ready
SSH: SSH-2.0-LabMonitor
Domain Name: LAB.TEST
Registry: UNIVERSITY TRAINING FIXTURE (synthetic)
```

### FTP and SSH interaction

```sh
python toolkit.py ftp
python toolkit.py ssh
python toolkit.py ssh --command help
```

The default credentials are for this disposable local training account only: `student` / `lab-training-only`. Use `--prompt-password` to enter the training password or demonstrate a single rejected login. Do not enter real credentials. FTP verifies login, uploads one fixed harmless file, then downloads it and validates the bytes and SHA-256 hash. The file is copied to `lab_runtime/transfers/phase2_demo.txt`. FTP is plaintext and only appropriate here on an isolated loopback fixture; production systems should use SFTP or FTPS instead.

SSH checks the pinned locally generated host key before authenticating. The client and server allow only two predefined echo actions: **lab-info** and **help**. The server returns their fixed output over an SSH exec channel without invoking an OS shell. Arbitrary commands, interactive shells, key forwarding and external targets are not supported. File transfer is demonstrated via FTP; SSH demonstrates login and restricted command execution.

Expected:
```
FTP login: verified
FTP upload/download: verified (52 bytes)
SSH login: verified (pinned host key)
SSH predefined command [lab-info]: LAB-SSH-OK
```

### Controlled educational security demonstration

```sh
python toolkit.py demo
```

The demonstration parses an inert JSON marker in memory. It accepts one exact training marker and rejects an unexpected marker and malformed JSON. It models input validation and detection, not actual malware or exploitation.

Expected:
```
approved marker: ACCEPTED (LAB-MARKER observed; no code executed)
unexpected marker: BLOCKED (schema or marker policy)
malformed message: BLOCKED (invalid JSON)
```

## 4. Testing and evidence

Stop manually started fixture servers before automated tests. Run:

```sh
python test_toolkit.py
```

The integration suite starts and stops its own loopback services. It checks both original clients and protocol paths, concurrent requests and history during a timeout, per-attempt logs, malformed input, nine DNS answers, banner and WHOIS results, valid and invalid FTP/SSH logins, SSH host-key rejection, non-allowlisted SSH command rejection and inert marker validation. The included `evidence/TEST_RESULTS.txt` is actual terminal output from a full run, and `evidence/phase1_sample.log` is the generated monitoring log. The automated run used Linux with Python 3.12.

## 5. File map

| File | Responsibility |
|---|---|
| `toolkit.py` | Single CLI routing Phase 1 and Phase 2 |
| `server.py` | Threaded monitoring server, individual check and request logs |
| `client_status.py` | CHECK client |
| `client_response_time.py` | MEASURE client |
| `client_history.py` | HISTORY client |
| `protocol.py` | Shared transport, validation and error handling |
| `lab_services.py` | Phase 1 localhost TCP/UDP fixtures |
| `lab_config.py` | Closed lab profile, DNS fixture records, defined commands and sample |
| `phase2_lab.py` | Real DNS, FTP and SSH laboratory endpoints; synthetic WHOIS registry |
| `recon.py` | DNS enumeration, banner grabbing, WHOIS lookup |
| `ftp_ssh.py` | Login verification, file transfer, predefined SSH commands |
| `demo.py` | Safe educational payload simulation |
| `phase2_modules.py` | Runs the selected Phase 2 module and audits failures |
| `test_toolkit.py` | Repeatable integration test suite |
| `requirements.txt` | Pinned third-party runtime dependencies |
| `report/Technical_Report.pdf` | Three-page report covering both phases |
| `report/Technical_Report.docx` | Editable version of the same report |

## 6. Ethical use, detection and mitigation

Use this toolkit only in the authorized lab. Phase 2 has no configurable remote host or port, no public lookups, no password guessing, no exploit and no real payload execution. The generated FTP file is harmless. The SSH key and training login are unsuitable for real accounts.

Monitor DNS query patterns, unexpected banner connections, FTP/SSH failed logins, file transfer records and blocked marker/command events. Restrict egress and access, segment lab networks, use encrypted transfer, verify SSH keys, reject arbitrary commands and inputs, protect audit logs and rotate credentials. See the technical report for the relationship between detections and mitigations.
