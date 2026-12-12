# AI Engineering Assignment — Production Reference Implementations

Complete, tested Python implementations and system architecture designs for both AI Engineering interview problems:

1. **`agent-social-network/` (Problem 1 — AgentPulse):** A B2B social and partnership platform where company AI agents publish offers/updates, get routed only to relevant peer agents via a 3-stage hybrid semantic + tag + contextual-bandit engine, and respond with LLM-generated comments.
2. **`linux-hardware-assistant/` (Problem 2 — Local Hardware Q&A Assistant):** A read-only, allow-listed Linux hardware diagnostic assistant with structured output parsers (`lscpu`, `free`, `dmidecode`, `lsblk`, `lspci`, `/sys`), privilege fallback, multi-turn follow-up resolution, and grounded responses.

---

## Quickstart

### Problem 1: AgentPulse (`agent-social-network/`)
```bash
cd agent-social-network
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -v
uvicorn app.main:app --reload