"""
run.py – convenience entry point
  python run.py              → start the API server
  python run.py index <url>  → index a GitHub repo from the CLI
"""
import sys
from pathlib import Path

# Ensure backend package is importable
sys.path.insert(0, str(Path(__file__).parent))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "index":
        # CLI quick-index: python run.py index <github_url> [index_id]
        from agents.repo_agent import build_index
        url = sys.argv[2]
        idx = sys.argv[3] if len(sys.argv) > 3 else url.rstrip("/").split("/")[-1]
        meta = build_index(url, idx)
        print(f"Done! index_id={meta.index_id}  chunks={meta.total_chunks}")
    else:
        import uvicorn
        uvicorn.run(
            "api.main:app",
            host="0.0.0.0",
            port=8000,
            reload=True,
        )


if __name__ == "__main__":
    main()
