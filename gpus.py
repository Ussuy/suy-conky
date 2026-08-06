#!/usr/bin/env python3
"""Descobre todas as GPUs do sistema e imprime markup Conky (estilo One Dark).

Fork: suy-conky (/home/suy/Desktop/ai-projects/suy-conky)

Uso:
  python3 gpus.py [--drm /sys/class/drm] [--coretemp DIR]

Fontes (somente leitura, sem sudo):
  /sys/class/drm/card*/device/uevent      -> PCI_CLASS=30000 + DRIVER (descoberta)
  amdgpu:
    device/gpu_busy_percent              -> uso (%) (recurso exclusivo amdgpu)
    device/hwmon/<hwmonN>/temp1_input    -> temperatura (hwmon name=amdgpu)
  i915:
    device/gt_cur_freq_mhz / gt_max_freq_mhz -> uso (proxy de carga por frequência)
    fallback de temperatura -> coretemp hwmon (mesma do restante do widget)

Paleta One Dark (igual ao conky.conf atual):
  color3 (E06C75) = destaque GPU
  color1 (EFBF7F) = valor/uso
  color6 (56B6C2) = texto secundário
"""

import argparse
import glob
import os
import sys

# Paleta One Dark
C_GPU = "E06C75"
C_VAL = "8FBF7F"
C_MUTED = "56B6C2"

DRIVER_LABELS = {
    "amdgpu": "RX 5500M",
    "i915": "Intel UHD 630",
}
# Drivers que expõem hwmon próprio de temperatura
# Outros (como i915) caem no fallback coretemp.
TEMP_OWN_HWMON = {"amdgpu"}


def read_maybe(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except (OSError, IOError):
        return None


def read_int(path):
    raw = read_maybe(path)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def parse_uevent(path):
    content = read_maybe(path)
    if not content:
        return None
    data = {}
    for line in content.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k] = v
    return data


def discover_hwmon(card_device, name):
    for d in glob.glob(os.path.join(card_device, "hwmon", "hwmon*")):
        if read_maybe(os.path.join(d, "name")) == name:
            return d
    return None


def first_temp(hwmon_dir):
    for f in sorted(glob.glob(os.path.join(hwmon_dir, "temp*_input"))):
        raw = read_maybe(f)
        if raw:
            try:
                return round(int(raw) / 1000)
            except ValueError:
                continue
    return None


def find_coretemp():
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if read_maybe(os.path.join(h, "name")) == "coretemp":
            return h
    return None


def fetch_usage(card, driver):
    device = os.path.join(card, "device")
    if driver == "amdgpu":
        return read_int(os.path.join(device, "gpu_busy_percent"))
    if driver == "i915":
        gt = os.path.join(card, "gt", "gt0")
        cur = read_int(os.path.join(gt, "rps_cur_freq_mhz"))
        mx = read_int(os.path.join(gt, "rps_max_freq_mhz"))
        if cur is None:
            cur = read_int(os.path.join(gt, "punit_req_freq_mhz"))
        if mx is None:
            mx = read_int(os.path.join(gt, "rps_RP0_freq_mhz"))
        if cur is not None and mx:
            return max(0, min(100, round(cur / mx * 100)))
    return None


def fetch_temp(card, driver, coretemp_dir):
    device = os.path.join(card, "device")
    if driver in TEMP_OWN_HWMON:
        hw = discover_hwmon(device, driver)
        if hw:
            t = first_temp(hw)
            if t is not None:
                return t
    if coretemp_dir and os.path.isdir(coretemp_dir):
        return first_temp(coretemp_dir)
    return None


def find_gpus(drm):
    for card in sorted(glob.glob(os.path.join(drm, "card*"))):
        if not os.path.isdir(os.path.join(card, "device")):
            continue
        uev = parse_uevent(os.path.join(card, "device", "uevent"))
        if not uev:
            continue
        cls = uev.get("PCI_CLASS", "")
        is_gpu = False
        try:
            # classe PCI é hexa (ex.: 30000 = 0x030000, 00030000 = 0x030000)
            value = int(cls, 16) & 0xFFFFFF
            is_gpu = (value >> 16) == 0x03  # byte de classe == display/VGA
        except (ValueError, TypeError):
            is_gpu = False
        if is_gpu:
            yield card, uev


def render(drm, coretemp_dir):
    lines = []
    lines.append(
        "${font DejaVu Sans Mono:bold:size=11}"
        f"${{color {C_GPU}}}⎈ GPU ${{color}}${{hr 2}}"
    )
    gpus = list(find_gpus(drm))
    if not gpus:
        lines.append("${font DejaVu Sans Mono:size=10}")
        lines.append(f"${{color {C_MUTED}}}Nenhum GPU encontrado.${{color}}")
        return "\n".join(lines)

    first = True
    for card, uev in gpus:
        if not first:
            lines.append("${hr 1}")
        first = False

        driver = uev.get("DRIVER", "desconhecido")
        label = DRIVER_LABELS.get(driver, driver.upper())
        usage = fetch_usage(card, driver)
        temp = fetch_temp(card, driver, coretemp_dir)

        lines.append("${font DejaVu Sans Mono:size=10}")
        lines.append(
            f"${{color {C_GPU}}}⎈ {label}${{color}}"
            f"${{alignr}}${{color {C_MUTED}}}{os.path.basename(card)}${{color}}"
        )

        usage_str = f"${{color {C_VAL}}}Uso {usage}%${{color}}" if usage is not None else "uso: --"
        temp_str = f"${{color {C_VAL}}}Temp {temp}°C${{color}}" if temp is not None else "temp: --"
        lines.append(f"{usage_str}    {temp_str}")

        if usage is not None:
            lines.append(
                f"${{color {C_GPU}}}${{execbar echo {usage}}}${{color}}"
            )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="GPUs em markup Conky (suy-conky)")
    parser.add_argument("--drm", default="/sys/class/drm")
    parser.add_argument(
        "--coretemp", default=None, help="dir hwmon do coretemp p/ fallback de temp da iGPU"
    )
    args = parser.parse_args()

    coretemp_dir = args.coretemp
    if coretemp_dir is None:
        coretemp_dir = find_coretemp()

    sys.stdout.write(render(args.drm, coretemp_dir))


if __name__ == "__main__":
    main()