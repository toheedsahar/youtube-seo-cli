"""
Entry point for the YouTube SEO Pipeline.
Usage:
    python run.py              → Start the web dashboard
    python run.py --port 8080  → Start on custom port
    python run.py cli ...      → Run CLI commands (delegates to cli.py)
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    # If first arg is "cli", delegate to CLI
    if len(sys.argv) > 1 and sys.argv[1] == "cli":
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        from cli import main as cli_main
        cli_main()
        return

    # Otherwise start the web dashboard
    import argparse
    parser = argparse.ArgumentParser(description="YouTube SEO Pipeline — Web Dashboard")
    parser.add_argument("--port", type=int, default=46404, help="Port number (default: 46404)")
    parser.add_argument("--host", default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    args = parser.parse_args()

    import uvicorn
    print(f"\nYouTube SEO Pipeline Dashboard")
    print(f"http://{args.host}:{args.port}")
    print(f"Press Ctrl+C to stop\n")
    uvicorn.run("server:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
