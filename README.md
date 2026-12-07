# Cisco ISE Session Manager & CoA Port-Bounce Automation

A modular, production-ready Python automation toolkit for inspecting active RADIUS sessions on **Cisco Identity Services Engine (ISE)** via the **Monitoring and Troubleshooting (MnT) REST API** and issuing **Change of Authorization (CoA)** port-bounce disconnect requests.

A modular, production-ready Python automation toolkit for querying live RADIUS sessions on **Cisco Identity Services Engine (ISE)** via the Monitoring and Troubleshooting (MnT) REST API, issuing **Change of Authorization (CoA)** port-bounce disconnect requests, and running switchless lab test benches.


![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Cisco ISE](https://img.shields.io/badge/Cisco-ISE%202.x%20%7C%203.x-049fd9)

---

## Table of Contents

## Table of Contents
1. [Architecture & Workflow](#architecture--workflow)
2. [Project Structure](#project-structure)
3. [Prerequisites & Installation](#prerequisites--installation)
4. [Configuration (`ise_config.py`)](#configuration-ise_configpy)
5. [How to Run](#how-to-run)
   - [1. Disconnect Sessions via Port Bounce (`ise_disconnect.py`)](#1-disconnect-sessions-via-port-bounce-ise_disconnectpy)
   - [2. List Active Sessions (`ise_mac.py`)](#2-list-active-sessions-ise_macpy)
   - [3. Purge / Terminate Active Sessions (`ise_terminate_session.py`)](#3-purge--terminate-active-sessions-ise_terminate_sessionpy)
   - [4. Lab Tool: Generate Test Sessions (`ise_create_session.py`)](#4-lab-tool-generate-test-sessions-ise_create_sessionpy)
   - [5. Lab Tool: Virtual Switch CoA Responder (`ise_coa_responder.py`)](#5-lab-tool-virtual-switch-coa-responder-ise_coa_responderpy)
6. [Troubleshooting Guide](#troubleshooting-guide)
   - [Error Lookup Table](#error-lookup-table)
   - [Detailed Diagnostic & Resolution Steps](#detailed-diagnostic--resolution-steps)
7. [License & Disclaimer](#license--disclaimer)


---

## Architecture & Call Flow

When an administrator forces an endpoint re-authentication (e.g., following quarantine, posture updates, or VLAN re-assignment), Cisco ISE issues a **Change of Authorization (CoA)** with action code `1` (**Port Bounce**) over UDP port 1700 (RFC 5176) to the Network Access Device (switch).

```text
+---------------------------------------------------------------------------------+
|                                 ADMIN WORKSTATION                               |
|                                                                                 |
|   +-------------------+    +--------------------+    +----------------------+   |
|   | ise_disconnect.py |    |     ise_mac.py     |    |ise_create_session.py |   |
|   | (CoA Port Bounce) |    | (Active Sessions)  |    |  (RADIUS Simulator)  |   |
|   +---------+---------+    +---------+----------+    +----------+-----------+   |
|             |                        |                          |               |
|             |                        |  +-----------------------+               |
|             |                        |  | ise_terminate_session.py              |
|             |                        |  | (REST Lookup + Acct-Stop)             |
|             |                        |  +-----------+-----------+               |
|             | HTTPS REST (Port 443/9060)            |                           |
|             |                        |              | UDP 1812 / 1813           |
+-------------|------------------------|--------------|---------------------------+
              |                        |              |
              v                        v              v
+--------------------------------------------------+  |
|                 CISCO ISE CLUSTER                |  |
|                                                  |  |
|   +------------------------------------------+   |  |
|   |         MnT Node (Monitoring & API)      |   |  |
|   |  - /admin/API/mnt/Session/MACAddress/... |   |  |
|   |  - /admin/API/mnt/CoA/Disconnect/...     |   |  |
|   |  - /admin/API/mnt/Session/ActiveList     |   |  |
|   +--------------------+---------------------+   |  |
|                        ^                         |  |
|                        | Session Sync            |  |
|                        v                         |  |
|   +--------------------+---------------------+   |  |
|   |        PSN Node (Policy Service)         |<-----+
|   |  - Port 1812: RADIUS Authentication/MAB  |   |
|   |  - Port 1813: RADIUS Accounting          |   |
|   +--------------------+---------------------+   |
|                        |                         |
+------------------------|-------------------------+
                         | CoA Disconnect (UDP 1700 / RFC 5176)
                         v
            +-------------------------+
            |  Network Switch / NAS   | (Or ise_coa_responder.py in lab)
            | (Port Bounce & Re-auth) |
            +-------------------------+
```

## Project Structure

```
.
├── README.md                  # Project documentation & operational runbook 
├── ise_config.py              # Central credentials & server settings (git-ignored)
├── ise_disconnect.py          # Production CLI & batch CoA port-bounce engine
├── ise_mac.py                 # Active session inventory reporter
├── ise_terminate_session.py   # REST-aware session terminator & memory purger
├── ise_create_session.py      # Lab simulator: builds MAB + Accounting live sessions
├── ise_coa_responder.py       # Lab simulator: virtual switch listener on UDP 1700
├── mac_list.example.txt       # Sample batch input file
└── requirements.txt           # Python library dependencies
```

---

## Prerequisites & Installation

### System Requirements

- **Python:** Version 3.10 or higher.
- **ISE User Account:** Internal local ISE administrator assigned to the **Super Admin** or **MnT Admin** role (`Administration > System > Admin Access`).
  > ⚠️ External SAML/AD SSO accounts are **not** supported by ISE Basic Authentication.
- **Network Connectivity:**
  - **TCP 443** (ISE 3.x) or **TCP 9060** (ISE 2.x) to the ISE MnT/Admin node.
  - **UDP 1812 / 1813** to the ISE PSN node (only required if running the lab session simulator).
  - **UDP 1700** open locally (if running the virtual switch responder).
**ISE User Account**: Internal local ISE administrator assigned to Super Admin or MnT Admin (Administration > System > Admin Access). External SAML/AD SSO accounts are not supported by ISE Basic Authentication.


### Step 1: Clone the Repository

```bash
git clone https://github.com/Gyuri1/ISE_Session_Manager.git
cd ISE_Session_Manager
```

### Step 2: Create a Dedicated Virtual Environment

```bash
python3 -m venv myenv

# On Linux / macOS:
source myenv/bin/activate

# On Windows (PowerShell):
.\myenv\Scripts\Activate.ps1
```

### Step 3: Install Required Dependencies

```bash
pip install -r requirements.txt
```

Or install the packages directly via pip:

```bash
pip install requests urllib3 pyrad
```

---

## Configuration (ise_config.py)

Create or edit `ise_config.py` in the root directory:

```python
# ise_config.py
"""Central configuration file for Cisco ISE REST API and RADIUS parameters."""

# Cisco ISE MnT / Admin Node Settings
ISE_SERVER = "10.1.1.2"          # Hostname or IP address (do NOT include https://)
ISE_PORT = 443                    # 443 for ISE 3.x, 9060 for ISE 2.x
ISE_USERNAME = "admin"            # Internal local ISE admin username
ISE_PASSWORD = "YourSecretPassword"

# SSL Certificate Verification (set True in production with enterprise CA certs)
VERIFY_SSL = False

# RADIUS Simulator Settings (used by ise_create_session.py)
RADIUS_SECRET = b"cisco123"       # Shared secret matching Administration > Network Devices
MY_SWITCH_IP = "10.1.1.10"      # IP address matching the Network Device entry in ISE
```

> 🔒 **Security Best Practice:** Prevent credentials from leaking to public Git repositories by verifying your `.gitignore`:
>
> ```bash
> echo "ise_config.py" >> .gitignore
> echo "myenv/" >> .gitignore
> ```

---

## How to Run

### 1. Disconnect Sessions via Port Bounce (ise_disconnect.py)

Queries the session information for the target MAC, extracts the **Switch IP** (`device_ip_address`), **PSN IP** (`destination_ip_address`), and **MnT node** (`acs_server`), and sends the CoA Port-Bounce request.

#### CLI Arguments

```text
usage: ise_disconnect.py [-h] [-m MAC | -f FILE] [-s SERVER] [-p PORT] [-a ACTION] [-k] [--dry-run]

options:
  -h, --help            Show this help message and exit
  -m, --mac MAC         Target MAC address (e.g. 00:11:22:33:44:55, 0011.2233.4455, 00-11-22-33-44-55)
  -f, --file FILE       Path to text file containing MAC addresses (one per line)
  -s, --server SERVER   Override ISE server IP/hostname
  -p, --port PORT       Override ISE API port (default: 443)
  -a, --action ACTION   CoA action (0=Disconnect, 1=Port Bounce [default], 2=Port Shutdown)
  -k, --insecure        Disable SSL certificate verification
  --dry-run             Inspect and resolve session without issuing the CoA command
```

#### Example A: Interactive Prompt Mode

```bash
$ python ise_disconnect.py
Enter MAC address: 00:11:22:33:44:55
[*] Target ISE Node: https://10.1.1.2:443

[*] Processing MAC: 00:11:22:33:44:55 ...
[*] Active session identified:
    - Switch (device_ip_address):      10.1.1.10
    - PSN (destination_ip_address):    10.1.1.2
    - MnT Node (ise_server):           ise-mnt-01
[*] Sending CoA Disconnect (port-bounce)...

[+] CoA Port-Bounce Disconnect executed successfully!
Response:
<remoteCoA><results>true</results></remoteCoA>
```

#### Example B: Single MAC Address with Dry-Run

```bash
$ python ise_disconnect.py --mac 0011.2233.4455 --dry-run
[*] Target ISE Node: https://10.1.1.2:443
[*] Running in DRY-RUN mode (no CoA commands will be sent)

[*] Processing MAC: 00:11:22:33:44:55 ...
    [DRY-RUN] Would send CoA to URL: https://10.1.1.2:443/admin/API/mnt/CoA/Disconnect/ise-mnt-01/00:11:22:33:44:55/1/10.1.1.2/10.1.1.2 (MAC: 00:11:22:33:44:55 | Switch: 10.1.1.10 | PSN: 10.1.1.2 | MnT: ise-mnt-01)
```

#### Example C: Batch Mode from File

Create `mac_list.txt` (lines beginning with `#` are ignored):

```text
# Staging access switches
00:11:22:33:44:55
00-AA-22-33-44-55
0011.2233.4466
```

Execute the batch bounce:

```bash
$ python ise_disconnect.py --file mac_list.txt
[*] Loaded 3 MAC address(es) from mac_list.txt
[*] Target ISE Node: https://10.1.1.2:443

[1/3] Processing MAC: 00:11:22:33:44:55 ...
    [SUCCESS] CoA sent (MAC: 00:11:22:33:44:55 | Switch: 10.1.1.10 | PSN: 10.1.1.2 | MnT: ise-mnt-01) | ISE response: <remoteCoA><results>true</results></remoteCoA>
[2/3] Processing MAC: 00:AA:22:33:44:55 ...
    [SUCCESS] CoA sent (MAC: 00:AA:22:33:44:55 | Switch: 10.1.1.10 | PSN: 10.1.1.2 | MnT: ise-mnt-01) | ISE response: <remoteCoA><results>true</results></remoteCoA>
[3/3] Processing MAC: 00:11:22:33:44:66 ...
    [FAILED] No active session found in ISE for MAC address: 00:11:22:33:44:66

==================================================
Batch Execution Summary:
  - Total Processed : 3
  - Succeeded       : 2
  - Failed          : 1
==================================================
```

---

### 2. List Active Sessions (ise_mac.py)

Fetches all active RADIUS sessions from `/admin/API/mnt/Session/ActiveList` and formats them into a terminal table:

```bash
$ python ise_mac.py
[*] Querying active sessions from https://10.1.1.2:443 ...

[+] Total active sessions found: 2

MAC ADDRESS          IP ADDRESS       USERNAME             SWITCH / NAS IP    PORT
---------------------------------------------------------------------------------------------
00:11:22:33:44:55    192.168.10.50    001122334455         10.1.1.10       50101
00:AA:22:33:44:55    192.168.10.51    jdoe                 10.1.1.11       GigabitEthernet1/0/2
```

---


### 3. Purge / Terminate Active Sessions (ise_terminate_session.py)
In a production network, a switch physically tears down the port and transmits an Accounting-Stop packet to ISE when bounced. In a switchless or lab setup, sessions stay in ISE's Session Directory cache until session timeout.

ise_terminate_session.py automates session deletion: it fetches the exact cpmsession_id (audit-session-id), NAS-IP-Address, User-Name, and Acct-Session-Id via the REST API and sends an RFC 2866 + Cisco VSA compliant Accounting-Stop on UDP 1813 to instantly purge the session:

```bash
$ python ise_terminate_session.py 00:0B:22:33:44:55
[*] Terminating session with ISE parameters:
    - MAC Address:       00:0B:22:33:44:55
    - Switch (NAS IP):   10.1.1.2
    - User Name:         00:0B:22:33:44:55
    - Acct-Session-Id:   SESS-000B22334455
    - Audit-Session-Id:  0A3E2A010000006B149F0F

[+] Success! ISE Response Code: 5 (Session Purged)
```

### 4.  Lab Tool: Generate Test Sessions (ise_create_session.py)
Simulates a client device performing MAB 802.1X Authentication (Access-Request) followed by an Accounting-Start packet with Cisco AV-Pairs (audit-session-id), creating a genuine active session in ISE's Live Sessions directory:

```bash
$ python ise_create_session.py
[*] Step 1/2: Sending MAB Access-Request (00:0B:22:33:44:55 -> 10.1.1.2:1812)...
    -> Auth Response Code: 2 (2 = Access-Accept, 3 = Access-Reject)
[*] Step 2/2: Sending RADIUS Accounting-Start (10.1.1.2:1813)...
    -> Accounting Response Code: 5 (5 = Accounting-Response / SUCCESS)

[+] Session registered in ISE. You can now verify it with: python ise_mac.py
```

---



### 5. Lab Tool: Virtual Switch CoA Responder (ise_coa_responder.py)
Listens on UDP port 1700 and emulates a physical network switch by acknowledging incoming RFC 5176 CoA requests with a CoA-ACK (Code 44 / 41) and dynamically returning an Accounting-Stop packet to ISE:

```bash
$ python ise_coa_responder.py
[*] Virtual Switch CoA listener active on UDP 1700...
[*] Ready to dynamically respond and terminate sessions in ISE.

[+] Received CoA (Code 43) from 10.1.1.2:25363 -> Sent CoA-ACK (Code 44)
[+] Sent Accounting-Stop for MAC [00:0B:22:33:44:55] -> ISE Code 5 (Session Terminated)
```
(Note: If port 1700 is already in use by a previous test run, kill it with kill -9 $(lsof -t -i :1700) on macOS/Linux).

## Troubleshooting Guide

### Error Lookup Table

| Error Message / Symptom | Root Cause | Solution |
|---|---|---|
| `ConnectTimeoutError: Connection to ... timed out (connect timeout=30)` | Wrong port, firewall blocking TCP 443/9060, or VPN disconnected. | 1. Ensure VPN is active.<br>2. Set `ISE_PORT = 443` (ISE 3.x) or `9060` (ISE 2.x).<br>3. Verify connectivity with `nc -vz <IP> <PORT>`. |
| `401 Client Error: Unauthorized` | Incorrect credentials, external SSO/AD user used, or missing RBAC roles. | 1. Use an internal local ISE admin account (Basic Auth does not support SAML/SSO).<br>2. Ensure the user belongs to **Super Admin** or **MnT Admin** in the ISE GUI. |
| `500 Server Error: No active session found` | The MAC address has no active RADIUS session on the MnT node. | 1. Check `Operations > RADIUS > Live Sessions` in ISE.<br>2. Run `python ise_mac.py` to check active MACs.<br>3. Run `python ise_create_session.py` to create a test session. |
| `pyrad.client.Timeout` (in `ise_create_session.py`) | ISE silently dropped incoming UDP 1812/1813 packets. | 1. Check `Operations > RADIUS > Live Logs` for **Event 5405**.<br>2. Check for a Layer 3 source IP mismatch (see below).<br>3. Verify `RADIUS_SECRET` in `ise_config.py`. |
| `Event 5405 / Failure Reason 11007: Could not locate Network Device` | ISE does not recognize the egress IP of your workstation as a Network Device. | Register your workstation's local routing IP under `Administration > Network Resources > Network Devices` in ISE. |
| `Event 5417 / Failure Reason 11213: No response received from NAD	| Switch did not return CoA-ACK on UDP 1700.` |	In switchless lab testing, run python ise_coa_responder.py to simulate the switch acknowledgment. In production, check switch aaa server radius dynamic-author config. |
| `Event 5413 / Failure Reason 11014: Packet contains invalid attribute(s) ` | Accounting-Stop packet was missing mandatory RFC 2866 fields. |	Use ise_terminate_session.py, which populates all required RFC fields (Acct-Session-Id, NAS-Port-Type, Acct-Session-Time, Event-Timestamp).  |
| `Session remains visible in GUI after stop` |	Session key mismatch (audit-session-id / cpmsession_id).	| ISE indexes Cisco sessions by audit-session-id. Run python ise_terminate_session.py <MAC> to automatically query and match the exact session keys. |

### Detailed Diagnostic & Resolution Steps

#### 1. Diagnosing `401 Unauthorized`

1. Log in to the Cisco ISE Web GUI (`https://<ISE_IP>`).
2. Navigate to `Administration > System > Admin Access > Administrators > Admin Users`.
3. Verify that your user is listed as an **Internal User** and belongs to either **Super Admin** or **MnT Admin**.
4. Test API authentication via `curl`:

   ```bash
   curl -k -u 'admin:YourPassword' https://10.1.1.2:443/admin/API/mnt/Version
   ```

#### 2. Resolving Event 5405 / Failure Reason 11007 (RADIUS Drops)

When testing with `ise_create_session.py`, ISE inspects the **Layer 3 source IP** of the incoming UDP packet. If that IP is not in ISE's AAA Client database, the packet is silently dropped.

1. Identify your workstation's egress routing IP toward ISE:

   ```bash
   # macOS:
   route get 10.1.1.2 | grep "local addr"

   # Linux:
   ip route get 10.1.1.2 | awk '{print $7}'
   ```

2. Log in to the ISE GUI and navigate to `Administration > Network Resources > Network Devices`.
3. Click **+ Add** and configure:
   - **Name:** `Lab-Workstation`
   - **IP Address:** The exact IP address identified in Step 1.
   - **Authentication Settings:** Check **RADIUS** and enter your `RADIUS_SECRET` (e.g. `cisco123`).
4. Save the configuration and re-run `python ise_create_session.py`.

---

## License & Disclaimer

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

> ⚠️ **Disclaimer:** This tool triggers Change of Authorization (CoA) port bounces, which **temporarily interrupt network traffic** on the connected switch port. Always validate in a dedicated lab or staging environment prior to production deployment.
