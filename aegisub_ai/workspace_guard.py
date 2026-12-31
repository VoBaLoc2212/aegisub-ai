"""Process-scoped local-workspace guard for explicitly strict project runs.

This is a path/environment preflight, not an OS-level sandbox. External
source imports must be authorized and staged separately.
"""
import argparse
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]


def inside(root, path):
    p=Path(path)
    p=(root/p if not p.is_absolute() else p).resolve()
    if not p.is_relative_to(root):
        raise ValueError(f"Path outside local workspace: {p}")
    return p


def environment(root=PROJECT, *, cache=None, cuda=False):
    root=root.resolve()
    exe=inside(root,Path(sys.executable))
    target=inside(root,cache or Path("outputs/workspace-cache"))
    root_temp=inside(root,target/"tmp")
    hf=inside(root,target/"huggingface")
    paths={"TEMP":root_temp,"TMP":root_temp,"TMPDIR":root_temp,
           "PIP_CACHE_DIR":inside(root,target/"pip"),
           "HF_HOME":hf,"HF_HUB_CACHE":inside(root,hf/"hub"),
           "HUGGINGFACE_HUB_CACHE":inside(root,hf/"hub"),
           "TRANSFORMERS_CACHE":inside(root,hf/"transformers"),
           "TORCH_HOME":inside(root,target/"torch"),
           "UV_CACHE_DIR":inside(root,target/"uv"),
           "XDG_CACHE_HOME":inside(root,target/"xdg"),
           "PYTHONPYCACHEPREFIX":inside(root,target/"pycache")}
    for p in set(paths.values()):p.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy()
    env.update({k:str(v) for k,v in paths.items()})
    env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONNOUSERSITE="1",PYTHONUTF8="1")
    # Ignore inherited PYTHONPATH entries from unrelated projects. CUDA is an
    # explicit choice and uses only the already-staged workspace runtime.
    pythonpath=[str(root)]
    if cuda:
        cuda_dir=inside(root,root/".tools/torch-cu128")
        if not (cuda_dir/"torch/__init__.py").is_file():
            raise ValueError("Workspace CUDA runtime is not staged")
        pythonpath.insert(0,str(cuda_dir))
        env["PATH"]=str(cuda_dir/"torch/lib")+os.pathsep+env.get("PATH","")
    env["PYTHONPATH"]=os.pathsep.join(pythonpath)
    return exe,env,paths


def check_arguments(root,args):
    """Catch explicit path escapes; arbitrary Python code is not sandboxed."""
    for raw in args:
        value=raw.split("=",1)[1] if raw.startswith("--") and "=" in raw else raw
        # Ordinary module names/flags and numeric/text arguments are not paths.
        if os.name!="nt" and PureWindowsPath(value).drive:
            raise ValueError("Foreign absolute path is not a workspace input")
        if os.name!="nt" and "\\" in value:
            value=value.replace("\\","/")
        if value.startswith(("../","..\\","/","\\")) or Path(value).drive:
            inside(root,value)
        elif value.startswith(("./",".\\")) or ("/" in value or "\\" in value):
            if "://" in value:
                raise ValueError("External URL is not a workspace input")
            inside(root,value)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe",action="store_true")
    parser.add_argument("--cuda",action="store_true")
    parser.add_argument("args",nargs=argparse.REMAINDER,
                        help="Python arguments after --, e.g. -- -m unittest discover -s tests")
    opts=parser.parse_args()
    exe,env,paths=environment(cuda=opts.cuda)
    if opts.probe:
        print("Interpreter:",exe.relative_to(PROJECT))
        for k,v in paths.items():print(k,v.relative_to(PROJECT))
        print("Hub offline; no remote build. This is not an OS sandbox.")
        return
    args=opts.args[1:] if opts.args and opts.args[0]=="--" else opts.args
    if not args:parser.error("Provide Python arguments after -- or use --probe")
    check_arguments(PROJECT,args)
    raise SystemExit(subprocess.call([str(exe),*args],cwd=PROJECT,env=env))


if __name__=="__main__":
    main()
