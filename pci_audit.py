#!/usr/bin/env python3
import html
import json
import platform
import re
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple


def run(cmd: List[str]) -> Tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, text=True, capture_output=True)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except FileNotFoundError:
        return 127, '', f'command not found: {cmd[0]}'


def sh(cmd: str) -> Tuple[int, str, str]:
    return run(['bash', '-lc', cmd])


def cmd_exists(name: str) -> bool:
    return shutil.which(name) is not None


def pkg_installed_deb(pkg: str) -> bool:
    return sh(f"dpkg-query -W -f='${{Status}}' {pkg} 2>/dev/null | grep -q 'install ok installed'")[0] == 0


def pkg_installed_snap(pkg: str) -> bool:
    return sh(f"snap list {pkg} >/dev/null 2>&1")[0] == 0


def esc(s: str) -> str:
    return html.escape(str(s or ''))


def get_runtime_lspci() -> str:
    for cmd in (['lspci', '-nn'], ['/usr/bin/lspci', '-nn'], ['/sbin/lspci', '-nn']):
        rc, out, _ = run(cmd)
        if rc == 0 and out.strip():
            return out
    raise SystemExit('lspci not found. Install pciutils first: sudo apt update && sudo apt install pciutils')


def parse_lspci(text: str) -> List[Dict[str, str]]:
    out = []
    for line in text.splitlines():
        m = re.match(r'^(?P<slot>[a-f0-9]{2}:[a-f0-9]{2}\.[0-7])\s+(?P<class>[^:]+):\s+(?P<name>.+)$', line, re.I)
        if m:
            out.append(m.groupdict())
    return out


def os_release() -> Dict[str, str]:
    vals = {}
    p = Path('/etc/os-release')
    if p.exists():
        for line in p.read_text().splitlines():
            if '=' in line:
                k, v = line.split('=', 1)
                vals[k] = v.strip().strip('"')
    return vals


def get_lspci_k() -> Dict[str, Dict[str, str]]:
    rc, out, _ = run(['lspci', '-k', '-nn'])
    res = {}
    if rc != 0:
        return res
    cur = None
    for line in out.splitlines():
        if re.match(r'^[a-f0-9]{2}:[a-f0-9]{2}\.[0-7]', line, re.I):
            cur = line.split()[0]
            res[cur] = {'header': line}
        elif cur:
            s = line.strip()
            if s.startswith('Kernel driver in use:'):
                res[cur]['driver'] = s.split(':', 1)[1].strip()
            elif s.startswith('Kernel modules:'):
                res[cur]['modules'] = s.split(':', 1)[1].strip()
    return res


def apt_or_snap(apt_pkg: str = '', snap_pkg: str = '') -> List[str]:
    cmds = []
    if apt_pkg and not pkg_installed_deb(apt_pkg):
        cmds.append(f'sudo apt update && sudo apt install -y {apt_pkg}')
    if snap_pkg and not pkg_installed_snap(snap_pkg):
        cmds.append(f'sudo snap install {snap_pkg}')
    return cmds


def parse_key_value_lines(text: str) -> Dict[str, str]:
    vals = {}
    for line in text.splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            vals[k.strip()] = v.strip()
    return vals


def meminfo() -> Dict[str, int]:
    vals = {}
    p = Path('/proc/meminfo')
    if p.exists():
        for line in p.read_text().splitlines():
            if ':' in line:
                k, v = line.split(':', 1)
                parts = v.strip().split()
                if parts and parts[0].isdigit():
                    vals[k] = int(parts[0])
    return vals


def kib_to_human(kib: int) -> str:
    units = ['KiB', 'MiB', 'GiB', 'TiB']
    val = float(kib)
    idx = 0
    while val >= 1024 and idx < len(units) - 1:
        val /= 1024
        idx += 1
    return f'{val:.1f} {units[idx]}'


