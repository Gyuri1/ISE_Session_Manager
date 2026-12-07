#!/usr/bin/env python3
"""Query active Cisco ISE session(s) and issue CoA Disconnect (Port Bounce) requests.

Supports interactive prompts, single MAC arguments, batch processing from file,
and parameter overrides via CLI flags.
"""

import argparse
import sys
import urllib3
import requests
import xml.etree.ElementTree as ET

from ise_config import (
    ISE_SERVER, ISE_PORT, ISE_USERNAME, ISE_PASSWORD, VERIFY_SSL,
)

# CoA Disconnect Actions recognized by Cisco ISE MnT API:
# 0 = Dynamic Authorization / Disconnect
# 1 = Port Bounce
# 2 = Port Shutdown
COA_ACTION_PORT_BOUNCE = 1


def normalize_mac(mac: str) -> str:
    """Return MAC in uppercase colon-separated format (AA:BB:CC:DD:EE:FF)."""
    cleaned = mac.strip().replace(":", "").replace("-", "").replace(".", "").upper()
    if len(cleaned) != 12 or not all(c in "0123456789ABCDEF" for c in cleaned):
        raise ValueError(f"Invalid MAC address format: {mac!r}")
    return ":".join(cleaned[i:i + 2] for i in range(0, 12, 2))


def _find_text(root: ET.Element, *names: str) -> str | None:
    """Find the first matching child element text value (case and namespace agnostic)."""
    wanted = {n.lower() for n in names}
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in wanted and elem.text and elem.text.strip():
            return elem.text.strip()
    return None


def get_session_info(
    mac_address: str,
    server: str = ISE_SERVER,
    port: int = ISE_PORT,
    verify_ssl: bool = VERIFY_SSL,
) -> tuple[dict, str]:
    """Fetch active session details for a given MAC address from the ISE MnT API."""
    mac = normalize_mac(mac_address)
    base = f"https://{server}:{port}"
    url = f"{base}/admin/API/mnt/Session/MACAddress/{mac}"

    resp = requests.get(
        url,
        auth=(ISE_USERNAME, ISE_PASSWORD),
        verify=verify_ssl,
        timeout=30,
        headers={"Accept": "application/xml"},
    )

    if resp.status_code == 500:
        if any(term in resp.text.lower() for term in ("no session", "not found", "error")):
            raise RuntimeError(
                f"No active session found in ISE for MAC address: {mac}"
            )
        resp.raise_for_status()

    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    info = {
        "device_ip_address": _find_text(root, "device_ip_address", "deviceIPAddress"),
        "destination_ip_address": _find_text(
            root, "destination_ip_address", "destinationIPAddress"
        ),
        "acs_server": _find_text(root, "acs_server", "acsServer"),
    }

    missing = [k for k, v in info.items() if not v]
    if missing:
        raise RuntimeError(
            f"Session XML response is missing required fields: {missing}."
        )
    return info, mac


def disconnect_with_port_bounce(
    mac_address: str,
    server: str = ISE_SERVER,
    port: int = ISE_PORT,
    action: int = COA_ACTION_PORT_BOUNCE,
    verify_ssl: bool = VERIFY_SSL,
    dry_run: bool = False,
) -> tuple[bool, str]:
    """Look up session parameters and issue a CoA Disconnect request.

    Returns:
        tuple[bool, str]: (Success status boolean, detail message string)
    """
    info, mac = get_session_info(mac_address, server=server, port=port, verify_ssl=verify_ssl)

    device_ip = info["device_ip_address"]   # :Switch
    psn_ip = info["destination_ip_address"] # :PSN
    mnt_node = info["acs_server"]           # :MntNode

    base = f"https://{server}:{port}"
    url = (
        f"{base}/admin/API/mnt/CoA/Disconnect/"
        f"{mnt_node}/{mac}/{action}/{device_ip}/{psn_ip}"
    )

    details = (
        f"MAC: {mac} | Switch: {device_ip} | PSN: {psn_ip} | MnT: {mnt_node}"
    )

    if dry_run:
        return True, f"[DRY-RUN] Would send CoA to URL: {url} ({details})"

    resp = requests.get(
        url,
        auth=(ISE_USERNAME, ISE_PASSWORD),
        verify=verify_ssl,
        timeout=30,
        headers={"Accept": "application/xml"},
    )
    resp.raise_for_status()
    return True, f"[SUCCESS] CoA sent ({details}) | ISE response: {resp.text.strip()}"


