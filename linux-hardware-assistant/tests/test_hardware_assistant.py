from src.assistant import HardwareAssistant
from src.parsers import parse_free_meminfo
from src.tools import SafeHardwareInspector


def test_ram_upgrade_capacity_and_gpu_followup():
    bot = HardwareAssistant(demo_mode=True)
    ram_ans = bot.ask("Can I add more RAM, and how much?")
    assert "16 GB installed in 1 of 2 slots" in ram_ans
    assert "64 GB" in ram_ans
    assert "32 GB" in ram_ans

    gpu_ans = bot.ask("and what about the GPU?")
    assert "RTX 4060" in gpu_ans
    assert "Radeon 780M" in gpu_ans


def test_nvme_storage_detection():
    bot = HardwareAssistant(demo_mode=True)
    ans = bot.ask("Is my SSD NVMe?")
    assert "Yes, it is an NVMe SSD" in ans
    assert "SAMSUNG" in ans


def test_unprivileged_dmidecode_fallback_avoids_hallucination():
    free_out = "Mem:     17179869184  51539607552  8656976384   367001600  3368550400  115964116992\n"
    info = parse_free_meminfo(free_out, dmi_output=None)
    assert info.total_installed_gb == 16.0
    assert info.free_slots is None
    assert "dmidecode requires root" in info.privilege_note


def test_allowlist_blocks_arbitrary_commands():
    inspector = SafeHardwareInspector(demo_mode=False)
    ok, msg = inspector._run_allowlisted("rm -rf /")
    assert ok is False
    assert "Security policy blocked" in msg