def collect_machine_details() -> Dict[str, str]:
    osr = os_release()
    hostname = socket.gethostname()
    rc, hostout, _ = sh('hostnamectl status')
    hostvals = parse_key_value_lines(hostout) if rc == 0 else {}
    rc, cpuout, _ = sh('lscpu')
    cpuvals = parse_key_value_lines(cpuout) if rc == 0 else {}
    mem = meminfo()
    mem_total = mem.get('MemTotal', 0)
    mem_avail = mem.get('MemAvailable', 0)
    swap_total = mem.get('SwapTotal', 0)
    swap_free = mem.get('SwapFree', 0)
    rc, freeout, _ = sh('free -h')

    return {
        'hostname': hostname,
        'static_hostname': hostvals.get('Static hostname', hostname),
        'icon_name': hostvals.get('Icon name', ''),
        'chassis': hostvals.get('Chassis', ''),
        'machine_id': hostvals.get('Machine ID', ''),
        'boot_id': hostvals.get('Boot ID', ''),
        'os': osr.get('PRETTY_NAME', 'unknown'),
        'kernel': platform.release(),
        'architecture': cpuvals.get('Architecture', platform.machine()),
        'cpu_model': cpuvals.get('Model name', 'unknown'),
        'cpu_count': cpuvals.get('CPU(s)', 'unknown'),
        'threads_per_core': cpuvals.get('Thread(s) per core', 'unknown'),
        'cores_per_socket': cpuvals.get('Core(s) per socket', 'unknown'),
        'sockets': cpuvals.get('Socket(s)', 'unknown'),
        'cpu_max_mhz': cpuvals.get('CPU max MHz', cpuvals.get('CPU MHz', 'unknown')),
        'mem_total': kib_to_human(mem_total) if mem_total else 'unknown',
        'mem_available': kib_to_human(mem_avail) if mem_avail else 'unknown',
        'swap_total': kib_to_human(swap_total) if swap_total else '0.0 KiB',
        'swap_free': kib_to_human(swap_free) if swap_free else '0.0 KiB',
        'free_h': freeout,
    }


def gather_commands() -> Dict[str, Dict[str, str]]:
    cmds = {
        'nvidia_smi': 'nvidia-smi -L',
        'glxinfo': 'glxinfo -B',
        'vulkaninfo': 'vulkaninfo --summary',
        'iw_dev': 'iw dev',
        'nmcli': 'nmcli device status',
        'rfkill': 'rfkill list',
        'ip_link': 'ip -br link',
        'ethtool': 'for i in $(ls /sys/class/net 2>/dev/null | grep -v lo); do echo "=== $i ==="; ethtool $i 2>/dev/null | egrep "Speed:|Duplex:|Link detected:"; done',
        'lsusb_t': 'lsusb -t',
        'boltctl': 'boltctl list',
        'nvme_list': 'nvme list',
        'aplay': 'aplay -l',
        'lsmod': 'lsmod | head -n 400',
        'dmesg': 'dmesg -T | tail -n 160',
        'mokutil': 'mokutil --sb-state',
        'ubuntu_drivers': 'ubuntu-drivers devices',
        'wpctl': 'wpctl status',
    }
    out = {}
    for k, cmd in cmds.items():
        rc, stdout, stderr = sh(cmd)
        out[k] = {'rc': rc, 'stdout': stdout, 'stderr': stderr}
    return out


def classify(name: str, dev_class: str) -> str:
    t = f'{dev_class} {name}'.lower()
    if any(x in t for x in ['nvidia', 'geforce', 'quadro', 'tesla']) and ('vga' in t or 'display controller' in t):
        return 'nvidia_gpu'
    if ('vga' in t or 'display controller' in t) and any(x in t for x in ['amd', 'ati', 'radeon', 'intel', 'arc']):
        return 'graphics'
    if 'network controller' in t:
        return 'wifi'
    if 'ethernet controller' in t:
        return 'ethernet'
    if 'card reader' in t:
        return 'cardreader'
    if 'non-volatile memory controller' in t:
        return 'nvme'
    if 'thunderbolt' in t or 'usb4' in t or 'usb controller' in t:
        return 'usb4'
    if 'audio device' in t:
        return 'audio'
    if 'neural processing unit' in t or ' npu' in t or 'acceleration' in t:
        return 'npu'
    return 'core'


def group_title(kind: str) -> str:
    return {
        'nvidia_gpu': 'NVIDIA GPU',
        'graphics': 'Graphics',
        'wifi': 'Wi-Fi',
        'ethernet': 'Ethernet',
        'cardreader': 'Card reader',
        'nvme': 'Storage',
        'usb4': 'USB / Thunderbolt',
        'audio': 'Audio',
        'npu': 'Accelerators',
        'core': 'Core platform',
    }.get(kind, kind)


