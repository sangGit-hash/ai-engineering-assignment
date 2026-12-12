import argparse
from src.assistant import HardwareAssistant


def main():
    parser = argparse.ArgumentParser(description="Local Linux Hardware Q&A Assistant")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use realistic live laptop telemetry fixtures (for Windows/CI testing)",
    )
    args = parser.parse_args()

    assistant = HardwareAssistant(demo_mode=args.demo)
    print("Linux Hardware Q&A Assistant (read-only mode). Type 'exit' to quit.\n")
    while True:
        try:
            user_in = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_in:
            continue
        if user_in.lower() in {"exit", "quit"}:
            break
        print(f"Assistant> {assistant.ask(user_in)}\n")


if __name__ == "__main__":
    main()