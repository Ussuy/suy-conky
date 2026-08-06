#!/usr/bin/env python3
"""Testes do gpus.py sem tocar no sysfs real.

Cria fixtures em /tmp/opencode/suy-conky-fake/ com pseudo-cards DRM e hwmons,
depois roda gpus.py contra elas e confere o output.

Uso:
  python3 test_gpus.py            # rodar bateria de verificações
  python3 test_gpus.py --create   # só criar as fixtures (para inspeção manual)
"""

import argparse
import os
import shutil
import subprocess
import sys

ROOT = "/tmp/opencode/suy-conky-fake"
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gpus.py")

# dirs hwmon usados pelos fixtures, sobe como "coretemp" no /fake/hwmon/ por simplicidade
CORE = os.path.join(ROOT, "hwmon", "hwmon_core")


def w(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(str(content))


def create_full():
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)
    # ---- card1 = i915 (Intel) ----
    card1 = os.path.join(ROOT, "drm", "card1")
    w(os.path.join(card1, "device", "uevent"),
      "DRIVER=i915\nPCI_CLASS=30000\nPCI_ID=8086:3E9B\nPCI_SLOT_NAME=0000:00:02.0\n")
    gt = os.path.join(card1, "gt", "gt0")
    w(os.path.join(gt, "rps_cur_freq_mhz"), "350")
    w(os.path.join(gt, "rps_max_freq_mhz"), "1000")
    w(os.path.join(gt, "rps_RP0_freq_mhz"), "1000")

    # ---- card2 = amdgpu (RX 5500M) ----
    card2 = os.path.join(ROOT, "drm", "card2")
    w(os.path.join(card2, "device", "uevent"),
      "DRIVER=amdgpu\nPCI_CLASS=00030000\nPCI_ID=1002:7340\nPCI_SLOT_NAME=0000:03:00.0\n")
    w(os.path.join(card2, "device", "gpu_busy_percent"), "42")
    ah = os.path.join(card2, "device", "hwmon", "hwmon6")
    w(os.path.join(ah, "name"), "amdgpu")
    w(os.path.join(ah, "temp1_input"), "61000")

    # hwmon coretemp global (fallback p/ i915)
    w(os.path.join(CORE, "name"), "coretemp")
    w(os.path.join(CORE, "temp1_input"), "58000")


def card_empty():
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)
    os.makedirs(os.path.join(ROOT, "hwmon", "hwmon_core"), exist_ok=True)
    w(os.path.join(CORE, "name"), "coretemp")
    w(os.path.join(CORE, "temp1_input"), "40000")


def run(args):
    return subprocess.run(
        [sys.executable, SCRIPT, "--drm", os.path.join(ROOT, "drm"),
         "--coretemp", CORE] + args,
        capture_output=True, text=True,
    )


def check(name, cond, detail=""):
    tag = "OK " if cond else "FAIL"
    print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
    return cond


def test_full():
    create_full()
    r = run([])
    out = r.stdout
    checks = [
        check("exit 0", r.returncode == 0),
        check("cabeçalho GPU", "⎈ GPU" in out),
        check("Intel renderizada", "Intel UHD 630" in out),
        check("Intel uso 35% (350/1000)", "Uso 35%" in out),
        check("Intel temp fallback coretemp 58°C", "Temp 58°C" in out),
        check("RX5500M renderizada", "RX 5500M" in out),
        check("AMD uso 42% (gpu_busy_percent)", "Uso 42%" in out),
        check("AMD temp hwmon 61°C", "Temp 61°C" in out),
        check("execbar presente", "${execbar echo 35}" in out),
    ]
    return all(checks)


def test_empty():
    card_empty()
    r = run([])
    checks = [
        check("exit 0", r.returncode == 0),
        check("mensagem 'Nenhum GPU encontrado'", "Nenhum GPU encontrado" in r.stdout),
        check("cabeçalho mantido", "⎈ GPU" in r.stdout),
    ]
    return all(checks)


def test_hwmon_missing():
    # amdgpu presente, mas sem hwmon -> temp cai p/ coretemp; uso continua
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)
    card2 = os.path.join(ROOT, "drm", "card2")
    w(os.path.join(card2, "device", "uevent"),
      "DRIVER=amdgpu\nPCI_CLASS=00030000\nPCI_ID=5927\nPCI_SLOT_NAME=0000:03:00.0\n")
    w(os.path.join(card2, "device", "gpu_busy_percent"), "42")
    w(os.path.join(CORE, "name"), "coretemp")
    w(os.path.join(CORE, "temp1_input"), "50000")
    r = run([])
    checks = [
        check("exit 0", r.returncode == 0),
        check("uso 42% se manteve", "Uso 42%" in r.stdout),
        check("fallback temp coretemp 51°C", "Temp 50°C" in r.stdout),
    ]
    shutil.rmtree(ROOT)
    return all(checks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    if args.create:
        create_full()
        print(f"Fixtures criadas em {ROOT}")
        return
    results = [test_full(), test_empty(), test_hwmon_missing()]
    total = sum(results)
    print(f"\n{total}/3 baterias passaram")
    sys.exit(0 if total == 3 else 1)


if __name__ == "__main__":
    main()