"""
MJ Hardware Research Lab 2.0
Local, read-only Windows hardware dashboard.
Uses only Python's standard library plus Windows PowerShell/CIM.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PORT = 8765
ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("mj-hardware-lab")

# Each inventory area is isolated so one unavailable Windows query does not
# prevent the other hardware categories from being reported.
POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
$result = [ordered]@{
  computer = $env:COMPUTERNAME
  collected_at = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
  cpu = $null
  memory = $null
  disks = @()
  physical_disks = @()
  gpu = @()
  usb_devices = @()
  errors = [ordered]@{}
}

try {
  $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
  $result.windows = $os.Caption
  $result.memory = @{
    total_gb = if ($null -ne $os.TotalVisibleMemorySize) {
      [math]::Round(($os.TotalVisibleMemorySize * 1KB) / 1GB, 2)
    } else { $null }
    available_gb = if ($null -ne $os.FreePhysicalMemory) {
      [math]::Round(($os.FreePhysicalMemory * 1KB) / 1GB, 2)
    } else { $null }
  }
} catch {
  $result.errors.memory = $_.Exception.Message
  $result.errors.operating_system = $_.Exception.Message
}

try {
  $processor = Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1
  if ($null -ne $processor) {
    $load = $null
    # Use a one-second raw performance-counter sample. If Windows does not
    # expose the counter, leave CPU load null rather than displaying zero.
    try {
      $first = Get-CimInstance Win32_PerfRawData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop
      Start-Sleep -Milliseconds 1000
      $second = Get-CimInstance Win32_PerfRawData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop
      $deltaTime = [double]$second.Timestamp_Sys100NS - [double]$first.Timestamp_Sys100NS
      $deltaBusy = [double]$second.PercentProcessorTime - [double]$first.PercentProcessorTime
      if ($deltaTime -gt 0) {
        $load = [math]::Round((1 - ($deltaBusy / $deltaTime)) * 100, 1)
        $load = [math]::Max(0, [math]::Min(100, $load))
      }
    } catch {
      $result.errors.cpu_usage = $_.Exception.Message
    }
    $result.cpu = @{
      Name = $processor.Name
      NumberOfCores = $processor.NumberOfCores
      NumberOfLogicalProcessors = $processor.NumberOfLogicalProcessors
      LoadPercentage = $load
    }
  }
} catch {
  $result.errors.cpu = $_.Exception.Message
}

try {
  $result.disks = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{
      DeviceID = $_.DeviceID
      VolumeName = $_.VolumeName
      FileSystem = $_.FileSystem
      SizeGB = if ($null -ne $_.Size) { [math]::Round($_.Size / 1GB, 2) } else { $null }
      FreeGB = if ($null -ne $_.FreeSpace) { [math]::Round($_.FreeSpace / 1GB, 2) } else { $null }
    }
  })
} catch {
  $result.errors.disks = $_.Exception.Message
}

try {
  $result.physical_disks = @(Get-CimInstance Win32_DiskDrive -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{
      Model = $_.Model
      InterfaceType = $_.InterfaceType
      MediaType = $_.MediaType
      SizeBytes = if ($null -ne $_.Size) { [string]$_.Size } else { $null }
      Status = $_.Status
    }
  })
} catch {
  $result.errors.physical_disks = $_.Exception.Message
}

try {
  $result.gpu = @(Get-CimInstance Win32_VideoController -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{
      Name = $_.Name
      DriverVersion = $_.DriverVersion
      AdapterRAMBytes = if ($null -ne $_.AdapterRAM) { [string]$_.AdapterRAM } else { $null }
      Status = $_.Status
    }
  })
} catch {
  $result.errors.gpu = $_.Exception.Message
}

try {
  $result.usb_devices = @(Get-PnpDevice -PresentOnly -Class USB -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{
      FriendlyName = $_.FriendlyName
      Manufacturer = $_.Manufacturer
      Status = $_.Status
      InstanceId = $_.InstanceId
    }
  })
} catch {
  $result.errors.usb_devices = $_.Exception.Message
}

$result | ConvertTo-Json -Depth 8 -Compress
"""


def collect() -> dict[str, Any]:
    """Run a read-only Windows inventory scan and return parsed JSON."""
    if os.name != "nt":
        raise RuntimeError("Hardware collection currently requires Windows 10/11.")

    command = [
        "powershell.exe",
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "RemoteSigned",
        "-Command",
        POWERSHELL,
    ]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=40,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Windows hardware scan timed out after 40 seconds.") from exc
    except FileNotFoundError as exc:
        raise RuntimeError("PowerShell was not found. Windows PowerShell is required.") from exc

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "PowerShell hardware scan failed").strip()
        raise RuntimeError(detail[-3000:])

    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Could not parse the Windows hardware response: {exc}") from exc

    if not isinstance(result, dict):
        raise RuntimeError("Windows returned an unexpected hardware response.")

    # PowerShell can serialize a single item as an object or multiple items
    # as an array; the script's @() declarations keep inventory fields arrays.
    result.setdefault("errors", {})
    result["server_collected_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "MJHardwareLab/2.0"

    def _send(self, status: int, payload: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            self._send(200, b'{"ok":true,"application":"MJ Hardware Research Lab 2.0"}',
                       "application/json; charset=utf-8")
            return
        if path == "/api/scan":
            try:
                payload = json.dumps(collect(), ensure_ascii=False).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
            except Exception as exc:
                LOG.exception("Hardware scan failed")
                payload = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self._send(500, payload, "application/json; charset=utf-8")
            return
        if path in ("/", "/index.html"):
            file_path = ROOT / "index.html"
            if not file_path.is_file():
                self.send_error(404, "index.html is missing")
                return
            self._send(200, file_path.read_bytes(), "text/html; charset=utf-8")
            return
        self.send_error(404, "Not found")

    def log_message(self, fmt: str, *args: Any) -> None:
        LOG.info("%s - %s", self.address_string(), fmt % args)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as exc:
        raise SystemExit(f"Could not start the local server at http://{HOST}:{PORT}: {exc}")

    url = f"http://{HOST}:{PORT}"
    print("=" * 62)
    print(" MJ HARDWARE RESEARCH LAB 2.0")
    print(f" Dashboard: {url}")
    print(" Local-only server. Keep this window open while using it.")
    print(" Press Ctrl+C to stop.")
    print("=" * 62)
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MJ Hardware Research Lab 2.0...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
