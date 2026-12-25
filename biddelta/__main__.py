import uvicorn

from .fixtures import ROOT

if __name__ == "__main__":
    if not (ROOT / "dist/index.html").exists():
        raise SystemExit("Missing UI bundle. Run npm run build first.")
    uvicorn.run("biddelta.api:app", host="127.0.0.1", port=8765, proxy_headers=False)
