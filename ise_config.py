# ise_config.py
"""Central configuration file for Cisco ISE REST API and RADIUS parameters.

Keep this file secure and exclude it from version control (.gitignore).
"""
# ISE Management / Monitoring Node settings
ISE_SERVER = "10.1.1.2"          # ISE admin / MNT node IP or hostname
ISE_PORT = 443                 # MNT API port
ISE_USERNAME = "apiadmin"          # ISE admin username
ISE_PASSWORD = "Password"      # ISE admin password


# SSL Certificate verification (set to True in production with valid CA certs)
VERIFY_SSL = False

# RADIUS Simulator Settings (used by ise_create_session.py)
RADIUS_SECRET = b"Cisco"      # Shared secret configured under Administration > Network Devices
MY_SWITCH_IP = "10.1.1.10"     # IP address matching the Network Device entry in ISE