def remediation(kind: str, current_driver: str, data: Dict) -> List[str]:
    rec = []
    c = data['commands']
    secure_boot = c['mokutil']['stdout'].lower() if c['mokutil']['rc'] == 0 else ''

    if kind == 'nvidia_gpu':
        rec += apt_or_snap('ubuntu-drivers-common')
        rec += [
            'ubuntu-drivers devices',
            'sudo ubuntu-drivers install',
            '# If Ubuntu recommends a specific NVIDIA branch, use that exact package.',
            'sudo reboot',
            'nvidia-smi',
        ]
        if 'enabled' in secure_boot:
            rec.append('# Secure Boot is enabled; complete MOK enrollment if prompted during NVIDIA install.')
        if not cmd_exists('nvidia-smi'):
            rec.append('# nvidia-smi normally arrives with the NVIDIA driver package.')
    elif kind == 'graphics':
        rec += apt_or_snap('mesa-utils')
        rec += apt_or_snap('vulkan-tools')
        rec += apt_or_snap('mesa-vulkan-drivers')
        rec += [
            'sudo apt update && sudo apt install --reinstall -y linux-firmware mesa-utils vulkan-tools mesa-vulkan-drivers',
            'glxinfo -B',
            'vulkaninfo --summary',
            'lsmod | egrep "amdgpu|i915|xe|nouveau"',
        ]
    elif kind == 'wifi':
        rec += apt_or_snap('iw')
        rec += apt_or_snap('rfkill')
        rec += [
            'uname -r',
            'sudo apt update && sudo apt install --reinstall -y linux-firmware network-manager',
            'rfkill list',
            'nmcli device status',
            'iw dev',
            'dmesg -T | grep -i -E "wifi|wlan|firmware|iwl|ath|brcm|mt7" | tail -n 80',
        ]
    elif kind == 'ethernet':
        rec += apt_or_snap('ethtool')
        rec += [
            'ip -br link',
            'ethtool <iface>',
            'journalctl -k -b | grep -i -E "link up|link down|r8169|r8125|igc|e1000|tg3"',
            '# Stay on the in-kernel driver unless you have an actual stability or negotiation problem.',
        ]
    elif kind == 'cardreader':
        rec += [
            'lsmod | grep -i -E "rtsx|sdhci|mmc"',
            'dmesg -T | grep -i -E "card reader|rtsx|mmc" | tail -n 40',
            '# Insert known-good media and re-run lsblk plus dmesg for a real functional test.',
        ]
    elif kind == 'nvme':
        rec += apt_or_snap('nvme-cli')
        rec += apt_or_snap('smartmontools')
        rec += [
            'sudo nvme list',
            'sudo smartctl -a /dev/nvme0',
        ]
    elif kind == 'usb4':
        rec += apt_or_snap('bolt')
        rec += [
            'boltctl list',
            'lsusb -t',
            'journalctl -k -b | grep -i -E "thunderbolt|usb4|xhci|type-c"',
            '# Full USB4/Thunderbolt validation needs a connected dock, display, or device.',
        ]
    elif kind == 'audio':
        rec += apt_or_snap('alsa-utils')
        rec += [
            'aplay -l',
            'wpctl status',
            'speaker-test -c 2 -t wav',
        ]
    elif kind == 'npu':
        rec += [
            'dmesg -T | grep -i -E "npu|xdna|accel" | tail -n 80',
            '# Keep kernel and firmware current; many NPUs also need vendor userspace runtime for real workload validation.',
        ]
    return rec


