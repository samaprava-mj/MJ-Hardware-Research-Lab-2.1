# MJ Hardware Research Lab 2.0

A local-first Windows hardware dashboard with a Python standard-library HTTP server and a responsive HTML/CSS/JavaScript frontend.

## What it does

- **Overview:** system identity, CPU and memory summary, storage snapshot, and usage history.
- **Processor & Memory:** processor name, core/thread counts, sampled CPU load, OS-visible memory totals and estimated utilization.
- **Storage:** fixed logical volumes, capacity/free-space figures, and physical disk inventory.
- **USB Explorer:** present USB-class devices, manufacturer, Windows status, and device instance IDs; includes a live filter.
- **Graphics:** graphics adapter names, driver versions, Windows status, and adapter memory when reported.
- **Reports:** export the latest successful scan as a timestamped JSON file.

## Requirements

- Windows 11 (Windows 10 should also work).
- Python 3.10 or newer recommended.
- Windows PowerShell (`powershell.exe`) and the built-in CIM/Plug and Play cmdlets.
- A modern browser.

No `pip install` step is required. The Python backend uses only the standard library. The browser frontend uses no external CDN, framework, analytics, or paid service.

## Run on Windows 11

1. Extract the project folder somewhere convenient, for example:
   `C:\MJ-Hardware-Research-Lab-2.0`
2. Open **PowerShell**.
3. Change to the extracted folder (adjust the path if you chose another location):

   ```powershell
   cd "$HOME\Downloads\MJ-Hardware-Research-Lab-2.0"
   ```

4. Check Python:

   ```powershell
   py --version
   ```

   If `py` is not recognized, install Python from https://www.python.org/downloads/ and enable **Add python.exe to PATH** during setup.

5. Start the dashboard:

   ```powershell
   py app.py
   ```

6. Your browser should open automatically at:

   `http://127.0.0.1:8765`

   If it does not, copy that address into your browser.

7. Keep the PowerShell window open while using the dashboard. Press **Ctrl+C** in that window to stop the server.

## Optional: run without the Python launcher

```powershell
python app.py
```

## How the scan works

The Python server invokes Windows PowerShell locally and reads Windows CIM / Plug and Play inventory:

- `Win32_Processor` for processor identification and topology.
- `Win32_OperatingSystem` for OS-visible physical memory.
- `Win32_PerfRawData_PerfOS_Processor` for a short CPU-load sample.
- `Win32_LogicalDisk` for fixed logical-volume capacity and free space.
- `Win32_DiskDrive` for physical disk inventory.
- `Win32_VideoController` for graphics adapter inventory.
- `Get-PnpDevice -PresentOnly -Class USB` for present USB-class devices.

All hardware queries are intended to be read-only. The app does not install drivers, change device settings, run stress tests, benchmark components, or write to disks.

## Important interpretation notes

- A missing or unsupported reading is shown as **Unavailable**, not as `0`.
- CPU load is sampled over approximately one second when you press Scan. It is not continuous monitoring, a temperature reading, or a benchmark.
- Memory utilization is estimated from the OS-visible total and available memory values.
- Windows device status is inventory information only. It does **not** certify that a component is physically healthy.
- Adapter memory may not be reported accurately for every graphics adapter; unavailable values are not guessed.
- The USB inventory can include internal USB hubs/controllers as well as external devices.
- A scan can return partial results. Category-specific PowerShell errors are shown under Scan diagnostics while other categories remain available.

## Network and privacy

- The server binds only to `127.0.0.1` (loopback), so it is intended for use on the same computer.
- It does not expose a public web service or contact third-party APIs.
- JSON reports can include your Windows computer name, hardware models, and device instance IDs. Review reports before sharing them.

## Troubleshooting

### Port 8765 is already in use

Close the other application using that port, or change `PORT = 8765` near the top of `app.py` and then open the matching localhost URL.

### PowerShell or a hardware category is unavailable

Confirm Windows PowerShell is available:

```powershell
Get-Command powershell.exe
```

Some Windows editions or system policies may restrict individual CIM or Plug and Play queries. The dashboard reports category-level errors instead of inventing readings.

### Browser says it cannot connect

Make sure the PowerShell window is still running and visit `http://127.0.0.1:8765` again.

### Python command is not found

Try `py app.py`. If neither `py` nor `python` works, install Python 3 from the official Python website and enable PATH integration.

## Project files

- `app.py` — local HTTP server and Windows hardware collection.
- `index.html` — complete responsive dashboard and client-side JSON export.
- `README.md` — setup, usage, and interpretation notes.
