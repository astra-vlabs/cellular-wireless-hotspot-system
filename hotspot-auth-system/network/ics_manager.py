import re

from network.powershell import run_powershell

_ARP_LINE_RE = re.compile(
    r'^\s*(?P<ip>\d{1,3}(?:\.\d{1,3}){3})\s+(?P<mac>[0-9a-fA-F-]{17})\s+(?P<state>\w+)\s*$'
)


def get_ics_status(public_adapter, private_adapter):
    script = f"""
$netShare = New-Object -ComObject HNetCfg.HNetShare
$connections = $netShare.EnumEveryConnection
foreach ($c in $connections) {{
    $props = $netShare.NetConnectionProps.Invoke($c)
    $config = $netShare.INetSharingConfigurationForINetConnection.Invoke($c)
    if ($props.Name -eq '{public_adapter}' -or $props.Name -eq '{private_adapter}') {{
        Write-Output "$($props.Name)|$($config.SharingEnabled)|$($config.SharingConnectionType)"
    }}
}}
"""
    ok, stdout, stderr = run_powershell(script)
    if not ok:
        return {"ok": False, "error": stderr or "unable to query ICS status"}

    status = {}
    for line in stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 3:
            name, enabled, conn_type = parts
            status[name] = {"sharing_enabled": enabled == "True", "connection_type": conn_type}
    return {"ok": True, "adapters": status}


def enable_ics(public_adapter, private_adapter):
    script = f"""
$netShare = New-Object -ComObject HNetCfg.HNetShare
$connections = $netShare.EnumEveryConnection
foreach ($c in $connections) {{
    $props = $netShare.NetConnectionProps.Invoke($c)
    $config = $netShare.INetSharingConfigurationForINetConnection.Invoke($c)
    if ($props.Name -eq '{public_adapter}') {{
        $config.EnableSharing(0)
    }}
    if ($props.Name -eq '{private_adapter}') {{
        $config.EnableSharing(1)
    }}
}}
Write-Output "done"
"""
    ok, stdout, stderr = run_powershell(script)
    return {"ok": ok and "done" in stdout, "error": None if ok else stderr}


def restart_adapter(adapter_name):
    script = f"Restart-NetAdapter -Name '{adapter_name}' -Confirm:$false"
    ok, stdout, stderr = run_powershell(script, timeout=60)
    return {"ok": ok, "error": None if ok else stderr}


def get_arp_table():
    script = "arp -a"
    ok, stdout, stderr = run_powershell(script)
    if not ok:
        return {"ok": False, "error": stderr, "entries": []}

    entries = []
    for line in stdout.splitlines():
        m = _ARP_LINE_RE.match(line)
        if m:
            entries.append(
                {
                    "ip": m.group("ip"),
                    "mac": m.group("mac").replace("-", ":").lower(),
                    "state": m.group("state"),
                }
            )
    return {"ok": True, "entries": entries}


def mac_for_ip(ip_address):
    result = get_arp_table()
    if not result["ok"]:
        return None
    for entry in result["entries"]:
        if entry["ip"] == ip_address:
            return entry["mac"]
    return None


def is_ip_present(ip_address):
    result = get_arp_table()
    if not result["ok"]:
        return None
    return any(e["ip"] == ip_address for e in result["entries"])
