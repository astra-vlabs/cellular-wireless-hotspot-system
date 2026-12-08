from network.powershell import run_powershell

BASE_GROUP = "HotspotAuth"
CLIENTS_GROUP = "HotspotAuth-Clients"


def _sanitize_ip(ip_address):
    return ip_address.replace(".", "-").replace(":", "_")


def setup_default_block(lan_interface_alias, portal_port=80, dns_port=53):
    script = f"""
Get-NetFirewallRule -Group '{BASE_GROUP}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Get-NetFirewallRule -Group '{CLIENTS_GROUP}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue

New-NetFirewallRule -DisplayName 'HotspotAuth-DefaultBlock' -Group '{BASE_GROUP}' `
    -Direction Inbound -InterfaceAlias '{lan_interface_alias}' -Action Block -Enabled True | Out-Null

New-NetFirewallRule -DisplayName 'HotspotAuth-AllowPortal' -Group '{BASE_GROUP}' `
    -Direction Inbound -InterfaceAlias '{lan_interface_alias}' -Protocol TCP -LocalPort {portal_port} -Action Allow -Enabled True | Out-Null

New-NetFirewallRule -DisplayName 'HotspotAuth-AllowDNS' -Group '{BASE_GROUP}' `
    -Direction Inbound -InterfaceAlias '{lan_interface_alias}' -Protocol UDP -LocalPort {dns_port} -Action Allow -Enabled True | Out-Null

Write-Output "done"
"""
    ok, stdout, stderr = run_powershell(script, timeout=60)
    return {"ok": ok and "done" in stdout, "error": None if ok else stderr}


def allow_client(ip_address, lan_interface_alias):
    rule_name = f"HotspotAuth-Allow-{_sanitize_ip(ip_address)}"
    script = f"""
Get-NetFirewallRule -DisplayName '{rule_name}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName '{rule_name}' -Group '{CLIENTS_GROUP}' `
    -Direction Inbound -InterfaceAlias '{lan_interface_alias}' -RemoteAddress {ip_address} -Action Allow -Enabled True | Out-Null
Write-Output "done"
"""
    ok, stdout, stderr = run_powershell(script)
    return {"ok": ok and "done" in stdout, "error": None if ok else stderr}


def block_client(ip_address):
    rule_name = f"HotspotAuth-Allow-{_sanitize_ip(ip_address)}"
    script = f"Get-NetFirewallRule -DisplayName '{rule_name}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue; Write-Output 'done'"
    ok, stdout, stderr = run_powershell(script)
    return {"ok": ok and "done" in stdout, "error": None if ok else stderr}


def teardown():
    script = f"""
Get-NetFirewallRule -Group '{BASE_GROUP}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Get-NetFirewallRule -Group '{CLIENTS_GROUP}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Write-Output "done"
"""
    ok, stdout, stderr = run_powershell(script, timeout=60)
    return {"ok": ok and "done" in stdout, "error": None if ok else stderr}
