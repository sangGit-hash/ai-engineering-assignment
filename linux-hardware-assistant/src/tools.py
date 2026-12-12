import os
import json
import shutil
import subprocess
from typing import Dict, List, Optional
from src.schemas import ToolExecutionResult
from src.parsers import (
    parse_lscpu_json,
    parse_free_meminfo,
    parse_lsblk_json,
    parse_lspci_gpu,
)

# Strict read-only allow-listed command table (shell=False, zero user args)
ALLOWLISTED_COMMANDS: Dict[str, List[str]] = {
    "lscpu": ["lscpu", "-J"],
    "free": ["free", "-b"],
    "lsblk": ["lsblk", "-J", "-b", "-o", "NAME,TYPE,SIZE,TRAN,RO,RM,MODEL"],
    "lspci": ["lspci", "-k"],
    "dmidecode_mem": ["dmidecode", "-t", "memory"],
    "sudo_dmidecode_mem": ["sudo", "-n", "dmidecode", "-t", "memory"],
}

# Realistic hardware telemetry fixtures for --demo mode or non-Linux development
DEMO_FIXTURES = {
    "lscpu": json.dumps({
        "lscpu": [
            {"field": "Architecture:", "data": "x86_64"},
            {"field": "CPU(s):", "data": "16"},
            {"field": "Thread(s) per core:", "data": "2"},
            {"field": "Socket(s):", "data": "1"},
            {"field": "Model name:", "data": "AMD Ryzen 7 7840HS with Radeon 780M Graphics"},
            {"field": "CPU max MHz:", "data": "5100.0000"},
        ]
    }),
    "free": (
        "               total        used        free      shared  buff/cache   available\n"
        "Mem:     17179869184  51539607552  8656976384   367001600  3368550400  115964116992\n"
        "Swap:     8589934592           0  8589934592\n"
    ),
    "dmidecode_mem": (
        "Physical Memory Array\n"
        "\tLocation: System Board\n"
        "\t# of Devices: 2\n"
        "\tMaximum Capacity: 64 GB\n"
        "\tError Correction Type: None\n\n"
        "Memory Device\n"
        "\tSize: 16 GB\n"
        "\tForm Factor: SODIMM\n"
        "\tLocator: DIMM 0\n"
        "\tType: DDR5\n"
        "\tSpeed: 5600 MT/s\n\n"
        "Memory Device\n"
        "\tSize: No Module Installed\n"
        "\tForm Factor: SODIMM\n"
        "\tLocator: DIMM 1\n"
        "\tType: DDR5\n"
    ),
    "lsblk": json.dumps({
        "blockdevices": [
            {
                "name": "nvme0n1",
                "type": "disk",
                "size": 1024209543168,
                "tran": "nvme",
                "ro": False,
                "rm": False,
                "model": "SAMSUNG MZVL21T0HCLR-00B00",
            }
        ]
    }),
    "lspci": (
        "00:02.0 VGA compatible controller: AMD/ATI Phoenix1 [Radeon 780M] (rev c6)\n"
        "\tSubsystem: Lenovo Device 380d\n"
        "\tKernel driver in use: amdgpu\n"
        "01:00.0 3D controller: NVIDIA Corporation AD107M [GeForce RTX 4060 Max-Q / Mobile] (rev a1)\n"
        "\tSubsystem: Lenovo Device 380e\n"
        "\tKernel driver in use: nvidia\n"
        "02:00.0 Non-Volatile memory controller: Samsung Electronics Co Ltd NVMe SSD Controller PM9A1/PM9A3/980PRO\n"
        "\tKernel driver in use: nvme\n"
    ),
}