def evaluate(kind: str, current_driver: str, data: Dict) -> Tuple[str, str]:
    c = data['commands']
    if kind == 'nvidia_gpu':
        if c['nvidia_smi']['rc'] == 0 and ('nvidia' in current_driver or 'nvidia' in c['lsmod']['stdout']):
            return 'pass', 'NVIDIA driver is active and nvidia-smi succeeded'
        return 'action', 'NVIDIA stack not fully operational'
    if kind == 'graphics':
        if current_driver not in ('unknown', ''):
            return 'pass', f'Graphics device is bound to {current_driver}'
        return 'action', 'Graphics device has no visible kernel binding'
    if kind == 'wifi':
        if 'wifi' in c['nmcli']['stdout'].lower() or 'Interface' in c['iw_dev']['stdout']:
            return 'pass', 'Wireless interface is visible'
        return 'action', 'Wireless device not fully usable'
    if kind == 'ethernet':
        if current_driver not in ('unknown', ''):
            return 'pass', f'Ethernet bound to {current_driver}'
        return 'action', 'Ethernet device has no visible kernel binding'
    if kind == 'cardreader':
        if current_driver not in ('unknown', ''):
            return 'pass', f'Card reader bound to {current_driver}'
        return 'action', 'Card reader has no visible kernel binding'
    if kind == 'nvme':
        if current_driver == 'nvme':
            return 'pass', 'NVMe controller bound to nvme'
        return 'action', 'NVMe controller not bound to nvme'
    if kind == 'usb4':
        return 'review', 'USB/Thunderbolt usually needs an attached device for full validation'
    if kind == 'audio':
        return ('pass', 'Audio devices enumerated by ALSA') if c['aplay']['rc'] == 0 else ('review', 'Audio stack needs manual validation')
    if kind == 'npu':
        return 'review', 'Accelerator presence may need vendor runtime for full validation'
    return 'pass', 'Enumerated'


def code_block(lines: List[str]) -> str:
    joined = '\n'.join(lines).strip()
    return f'<div class="code-wrap"><button class="copy-btn" onclick="copyCode(this)">Copy</button><pre><code>{esc(joined)}</code></pre></div>'


def machine_cards(m: Dict[str, str]) -> str:
    cards = [
        ('Hostname', m['static_hostname']),
        ('Operating system', m['os']),
        ('Kernel', m['kernel']),
        ('Architecture', m['architecture']),
        ('CPU model', m['cpu_model']),
        ('Logical CPUs', m['cpu_count']),
        ('Threads per core', m['threads_per_core']),
        ('Cores per socket', m['cores_per_socket']),
        ('Sockets', m['sockets']),
        ('CPU max MHz', m['cpu_max_mhz']),
        ('Memory total', m['mem_total']),
        ('Memory available', m['mem_available']),
        ('Swap total', m['swap_total']),
        ('Swap free', m['swap_free']),
    ]
    return ''.join([f'<div class="mini-card"><span class="k">{esc(k)}</span><span class="v">{esc(v)}</span></div>' for k, v in cards])


