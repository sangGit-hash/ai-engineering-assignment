from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class MemorySlot(BaseModel):
    locator: str
    size_gb: float
    memory_type: str = "Unknown"
    speed_mts: Optional[int] = None
    populated: bool


class MemoryInfo(BaseModel):
    total_installed_gb: float
    available_gb: float
    max_supported_gb: Optional[float] = None
    total_slots: Optional[int] = None
    populated_slots: Optional[int] = None
    free_slots: Optional[int] = None
    max_per_slot_gb: Optional[float] = None
    slots: List[MemorySlot] = Field(default_factory=list)
    privilege_note: Optional[str] = None


class StorageDevice(BaseModel):
    name: str
    model: str
    size_gb: float
    transport: str
    interface_detail: str
    is_nvme: bool


class CpuInfo(BaseModel):
    model_name: str
    architecture: str
    physical_cores: int
    threads: int
    max_mhz: Optional[float] = None


class GpuInfo(BaseModel):
    pci_slot: str
    vendor: str
    device_name: str
    igpu_or_dgpu: str
    driver: Optional[str] = None


class ToolExecutionResult(BaseModel):
    tool_name: str
    success: bool
    data: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