class SafeHardwareInspector:
    def __init__(self, demo_mode: bool = False):
        self.demo_mode = demo_mode

    def _run_allowlisted(self, key: str, timeout: int = 5) -> tuple[bool, str]:
        if self.demo_mode:
            return True, DEMO_FIXTURES.get(key, "")

        if key not in ALLOWLISTED_COMMANDS:
            return False, f"Security policy blocked unapproved command key: {key}"

        cmd = ALLOWLISTED_COMMANDS[key]
        if shutil.which(cmd[0]) is None:
            return False, f"Binary '{cmd[0]}' not installed on this Linux distribution."

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                check=False,
            )
            if proc.returncode != 0:
                return False, proc.stderr.strip() or f"Command exited with code {proc.returncode}"
            return True, proc.stdout
        except Exception as exc:
            return False, str(exc)

    def _read_sysfs_dmi_board(self) -> Optional[str]:
        """Unprivileged fallback for board/vendor metadata via /sys/class/dmi/id."""
        if self.demo_mode:
            return "Lenovo Legion Slim 5 (16APH8)"
        try:
            with open("/sys/class/dmi/id/board_vendor", "r", encoding="utf-8") as f1, open(
                "/sys/class/dmi/id/product_name", "r", encoding="utf-8"
            ) as f2:
                return f"{f1.read().strip()} {f2.read().strip()}"
        except OSError:
            return None

    def get_memory_specs(self) -> ToolExecutionResult:
        warnings: List[str] = []
        ok_free, free_out = self._run_allowlisted("free")
        if not ok_free:
            return ToolExecutionResult(tool_name="get_memory_specs", success=False, warnings=[free_out])

        dmi_out: Optional[str] = None
        if self.demo_mode:
            dmi_out = DEMO_FIXTURES["dmidecode_mem"]
        else:
            geteuid = getattr(os, "geteuid", lambda: -1)
            cmd_key = "dmidecode_mem" if geteuid() == 0 else "sudo_dmidecode_mem"
            ok_dmi, dmi_res = self._run_allowlisted(cmd_key)
            if ok_dmi:
                dmi_out = dmi_res
            else:
                warnings.append(
                    f"dmidecode unavailable ({dmi_res}). Run with sudo for DIMM slot details."
                )

        mem_info = parse_free_meminfo(free_out, dmi_out)
        if mem_info.privilege_note:
            warnings.append(mem_info.privilege_note)

        data = mem_info.model_dump()
        data["board_model"] = self._read_sysfs_dmi_board()
        return ToolExecutionResult(tool_name="get_memory_specs", success=True, data=data, warnings=warnings)

    def get_storage_specs(self) -> ToolExecutionResult:
        warnings: List[str] = []
        ok_blk, blk_out = self._run_allowlisted("lsblk")
        if not ok_blk:
            return ToolExecutionResult(tool_name="get_storage_specs", success=False, warnings=[blk_out])

        ok_pci, pci_out = self._run_allowlisted("lspci")
        if not ok_pci:
            warnings.append(f"lspci unavailable ({pci_out}); PCIe controller details omitted.")
            pci_out = ""

        disks = parse_lsblk_json(blk_out, pci_out)
        return ToolExecutionResult(
            tool_name="get_storage_specs",
            success=True,
            data={"disks": [d.model_dump() for d in disks]},
            warnings=warnings,
        )

    def get_cpu_specs(self) -> ToolExecutionResult:
        ok, out = self._run_allowlisted("lscpu")
        if not ok:
            return ToolExecutionResult(tool_name="get_cpu_specs", success=False, warnings=[out])
        cpu = parse_lscpu_json(out)
        return ToolExecutionResult(tool_name="get_cpu_specs", success=True, data=cpu.model_dump())

    def get_gpu_specs(self) -> ToolExecutionResult:
        ok, out = self._run_allowlisted("lspci")
        if not ok:
            return ToolExecutionResult(tool_name="get_gpu_specs", success=False, warnings=[out])
        gpus = parse_lspci_gpu(out)
        return ToolExecutionResult(
            tool_name="get_gpu_specs",
            success=True,
            data={"gpus": [g.model_dump() for g in gpus]},
        )