def process_batch_file(filepath: str) -> list[str]:
    """Read and sanitize MAC addresses from a file, skipping comments and blank lines."""
    macs = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            macs.append(clean)
    return macs


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Query Cisco ISE active sessions and execute port-bounce CoA disconnects.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Interactive mode:
  python ise_disconnect.py

  # Single MAC address:
  python ise_disconnect.py --mac 00:11:22:33:44:55

  # Batch mode from text file:
  python ise_disconnect.py --file mac_list.txt

  # Dry-run inspection without sending CoA:
  python ise_disconnect.py --mac 00:11:22:33:44:55 --dry-run

  # Override server or port:
  python ise_disconnect.py --mac 00:11:22:33:44:55 --server 10.1.1.2 --port 443
        """,
    )

    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-m", "--mac",
        help="Target MAC address (e.g. 00:11:22:33:44:55, 0011.2233.4455, 00-11-22-33-44-55)",
    )
    group.add_argument(
        "-f", "--file",
        help="Path to text file containing MAC addresses (one per line, '#' for comments)",
    )

    parser.add_argument(
        "-s", "--server",
        default=ISE_SERVER,
        help=f"ISE MnT server IP or hostname (default: {ISE_SERVER})",
    )
    parser.add_argument(
        "-p", "--port",
        type=int,
        default=ISE_PORT,
        help=f"ISE MnT API port (default: {ISE_PORT})",
    )
    parser.add_argument(
        "-a", "--action",
        type=int,
        default=COA_ACTION_PORT_BOUNCE,
        help="CoA action type (0=Disconnect, 1=Port Bounce [default], 2=Port Shutdown)",
    )
    parser.add_argument(
        "-k", "--insecure",
        action="store_true",
        default=not VERIFY_SSL,
        help="Disable SSL certificate verification",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Look up session and construct CoA command without actually sending it",
    )

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    verify_ssl = not args.insecure
    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    # Determine list of MAC addresses to process
    mac_list: list[str] = []
    if args.file:
        try:
            mac_list = process_batch_file(args.file)
            print(f"[*] Loaded {len(mac_list)} MAC address(es) from {args.file}")
        except OSError as e:
            print(f"[!] Error reading file '{args.file}': {e}", file=sys.stderr)
            sys.exit(1)
    elif args.mac:
        mac_list = [args.mac]
    else:
        # Fallback to interactive input
        try:
            user_input = input("Enter MAC address: ").strip()
            if not user_input:
                print("[!] No MAC address provided. Exiting.")
                sys.exit(1)
            mac_list = [user_input]
        except (KeyboardInterrupt, EOFError):
            print("\n[!] Operation cancelled by user.")
            sys.exit(130)

    # Process all targets
    success_count = 0
    failure_count = 0

    print(f"[*] Target ISE Node: https://{args.server}:{args.port}")
    if args.dry_run:
        print("[*] Running in DRY-RUN mode (no CoA commands will be sent)\n")
    else:
        print("")

    for idx, raw_mac in enumerate(mac_list, start=1):
        prefix = f"[{idx}/{len(mac_list)}]" if len(mac_list) > 1 else "[*]"
        try:
            normalized = normalize_mac(raw_mac)
            print(f"{prefix} Processing MAC: {normalized} ...")
            success, msg = disconnect_with_port_bounce(
                normalized,
                server=args.server,
                port=args.port,
                action=args.action,
                verify_ssl=verify_ssl,
                dry_run=args.dry_run,
            )
            print(f"    {msg}")
            success_count += 1
        except Exception as exc:
            print(f"    [FAILED] {exc}")
            failure_count += 1

    # Final summary for batch runs
    if len(mac_list) > 1:
        print("\n" + "=" * 50)
        print(f"Batch Execution Summary:")
        print(f"  - Total Processed : {len(mac_list)}")
        print(f"  - Succeeded        : {success_count}")
        print(f"  - Failed           : {failure_count}")
        print("=" * 50)

    if failure_count > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
