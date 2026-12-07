#!/usr/bin/env python3
"""Simulate full 802.1X/MAB Authentication and Accounting Start for Cisco ISE testing."""

import io
import time
from pyrad.client import Client
from pyrad.dictionary import Dictionary
from ise_config import ISE_SERVER, RADIUS_SECRET, MY_SWITCH_IP

# Standard FreeRADIUS / pyrad dictionary definition
RADIUS_DICT = """
ATTRIBUTE User-Name            1 string
ATTRIBUTE User-Password        2 string
ATTRIBUTE NAS-IP-Address       4 ipaddr
ATTRIBUTE NAS-Port             5 integer
ATTRIBUTE Service-Type         6 integer
ATTRIBUTE Framed-IP-Address    8 ipaddr
ATTRIBUTE Calling-Station-Id   31 string
ATTRIBUTE Called-Station-Id    30 string
ATTRIBUTE NAS-Port-Type        61 integer
ATTRIBUTE Acct-Status-Type     40 integer
ATTRIBUTE Acct-Session-Id      44 string
ATTRIBUTE Acct-Authentic       45 integer

VENDOR Cisco 9
ATTRIBUTE Cisco-AVPair         1 string Cisco

VALUE Service-Type Call-Check  10
VALUE Service-Type Framed      2
VALUE NAS-Port-Type Ethernet   15
VALUE Acct-Status-Type Start   1
VALUE Acct-Status-Type Stop    2
VALUE Acct-Authentic   RADIUS  1
"""

# Client and Session Test Parameters
MAC_CLEAN = "001122334455"
MAC_FORMATTED = "00:0b:22:33:44:55"
CLIENT_IP = "192.168.10.50"
SESSION_ID = f"TEST-SESS-{int(time.time())}"
AUDIT_SESSION_ID = f"0A3E2A01000000{int(time.time()):08X}"

client = Client(
    server=ISE_SERVER,
    authport=1812,
    acctport=1813,
    secret=RADIUS_SECRET,
    dict=Dictionary(io.StringIO(RADIUS_DICT)),
)
client.timeout = 10
client.retries = 2

# STEP 1: MAB Access-Request
print(f"[*] Step 1/2: Sending MAB Access-Request ({MAC_FORMATTED} -> {ISE_SERVER}:1812)...")
auth_req = client.CreateAuthPacket(code=1)
auth_req["User-Name"] = MAC_CLEAN
auth_req["User-Password"] = auth_req.PwCrypt(MAC_CLEAN)
auth_req["Calling-Station-Id"] = MAC_FORMATTED
auth_req["Called-Station-Id"] = "00:00:5E:00:53:01"
auth_req["NAS-IP-Address"] = MY_SWITCH_IP
auth_req["NAS-Port"] = 50101
auth_req["NAS-Port-Type"] = "Ethernet"
auth_req["Service-Type"] = "Call-Check"
auth_req["Cisco-AVPair"] = f"audit-session-id={AUDIT_SESSION_ID}"

try:
    auth_resp = client.SendPacket(auth_req)
    print(f"    -> Auth Response Code: {auth_resp.code} (2 = Access-Accept, 3 = Access-Reject)")
except Exception as e:
    print(f"    [!] Authentication Error / Timeout: {e}")

# STEP 2: Accounting-Start
print(f"[*] Step 2/2: Sending RADIUS Accounting-Start ({ISE_SERVER}:1813)...")
acct_req = client.CreateAcctPacket()
acct_req["User-Name"] = MAC_CLEAN
acct_req["Calling-Station-Id"] = MAC_FORMATTED
acct_req["Framed-IP-Address"] = CLIENT_IP
acct_req["NAS-IP-Address"] = MY_SWITCH_IP
acct_req["NAS-Port"] = 50101
acct_req["NAS-Port-Type"] = "Ethernet"
acct_req["Acct-Status-Type"] = "Start"
acct_req["Acct-Session-Id"] = SESSION_ID
acct_req["Acct-Authentic"] = "RADIUS"
acct_req["Cisco-AVPair"] = f"audit-session-id={AUDIT_SESSION_ID}"

try:
    acct_resp = client.SendPacket(acct_req)
    print(f"    -> Accounting Response Code: {acct_resp.code} (5 = Accounting-Response / SUCCESS)")
    print(f"\n[+] Session registered in ISE. You can now verify it with: python ise_mac.py")
except Exception as e:
    print(f"    [!] Accounting Error / Timeout: {e}")