def render_html(report: Dict) -> str:
    devices = [d for d in report['devices'] if d['kind'] != 'core']
    machine = report['machine']
    counts = {'pass': 0, 'review': 0, 'action': 0}
    for d in devices:
        counts[d['status']] = counts.get(d['status'], 0) + 1

    grouped: Dict[str, List[Dict]] = {}
    for d in devices:
        grouped.setdefault(d['kind'], []).append(d)

    sections = []
    order = ['nvidia_gpu', 'graphics', 'wifi', 'ethernet', 'nvme', 'usb4', 'audio', 'cardreader', 'npu']
    for kind in order:
        items = grouped.get(kind, [])
        if not items:
            continue
        cards = []
        for d in items:
            steps = d['remediation'] if d['remediation'] else ['# No remediation needed; audit checks passed.']
            cards.append(f'''
<article class="device-card status-{esc(d['status'])}">
  <div class="device-head">
    <div>
      <h3>{esc(d['name'])}</h3>
      <p class="meta">{esc(d['slot'])} · {esc(d['class'])}</p>
    </div>
    <span class="badge badge-{esc(d['status'])}">{esc(d['status']).upper()}</span>
  </div>
  <div class="two-col">
    <div>
      <h4>Audit result</h4>
      <ul class="facts">
        <li><strong>Driver:</strong> {esc(d['current_driver']) or 'unknown'}</li>
        <li><strong>Kernel modules:</strong> {esc(d['kernel_modules']) or 'n/a'}</li>
        <li><strong>Assessment:</strong> {esc(d['reason'])}</li>
      </ul>
    </div>
    <div>
      <h4>Copy-paste remediation</h4>
      {code_block(steps)}
    </div>
  </div>
</article>
''')
        sections.append(f'''
<section class="category-section">
  <div class="section-head">
    <h2>{esc(group_title(kind))}</h2>
    <p>{len(items)} device(s)</p>
  </div>
  {''.join(cards)}
</section>
''')

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PCI Audit Dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root {{
  --bg:#08111f; --bg2:#0b1527; --panel:rgba(11,21,39,.72); --panel-2:rgba(15,23,42,.82); --text:#e8edf7;
  --muted:#9fb0c9; --border:rgba(148,163,184,.18); --accent:#60a5fa; --accent2:#22d3ee;
  --pass:#22c55e; --review:#f59e0b; --action:#ef4444; --shadow:0 20px 60px rgba(2,8,23,.45);
}}
* {{ box-sizing:border-box; }}
html {{ scroll-behavior:smooth; }}
body {{ margin:0; font-family:'Inter',system-ui,sans-serif; color:var(--text); background:radial-gradient(circle at top left, rgba(34,211,238,.12), transparent 30%), radial-gradient(circle at top right, rgba(96,165,250,.10), transparent 25%), linear-gradient(180deg, #050b16 0%, #0a1324 100%); }}
.container {{ max-width: 1400px; margin: 0 auto; padding: 28px 18px 56px; }}
.hero {{ background:linear-gradient(135deg, rgba(15,23,42,.92), rgba(17,24,39,.72)); border:1px solid var(--border); border-radius:28px; padding:28px; box-shadow:var(--shadow); backdrop-filter: blur(12px); }}
.hero-top {{ display:flex; justify-content:space-between; gap:18px; align-items:flex-start; flex-wrap:wrap; }}
.eyebrow {{ color:var(--accent2); font-size:.9rem; letter-spacing:.12em; text-transform:uppercase; font-weight:700; }}
h1 {{ margin:8px 0 10px; font-size:clamp(2rem, 3vw, 3.6rem); line-height:1.05; }}
.lead {{ margin:0; max-width:90ch; color:var(--muted); }}
.pill-row {{ display:flex; gap:10px; flex-wrap:wrap; margin-top:16px; }}
.pill {{ border:1px solid var(--border); background:rgba(2,6,23,.35); padding:10px 14px; border-radius:999px; color:#d7e3f4; font-size:.92rem; }}
.stat-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:14px; margin-top:22px; }}
.stat {{ background:var(--panel); border:1px solid var(--border); border-radius:20px; padding:18px; }}
.stat .num {{ display:block; font-size:2rem; font-weight:800; color:#fff; }}
.stat .label {{ color:var(--muted); }}
.machine {{ margin-top:18px; background:var(--panel); border:1px solid var(--border); border-radius:24px; padding:18px; }}
.machine h2, .details h2, .section-head h2 {{ margin:0 0 10px; font-size:1.15rem; }}
.mini-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; }}
.mini-card {{ background:var(--panel-2); border:1px solid var(--border); border-radius:16px; padding:14px; min-height:84px; }}
.mini-card .k {{ display:block; color:var(--muted); font-size:.84rem; margin-bottom:8px; }}
.mini-card .v {{ display:block; color:#fff; font-weight:600; line-height:1.35; }}
.category-section {{ margin-top:22px; }}
.section-head {{ display:flex; justify-content:space-between; align-items:end; gap:12px; margin-bottom:12px; }}
.section-head p {{ margin:0; color:var(--muted); }}
.device-card {{ background:linear-gradient(180deg, rgba(15,23,42,.88), rgba(8,15,29,.92)); border:1px solid var(--border); border-radius:24px; padding:18px; box-shadow:var(--shadow); margin-bottom:14px; }}
.device-card.status-pass {{ border-color:rgba(34,197,94,.25); }}
.device-card.status-review {{ border-color:rgba(245,158,11,.28); }}
.device-card.status-action {{ border-color:rgba(239,68,68,.28); }}
.device-head {{ display:flex; justify-content:space-between; gap:14px; align-items:flex-start; margin-bottom:14px; }}
.device-head h3 {{ margin:0 0 6px; font-size:1.12rem; }}
.meta {{ margin:0; color:var(--muted); font-size:.92rem; }}
.badge {{ display:inline-flex; align-items:center; gap:8px; padding:8px 12px; border-radius:999px; font-size:.82rem; font-weight:800; letter-spacing:.04em; }}
.badge-pass {{ background:rgba(20,83,45,.65); color:#bbf7d0; }}
.badge-review {{ background:rgba(120,53,15,.6); color:#fde68a; }}
.badge-action {{ background:rgba(127,29,29,.6); color:#fecaca; }}
.two-col {{ display:grid; grid-template-columns:1fr 1.35fr; gap:16px; }}
.facts {{ margin:0; padding-left:18px; color:var(--muted); line-height:1.6; }}
.facts strong {{ color:#fff; }}
.code-wrap {{ position:relative; }}
.copy-btn {{ position:absolute; top:10px; right:10px; border:1px solid rgba(148,163,184,.24); background:#0b1220; color:#fff; padding:8px 11px; border-radius:10px; cursor:pointer; font-weight:600; }}
pre {{ margin:0; overflow:auto; background:#020817; border:1px solid rgba(30,41,59,.9); border-radius:18px; padding:18px; padding-top:50px; min-height:180px; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:.92rem; color:#dbeafe; white-space:pre-wrap; word-break:break-word; }}
.details {{ margin-top:24px; background:var(--panel); border:1px solid var(--border); border-radius:24px; padding:18px; }}
.small {{ color:var(--muted); }}
footer {{ margin-top:22px; color:var(--muted); font-size:.92rem; }}
@media (max-width: 980px) {{ .two-col {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="container">
  <section class="hero">
    <div class="hero-top">
      <div>
        <div class="eyebrow">Linux PCI Driver Audit</div>
        <h1>{esc(machine['static_hostname'])}</h1>
        <p class="lead">A live hardware audit and remediation dashboard generated from the current machine using hostname, CPU, memory, and PCI driver data. Each remediation block is designed for direct copy-paste into a terminal.</p>
        <div class="pill-row">
          <span class="pill">{esc(machine['os'])}</span>
          <span class="pill">Kernel {esc(machine['kernel'])}</span>
          <span class="pill">{esc(machine['architecture'])}</span>
          <span class="pill">{esc(machine['cpu_model'])}</span>
        </div>
      </div>
    </div>
    <div class="stat-grid">
      <div class="stat"><span class="num">{len(devices)}</span><span class="label">Devices reviewed</span></div>
      <div class="stat"><span class="num">{counts['pass']}</span><span class="label">Pass</span></div>
      <div class="stat"><span class="num">{counts['review']}</span><span class="label">Review</span></div>
      <div class="stat"><span class="num">{counts['action']}</span><span class="label">Action</span></div>
    </div>
    <div class="machine">
      <h2>Machine details</h2>
      <div class="mini-grid">
        {machine_cards(machine)}
      </div>
    </div>
  </section>

  {''.join(sections)}

  <section class="details">
    <h2>Baseline commands</h2>
    <p class="small">These are the core commands used to build the report and validate system identity, CPU, memory, and PCI driver binding.</p>
    {code_block(['hostnamectl status', 'lscpu', 'free -h', 'lspci -nn', 'lspci -k -nn'])}
  </section>

  <footer>Generated locally from the running machine. Re-run the script after driver changes, firmware updates, or kernel upgrades to refresh the dashboard.</footer>
</div>
<script>
function copyCode(btn) {{
  const code = btn.parentElement.querySelector('code').innerText;
  navigator.clipboard.writeText(code).then(() => {{
    const old = btn.innerText; btn.innerText = 'Copied';
    setTimeout(() => btn.innerText = old, 1200);
  }});
}}
</script>
</body>
</html>'''


def main():
    runtime_lspci = get_runtime_lspci()
    machine = collect_machine_details()
    system = {
        'kernel': platform.release(),
        'os_release': os_release(),
        'lspci_k': get_lspci_k(),
        'commands': gather_commands(),
    }
    devices = []
    for dev in parse_lspci(runtime_lspci):
        kind = classify(dev['name'], dev['class'])
        current_driver = system['lspci_k'].get(dev['slot'], {}).get('driver', 'unknown')
        status, reason = evaluate(kind, current_driver, system)
        devices.append({
            'slot': dev['slot'],
            'class': dev['class'],
            'name': dev['name'],
            'kind': kind,
            'current_driver': current_driver,
            'kernel_modules': system['lspci_k'].get(dev['slot'], {}).get('modules', ''),
            'status': status,
            'reason': reason,
            'remediation': remediation(kind, current_driver, system),
        })

    report = {'machine': machine, 'system': system, 'devices': devices}
    out_html = Path('pci_audit_report.html')
    out_json = Path('pci_audit_report.json')
    out_html.write_text(render_html(report), encoding='utf-8')
    out_json.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Wrote {out_html} and {out_json}')


if __name__ == '__main__':
    main()
