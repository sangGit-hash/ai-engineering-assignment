import re
import json
from typing import List, Optional
from src.schemas import MemoryInfo, MemorySlot, StorageDevice, CpuInfo, GpuInfo


def parse_lscpu_json(raw_json: str) -> CpuInfo:
    payload = json.loads(raw_json)
    fields = {item["field"].rstrip(":"): item["data"] for item in payload.get("lscpu", [])}

    threads = int(fields.get("CPU(s)", 1))
    threads_per_core = int(fields.get("Thread(s) per core", 1))
    sockets = int(fields.get("Socket(s)", 1))
    cores_per_socket = int(fields.get("Core(s) per socket", threads // max(threads_per_core, 1)))
    physical_cores = cores_per_socket * sockets

    max_mhz = None
    if "CPU max MHz" in fields:
        try:
            max_mhz = float(fields["CPU max MHz"])
        except ValueError:
            pass

    return CpuInfo(
        model_name=fields.get("Model name", "Unknown CPU"),
        architecture=fields.get("Architecture", "unknown"),
        physical_cores=physical_cores,
        threads=threads,
        max_mhz=max_mhz,
    )


def parse_free_meminfo(free_output: str, dmi_output: Optional[str] = None) -> MemoryInfo:
    total_gb = 0.0
    avail_gb = 0.0
    for line in free_output.splitlines():
        if line.startswith("Mem:"):
            parts = line.split()
            total_gb = round(int(parts[1]) / (1024 ** 3), 2)
            avail_gb = round(int(parts[-1]) / (1024 ** 3), 2)

    if not dmi_output:
        return MemoryInfo(
            total_installed_gb=total_gb,
            available_gb=avail_gb,
            privilege_note="dmidecode requires root/polkit; slot count and max board capacity unavailable without elevated privileges.",
        )

    max_cap_gb = None
    max_cap_match = re.search(r"Maximum Capacity:\s*(\d+)\s*GB", dmi_output)
    if max_cap_match:
        max_cap_gb = float(max_cap_match.group(1))

    slots: List[MemorySlot] = []
    blocks = dmi_output.split("Memory Device")[1:]
    for blk in blocks:
        loc_m = re.search(r"Locator:\s*(.+)", blk)
        size_m = re.search(r"Size:\s*(\d+)\s*GB", blk)
        type_m = re.search(r"Type:\s*([A-Z0-9]+)", blk)
        spd_m = re.search(r"Speed:\s*(\d+)\s*MT/s", blk)
        locator = loc_m.group(1).strip() if loc_m else "UNKNOWN"
        size = float(size_m.group(1)) if size_m else 0.0
        slots.append(
            MemorySlot(
                locator=locator,
                size_gb=size,
                memory_type=type_m.group(1).strip() if type_m else "Unknown",
                speed_mts=int(spd_m.group(1)) if spd_m else None,
                populated=size > 0,
            )
        )

    total_slots = len(slots) if slots else None
    populated_slots = sum(1 for s in slots if s.populated) if slots else None
    free_slots = (total_slots - populated_slots) if total_slots is not None else None
    max_per_slot = (max_cap_gb / total_slots) if (max_cap_gb and total_slots) else None

    return MemoryInfo(
        total_installed_gb=total_gb,
        available_gb=avail_gb,
        max_supported_gb=max_cap_gb,
        total_slots=total_slots,
        populated_slots=populated_slots,
        free_slots=free_slots,
        max_per_slot_gb=max_per_slot,
        slots=slots,
    )


def parse_lsblk_json(raw_json: str, lspci_output: str = "") -> List[StorageDevice]:
    payload = json.loads(raw_json)
    devices: List[StorageDevice] = []
    pcie_detail = "No PCIe link detail"
    for line in lspci_output.splitlines():
        if "Non-Volatile Memory" in line or "NVMe" in line:
            pcie_detail = line.strip()
            break

    for dev in payload.get("blockdevices", []):
        if dev.get("type") != "disk":
            continue
        trans = (dev.get("tran") or "unknown").lower()
        name = dev.get("name", "")
        is_nvme = trans == "nvme" or name.startswith("nvme")
        size_bytes = int(dev.get("size", 0))
        size_gb = round(size_bytes / (1000 ** 3), 1)
        devices.append(
            StorageDevice(
                name=name,
                model=(dev.get("model") or "Unknown Drive").strip(),
                size_gb=size_gb,
                transport="nvme" if is_nvme else trans,
                interface_detail=pcie_detail if is_nvme else f"transport={trans}",
                is_nvme=is_nvme,
            )
        )
    return devices


def parse_lspci_gpu(raw_lspci: str) -> List[GpuInfo]:
    gpus: List[GpuInfo] = []
    current_slot = None
    current_desc = None
    current_driver = None

    for line in raw_lspci.splitlines():
        if not line.startswith(("\t", " ")):
            if current_slot and current_desc:
                gpus.append(_build_gpu(current_slot, current_desc, current_driver))
            current_slot, current_desc, current_driver = None, None, None
            m = re.match(r"^([A-Za-z0-9_:.]+)\s+(VGA compatible controller|3D controller|Display controller):\s*(.+)$", line)
            if m:
                current_slot = m.group(1)
                current_desc = m.group(3).strip()
        elif current_slot and "Kernel driver in use:" in line:
            current_driver = line.split(":", 1)[1].strip()

    if current_slot and current_desc:
        gpus.append(_build_gpu(current_slot, current_desc, current_driver))
    return gpus


def _build_gpu(slot: str, desc: str, driver: Optional[str]) -> GpuInfo:
    lower = desc.lower()
    vendor = "NVIDIA" if "nvidia" in lower else ("AMD" if "amd" in lower or "radeon" in lower else ("Intel" if "intel" in lower else "Unknown"))
    kind = "Discrete GPU" if vendor == "NVIDIA" or "radeon rx" in lower else "Integrated GPU"
    return GpuInfo(pci_slot=slot, vendor=vendor, device_name=desc, igpu_or_dgpu=kind, driver=driver)