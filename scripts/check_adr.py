"""PR guard for model-loop architecture decisions and private artifacts."""
import argparse
from pathlib import Path
import subprocess


def verify(paths):
    forbidden=[]
    for name in paths:
        p=Path(name)
        if p.parts and p.parts[0] in {"outputs","models","dataset",".ai-bridge",".venv",".tools"}:
            if p.name != ".gitkeep": forbidden.append(name)
        elif p.suffix.lower() in {".pt",".pth",".ckpt",".safetensors",".wav",".mp3",".flac",".mp4",".mov",".mkv",".zip",".ass"}:
            forbidden.append(name)
    if forbidden:
        raise ValueError("Private or generated artifacts in PR: "+", ".join(forbidden))
    architecture=any(n.startswith("aegisub_ai/lyrics/v4_") for n in paths)
    adrs=[n for n in paths if n.startswith("docs/adr/") and n.endswith(".md") and Path(n).is_file()]
    if architecture and not adrs:
        raise ValueError("V4 architecture changes require a changed ADR under docs/adr/")
    for n in adrs:
        s=Path(n).read_text(encoding="utf-8-sig")
        if not all(x in s for x in ("## Context","## Decision","## Consequences")):
            raise ValueError("ADR missing Context, Decision or Consequences: "+n)
    print("ADR/privacy check passed:",len(paths),"changed paths,",len(adrs),"ADRs")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",required=True)
    p.add_argument("--head",default="HEAD")
    a=p.parse_args()
    names=subprocess.run(["git","diff","--name-only",a.base,a.head,"--"],check=True,capture_output=True,text=True).stdout.splitlines()
    verify(names)


if __name__=="__main__":
    main()
