import os
from typing import Optional, List, Dict, Any
from src.tools import SafeHardwareInspector

# Tool schema for Ollama / OpenAI-compatible local function calling
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_memory_specs",
            "description": "Inspect installed RAM, DIMM slots in use/free, and maximum motherboard RAM capacity.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_storage_specs",
            "description": "Inspect block devices, SSD models, capacity, and NVMe vs SATA transport.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cpu_specs",
            "description": "Inspect CPU model, architecture, physical cores, threads, and boost clock.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_gpu_specs",
            "description": "Inspect integrated and discrete GPUs and active kernel drivers.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


class HardwareAssistant:
    def __init__(self, demo_mode: bool = False):
        self.inspector = SafeHardwareInspector(demo_mode=demo_mode)
        self.base_url = os.getenv("LOCAL_LLM_URL", "http://localhost:11434/v1")
        self.api_key = os.getenv("LOCAL_LLM_KEY", "ollama")
        self.model = os.getenv("LOCAL_LLM_MODEL", "llama3.1")
        self.history: List[Dict[str, Any]] = []
        self.last_topic: Optional[str] = None

    def _execute_tool(self, name: str) -> dict:
        dispatch = {
            "get_memory_specs": self.inspector.get_memory_specs,
            "get_storage_specs": self.inspector.get_storage_specs,
            "get_cpu_specs": self.inspector.get_cpu_specs,
            "get_gpu_specs": self.inspector.get_gpu_specs,
        }
        fn = dispatch.get(name)
        if not fn:
            return {"success": False, "error": f"Unknown tool: {name}"}
        return fn().model_dump()

    def _select_tools_for_query(self, query: str) -> List[str]:
        q = query.lower()
        tools: List[str] = []
        if any(w in q for w in ["ram", "memory", "slot", "dimm", "upgrade", "max capacity"]):
            tools.append("get_memory_specs")
            self.last_topic = "memory"
        if any(w in q for w in ["ssd", "nvme", "storage", "disk", "drive", "sata"]):
            tools.append("get_storage_specs")
            self.last_topic = "storage"
        if any(w in q for w in ["cpu", "processor", "core", "thread", "ryzen", "intel"]):
            tools.append("get_cpu_specs")
            self.last_topic = "cpu"
        if any(w in q for w in ["gpu", "graphics", "nvidia", "radeon", "vga", "driver"]):
            tools.append("get_gpu_specs")
            self.last_topic = "gpu"

        if not tools and self.last_topic == "memory" and any(w in q for w in ["speed", "ddr", "slot"]):
            tools.append("get_memory_specs")
        return tools

    def _format_grounded_answer(self, query: str, tool_results: Dict[str, dict]) -> str:
        if not tool_results:
            return (
                "I don't have a verified hardware tool for that question, so I won't guess. "
                "Ask me about RAM/slots, SSD/NVMe, CPU cores/clocks, or GPU models/drivers."
            )

        parts: List[str] = []
        if "get_memory_specs" in tool_results:
            res = tool_results["get_memory_specs"]
            if not res.get("success"):
                parts.append(f"I could not read memory telemetry: {res.get('warnings')}")
            else:
                d = res["data"]
                total = d["total_installed_gb"]
                pop = d.get("populated_slots")
                tot_slots = d.get("total_slots")
                max_cap = d.get("max_supported_gb")
                max_slot = d.get("max_per_slot_gb")
                if pop is not None and tot_slots is not None and max_cap is not None:
                    parts.append(
                        f"You have {total:.0f} GB installed in {pop} of {tot_slots} slots. "
                        f"The board supports up to {max_cap:.0f} GB, so you can add a stick of up to {max_slot:.0f} GB."
                    )
                else:
                    parts.append(
                        f"You have {total:.1f} GB of RAM installed ({d['available_gb']:.1f} GB available). "
                        "I do not know the free slot count or max board capacity because dmidecode requires root privileges."
                    )

        if "get_storage_specs" in tool_results:
            res = tool_results["get_storage_specs"]
            disks = res.get("data", {}).get("disks", [])
            if not disks:
                parts.append("I don't know what storage devices are installed; lsblk returned no disks.")
            for dk in disks:
                status = "Yes, it is an NVMe SSD" if dk["is_nvme"] else f"No, it uses {dk['transport']}"
                parts.append(f"{status}: {dk['model']} (/dev/{dk['name']}, {dk['size_gb']} GB, {dk['interface_detail']}).")

        if "get_cpu_specs" in tool_results:
            d = tool_results["get_cpu_specs"]["data"]
            parts.append(
                f"CPU: {d['model_name']} ({d['architecture']}) with {d['physical_cores']} physical cores / {d['threads']} threads."
            )

        if "get_gpu_specs" in tool_results:
            gpus = tool_results["get_gpu_specs"].get("data", {}).get("gpus", [])
            if not gpus:
                parts.append("I don't know the GPU details; lspci did not report a display controller.")
            else:
                gpu_strs = [
                    f"{g['igpu_or_dgpu']}: {g['device_name']} (driver: {g.get('driver') or 'unknown'})"
                    for g in gpus
                ]
                parts.append("Detected GPU(s): " + "; ".join(gpu_strs) + ".")

        return " ".join(parts)

    def ask(self, query: str) -> str:
        self.history.append({"role": "user", "content": query})
        tool_names = self._select_tools_for_query(query)
        tool_results = {tname: self._execute_tool(tname) for tname in tool_names}
        answer = self._format_grounded_answer(query, tool_results)
        self.history.append({"role": "assistant", "content": answer})
        return answer