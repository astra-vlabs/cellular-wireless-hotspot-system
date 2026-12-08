import subprocess

POWERSHELL_EXE = "powershell.exe"


def run_powershell(script, timeout=30):
    try:
        result = subprocess.run(
            [POWERSHELL_EXE, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.returncode == 0, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError:
        return False, "", "powershell.exe not found (not running on Windows?)"
    except subprocess.TimeoutExpired:
        return False, "", "powershell command timed out"
