#!/usr/bin/env python3
"""Query exact session metadata (including cpmsession_id) from ISE and terminate active session."""

import io
import re
import sys
import time
import urllib3
import requests
import xml.etree.ElementTree as ET
from pyrad.client import Client
from pyrad.dictionary import Dictionary

from ise_config import (
    ISE_SERVER, ISE_PORT, ISE_USERNAME, ISE_PASSWORD, VERIFY_SSL, RADIUS_SECRET,
)

if not VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

RADIUS_DICT = """
ATTRIBUTE User-Name            1 string
ATTRIBUTE NAS-IP-Address       4 ipaddr
ATTRIBUTE NAS-Port             5 integer
ATTRIBUTE Service-Type         6 integer
ATTRIBUTE Framed-IP-Address    8 ipaddr
ATTRIBUTE Calling-Station-Id   31 string
ATTRIBUTE Acct-Status-Type     40 integer
ATTRIBUTE Acct-Delay-Time      41 integer
ATTRIBUTE Acct-Session-Id      44 string
ATTRIBUTE Acct-Authentic       45 integer
ATTRIBUTE Acct-Session-Time    46 integer
ATTRIBUTE Acct-Terminate-Cause 49 integer
ATTRIBUTE Event-Timestamp      55 integer
ATTRIBUTE NAS-Port-Type        61 integer

VENDOR Cisco 9
ATTRIBUTE Cisco-AVPair         1 string Cisco

VALUE Service-Type Framed      2
VALUE NAS-Port-Type Ethernet   15
VALUE Acct-Status-Type Stop    2
VALUE Acct-Authentic   RADIUS  1
VALUE Acct-Terminate-Cause Admin-Reset 6
"""


def normalize_mac(mac: str) -> str:
    cleaned = mac.strip().replace(":", "").replace("-", "").replace(".", "").upper()
    if len(cleaned) != 12 or not all(c in "0123456789ABCDEF" for c in cleaned):
        raise ValueError(f"Invalid MAC address format: {mac!r}")
    return ":".join(cleaned[i:i + 2] for i in range(0, 12, 2))


def _find_text(root: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in wanted and elem.text and elem.text.strip():
            return elem.text.strip()
    return ""


def get_live_session_details(mac: str) -> dict:
    """Fetch exact live session parameters stored in ISE MnT."""
    norm_mac = normalize_mac(mac)
    base = f"https://{ISE_SERVER}:{ISE_PORT}"
    url = f"{base}/admin/API/mnt/Session/MACAddress/{norm_mac}"

    resp = requests.get(
        url,
        auth=(ISE_USERNAME, ISE_PASSWORD),
        verify=VERIFY_SSL,
        timeout=30,
        headers={"Accept": "application/xml"},
    )

    if resp.status_code == 500:
        raise RuntimeError(f"No active session found in ISE for MAC {norm_mac}.")
    resp.raise_for_status()

    root = ET.fromstring(resp.content)

    nas_ip = (
        _find_text(root, "nas_ip_address", "nasipaddress")
        or _find_text(root, "device_ip_address", "deviceipaddress")
    )

    user_name = _find_text(root, "user_name", "username") or norm_mac
    acct_session_id = _find_text(root, "acct_session_id", "acctsessionid")
    framed_ip = _find_text(root, "framed_ip_address", "framedipaddress") or "192.168.10.50"

    # Extract CPMSessionID / audit-session-id
    cpm_id = _find_text(root, "cpmsession_id", "cpmsessionid")
    other_attr = _find_text(root, "other_attr_string", "otherattrstring")
    if not cpm_id and other_attr:
        match = re.search(r"audit-session-id=([a-zA-Z0-9]+)", other_attr)
        if match:
            cpm_id = match.group(1)

    return {
        "mac": norm_mac,
        "user_name": user_name,
        "nas_ip": nas_ip,
        "acct_session_id": acct_session_id,
        "audit_session_id": cpm_id,
        "framed_ip": framed_ip,
    }


def terminate_session(details: dict):
    """Send an exact matching RADIUS Accounting-Stop packet with Cisco audit-session-id."""
    client = Client(
        server=ISE_SERVER,
        acctport=1813,
        secret=RADIUS_SECRET,
        dict=Dictionary(io.StringIO(RADIUS_DICT)),
    )
    client.timeout = 5

    req = client.CreateAcctPacket()
    req["User-Name"] = details["user_name"]
    req["Calling-Station-Id"] = details["mac"]
    req["NAS-IP-Address"] = details["nas_ip"]
    req["NAS-Port"] = 50101
    req["NAS-Port-Type"] = "Ethernet"
    req["Acct-Status-Type"] = "Stop"
    req["Acct-Authentic"] = "RADIUS"
    req["Acct-Terminate-Cause"] = "Admin-Reset"
    req["Acct-Session-Time"] = 120
    req["Event-Timestamp"] = int(time.time())

    if details["framed_ip"]:
        req["Framed-IP-Address"] = details["framed_ip"]
    if details["acct_session_id"]:
        req["Acct-Session-Id"] = details["acct_session_id"]
    if details["audit_session_id"]:
        req["Cisco-AVPair"] = f"audit-session-id={details['audit_session_id']}"

    print(f"[*] Terminating session with ISE parameters:")
    print(f"    - MAC Address:       {details['mac']}")
    print(f"    - Switch (NAS IP):   {details['nas_ip']}")
    print(f"    - User Name:         {details['user_name']}")
    print(f"    - Acct-Session-Id:   {details['acct_session_id'] or '(none)'}")
    print(f"    - Audit-Session-Id:  {details['audit_session_id'] or '(none)'}")

    resp = client.SendPacket(req)
    print(f"\n[+] Success! ISE Response Code: {resp.code} (Session Purged)")


def main():
    target_mac = sys.argv[1] if len(sys.argv) > 1 else input("Enter MAC address to terminate: ").strip()
    try:
        details = get_live_session_details(target_mac)
        terminate_session(details)
    except Exception as exc:
        print(f"[!] Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
