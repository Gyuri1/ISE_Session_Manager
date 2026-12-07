#!/usr/bin/env python3
"""List all active session MAC addresses and details from the Cisco ISE MnT API."""

import urllib3
import requests
import xml.etree.ElementTree as ET

from ise_config import (
    ISE_SERVER, ISE_PORT, ISE_USERNAME, ISE_PASSWORD, VERIFY_SSL,
)

if not VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _find_text(root: ET.Element, *names: str) -> str:
    """Find the first matching child element tag (case and namespace agnostic)."""
    wanted = {n.lower() for n in names}
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in wanted and elem.text and elem.text.strip():
            return elem.text.strip()
    return "N/A"


def get_active_sessions() -> list[dict]:
    """Fetch all active sessions from ISE MnT API."""
    base = f"https://{ISE_SERVER}:{ISE_PORT}"
    url = f"{base}/admin/API/mnt/Session/ActiveList"

    resp = requests.get(
        url,
        auth=(ISE_USERNAME, ISE_PASSWORD),
        verify=VERIFY_SSL,
        timeout=30,
        headers={"Accept": "application/xml"},
    )
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    sessions = []

    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "activesession":
            session = {
                "mac": _find_text(elem, "calling_station_id", "callingstationid", "mac_address"),
                "ip": _find_text(elem, "framed_ip_address", "framedipaddress", "ip_address"),
                "user": _find_text(elem, "user_name", "username"),
                "nas_ip": _find_text(elem, "nas_ip_address", "nasipaddress", "device_ip_address"),
                "nas_port": _find_text(elem, "nas_port_id", "nasportid"),
                "server": _find_text(elem, "acs_server", "acsserver"),
            }
            if session["mac"] != "N/A":
                sessions.append(session)

    return sessions


def main():
    print(f"[*] Querying active sessions from https://{ISE_SERVER}:{ISE_PORT} ...")
    try:
        sessions = get_active_sessions()
        if not sessions:
            print("No active RADIUS sessions found in ISE.")
            return

        print(f"\n[+] Total active sessions found: {len(sessions)}\n")
        header = f"{'MAC ADDRESS':<20} {'IP ADDRESS':<16} {'USERNAME':<20} {'SWITCH / NAS IP':<18} {'PORT':<15}"
        print(header)
        print("-" * len(header))

        for s in sessions:
            print(
                f"{s['mac']:<20} {s['ip']:<16} {s['user']:<20} {s['nas_ip']:<18} {s['nas_port']:<15}"
            )

    except requests.exceptions.HTTPError as exc:
        print(f"[!] HTTP Error occurred: {exc}")
        if exc.response is not None:
            print(f"Server response: {exc.response.text.strip()}")
    except Exception as exc:
        print(f"[!] Error: {exc}")


if __name__ == "__main__":
    main()
