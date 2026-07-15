# pci_audit

A single-file Python hardware audit tool for Linux that inspects live PCI devices, checks the kernel driver bound to each device, runs practical validation commands, and generates a polished HTML remediation dashboard.

The script is designed for Ubuntu first, but it works as a general Linux PCI audit tool as long as `lspci` is available. It discovers the machine's real hardware at runtime, collects system identity details such as hostname, CPU, and memory configuration, then writes a human-friendly report with copy-paste remediation commands.

## What the script does

When you run `pci_audit_report.py`, it performs the following steps:

1. Collects machine identity and platform information using standard Linux system sources and commands.
2. Runs a live PCI inventory using `lspci -nn`.
3. Maps devices to their active kernel drivers using `lspci -k -nn`.
4. Classifies important device types such as NVIDIA GPU, general graphics, Wi-Fi, Ethernet, NVMe, USB/Thunderbolt, audio, card readers, and NPUs.
5. Runs supporting validation commands where relevant, such as `nvidia-smi`, `glxinfo`, `vulkaninfo`, `iw`, `nmcli`, `ethtool`, `nvme`, `boltctl`, and `aplay`.
6. Determines whether each device is in a `pass`, `review`, or `action` state.
7. Builds a styled HTML dashboard with grouped device sections and copy buttons for remediation steps.
8. Writes a JSON version of the same audit data for automation or later analysis.

## Expected outputs

Running the script creates two files in the current working directory:

- `pci_audit_report.html`
- `pci_audit_report.json`

### HTML report

The HTML report is intended to be the main deliverable. It includes:

- Hostname and operating system details.
- Kernel, CPU, and memory summary.
- Device counts and high-level audit status.
- Grouped sections for graphics, networking, storage, USB/Thunderbolt, audio, card readers, and accelerators.
- Per-device audit results showing current driver bindings and assessment text.
- Copy-paste remediation command blocks.
- Package installation hints when required tools are missing.

### JSON report

The JSON report contains the same audit data in machine-readable form. It can be used for:

- CI or fleet automation.
- Historical comparisons before and after driver changes.
- Feeding other reporting or compliance workflows.
- Programmatic analysis of device state and remediation suggestions.

## Status meanings

Each reviewed device is assigned one of three states:

- `pass` — the device looks healthy based on driver binding and available validation checks.
- `review` — the device may be functioning, but full validation needs either a connected peripheral, additional userspace tooling, or manual review.
- `action` — the current state suggests that remediation is required, such as a missing driver, missing tooling, or a failed validation command.

## Requirements

### Minimum

- Linux system
- Python 3.9+
- `pciutils` package providing `lspci`

### Recommended

For the most complete audit and remediation guidance, the following tools are useful:

- `pciutils`
- `mesa-utils`
- `vulkan-tools`
- `ethtool`
- `nvme-cli`
- `smartmontools`
- `bolt`
- `alsa-utils`
- `iw`
- `rfkill`
- `ubuntu-drivers-common` on Ubuntu

The script checks for missing tools and includes install commands in remediation sections where appropriate.

## Installation

Clone the repository and make the script executable:

```bash
git clone https://github.com/<your-username>/pci_audit.git
cd pci_audit
chmod +x pci_audit_report.py
```

If `lspci` is missing, install `pciutils` first:

```bash
sudo apt update && sudo apt install -y pciutils
```

## Usage

Basic run:

```bash
./pci_audit_report.py
```

Recommended run with elevated privileges for fuller diagnostics:

```bash
sudo ./pci_audit_report.py
```

After the run completes, open the generated HTML dashboard in a browser:

```bash
xdg-open pci_audit_report.html
```

## Example workflow

A typical usage flow looks like this:

1. Run the audit before making driver changes.
2. Review the HTML dashboard and copy the remediation commands for any device marked `review` or `action`.
3. Apply driver, firmware, or userspace package fixes.
4. Reboot if required.
5. Re-run the script and compare the new report with the previous JSON output.

## How remediation works

The remediation section is intentionally practical rather than theoretical. For each device category, the script proposes commands that are safe and familiar to Linux administrators, including:

- Package installation where a required tool is missing.
- Driver recommendation checks such as `ubuntu-drivers devices` on Ubuntu.
- Validation commands that verify runtime state after a change.
- Log inspection commands for kernel and hardware troubleshooting.

This means the report is not just descriptive; it is designed to be operationally useful during troubleshooting.

## Scope and limitations

This project is focused on PCI devices and their immediate software stack. It does not attempt to:

- Automatically modify drivers or install software on your behalf.
- Guarantee that a vendor's newest driver is always the best driver.
- Fully validate devices that need attached peripherals, external docks, inserted media, or vendor-specific userspace runtimes.
- Replace deeper performance benchmarking or hardware burn-in testing.

Examples of partial-validation categories include:

- USB4 and Thunderbolt devices without a connected dock or peripheral.
- Card readers without inserted media.
- NPUs or accelerators that require vendor runtime libraries.
- GPUs that need workload-specific benchmarking beyond simple driver validation.

## Why this project is useful

Linux driver troubleshooting often requires multiple commands across PCI discovery, kernel binding, firmware checks, package inspection, and runtime validation. This tool consolidates those steps into a single command and turns the output into a report that is easier to review, share, and act on.

It is especially useful for:

- New Linux workstation builds.
- Post-installation driver validation.
- GPU or networking troubleshooting.
- Comparing machine state before and after kernel upgrades.
- Capturing an audit snapshot before handing a system to another engineer.

## Future enhancements

Potential next steps for the project include:

- Distribution-aware package recommendations beyond Ubuntu.
- Better heuristics for vendor-specific driver preference.
- Optional export to Markdown or PDF.
- Historical diff mode between two JSON reports.
- Expanded system summary with disks, interfaces, and loaded services.

## Repository contents

| File | Purpose |
|------|---------|
| `pci_audit_report.py` | Main script that audits the live host and generates the dashboard. |
| `README.md` | Project documentation and usage guide. |

## License

Choose and add a license that matches how you want the project shared and reused.

