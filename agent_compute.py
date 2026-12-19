"""Bounded execution for Auto Research. Never evaluate generated Python in the server."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / ".tryce-runtime"
SEEDS = (17, 29, 53)
CODEX = "codex-cli"
MARK = "TRYCE_RESULT="


class Cancelled(Exception):
    pass


class TrialError(ValueError):
    pass


class KaggleFailure(ValueError):
    pass


def executors():
    cpu = (RUNTIME/"wasi_python"/"__init__.py").is_file() or bool(importlib.util.find_spec("wasi_python"))
    profiles = {"cpu": dict(name="本机 CPU · WebAssembly", kind="cpu", ready=cpu)}
    file = ROOT / "local-compute.json"
    if not file.is_file():
        return profiles
    for x in json.loads(file.read_text("utf-8-sig")):
        key, kind = x.get("id",""), x.get("kind","")
        if key in profiles or not re.fullmatch("[a-zA-Z0-9_-]{1,40}", key):
            raise ValueError("local-compute.json 节点 ID 无效或重复")
        if kind in ("cuda","ssh"):
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/:\-]{0,179}",x.get("image","")):
                raise ValueError("请提供已安装的 Docker 镜像名")
            if kind=="ssh" and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}",x.get("host","")):
                raise ValueError("请使用 SSH 配置中的主机别名")
            ready = bool(shutil.which("ssh" if kind=="ssh" else "docker"))
        elif kind=="kaggle":
            if not re.fullmatch("[a-zA-Z0-9_]{2,50}",x.get("owner","")):
                raise ValueError("Kaggle 用户名无效")
            ready = bool(shutil.which("kaggle"))
        else:
            raise ValueError("不支持的计算节点")
        profiles[key] = {**x, "ready":ready, "name":str(x.get("name",key))[:80]}
    return profiles


def options(profiles):
    return [dict(id=k, name=v["name"], kind=v["kind"], ready=v["ready"]) for k,v in profiles.items()]


def command(argv, event, seconds, stdin=b"", cwd=None, max_output=131072):
    """Wait without holding any DB locks. Never echo credentials or command diagnostics."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as inp:
        inp.write(stdin)
        inp.seek(0)
        if event.is_set():
            raise Cancelled()
        with subprocess.Popen([shutil.which(argv[0]) or argv[0], *argv[1:]], stdin=inp, stdout=out, stderr=err, cwd=cwd,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
            until = time.monotonic()+seconds
            try:
                while proc.poll() is None:
                    if event.wait(.2):
                        raise Cancelled()
                    if time.monotonic()>=until:
                        raise TimeoutError()
                    if out.tell() > max_output or err.tell()>4_000_000:
                        raise ValueError("子进程输出超过上限")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            out.seek(0)
            raw=out.read(max_output+1)
            if len(raw)>max_output:
                raise ValueError("输出超过上限")
            return proc.returncode,raw.decode("utf-8","replace")


def codex(instruction, data, event):
    # Separate temporary working directory, no project config, tools or workspace secrets.
    with tempfile.TemporaryDirectory(prefix="tryce-inference-") as folder:
        argv = ["codex","exec","--ephemeral","--ignore-user-config","--no-subagents",
                "--disable","shell_tool","--disable","apps","--disable","plugins","-c",'web_search="disabled"',
                "--sandbox","read-only","--skip-git-repo-check","--color","never","-"]
        output=Path(folder)/"reply.json"
        argv[-1:]=["--output-last-message",str(output),"-"]
        prompt = instruction+"\nDo not use any tools. Respond with only one JSON object.\nINPUT DATA\n"+json.dumps(data,ensure_ascii=False)
        status,text = command(argv,event,240,prompt.encode(),folder)
        if status:
            raise ValueError("Codex 请求失败。请检查 CLI 版本、登录状态及可用额度。")
        if output.is_file() and output.stat().st_size<=131072:
            text=output.read_text("utf-8")
        return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$","",text.strip(),flags=re.I))


def program(code, data, gpu=False, kaggle=False):
    """Produce a self-contained artifact. Only run inside the selected guest."""
    head = "import json as _j, math as _m\n"
    if gpu:
        head += ("import sys as _sys\n_sys.stderr = _sys.stdout\nimport torch as _torch\n"
                 "if not _torch.cuda.is_available(): raise RuntimeError('CUDA unavailable')\n"
                 "_gpu = _torch.cuda.get_device_name(0)\n_torch.cuda.reset_peak_memory_stats()\n")
    else:
        head += "_gpu = 'WASI CPU'\n"
    device = "cuda" if gpu else "cpu"
    return head + "_raw_data = "+repr(json.dumps(data,ensure_ascii=True))+"\n" + code + "\n" + (
        f"_scores = [float(evaluate(_s, _j.loads(_raw_data), {device!r})) for _s in {SEEDS!r}]\n"
        "if not all(_m.isfinite(_v) for _v in _scores): raise ValueError('Nonfinite score')\n"
        + ("_torch.cuda.synchronize()\nif not _torch.cuda.max_memory_allocated(): raise RuntimeError('No CUDA tensors allocated')\n" if gpu else "")
        + "_answer = _j.dumps(dict(device=_gpu,scores=_scores))\n"
        + ("open('/kaggle/working/tryce-result.json','w').write(_answer)\n" if kaggle else "")
        + "print('TRYCE_RESULT='+_answer)\n")


def validate(result):
    scores = result.get("scores") if isinstance(result,dict) else None
    if (not isinstance(scores,list) or len(scores)!=len(SEEDS)
            or not all(type(n) in (float,int) and abs(n)<=1e15 for n in scores)):
        raise TrialError("需要每个种子返回一个有限的数值")
    return dict(scores=scores, device=str(result.get("device",""))[:120])


def parse_output(out):
    try:
        return validate(json.loads(out.strip().splitlines()[-1].removeprefix(MARK)))
    except (IndexError,ValueError,TypeError):
        raise TrialError("未生成有效的实验指标") from None


def wasi(source, event, seconds):
    if (RUNTIME/"wasi_python").exists() and str(RUNTIME) not in sys.path:
        sys.path.insert(0,str(RUNTIME))
    from wasi_python import run
    result=run(["-c",source],cancel=event,deadline_s=seconds,memory_bytes=1024**3,
               output_bytes=65536,output_keep="tail",root=False)
    if event.is_set():
        raise Cancelled()
    if result.trapped:
        raise TrialError("沙箱中止 · "+str(result.trapped)[:90])
    if result.exit_code:
        raise TrialError(result.stderr.decode("utf-8","replace")[-650:] or "Python 执行失败")
    return parse_output(result.stdout.decode("utf-8","replace"))


def docker_args(profile, name, seconds, remove=False):
    cmd=[]
    if profile["kind"]=="ssh":
        cmd=["ssh","-T","-oBatchMode=yes","-oStrictHostKeyChecking=yes","-oConnectTimeout=15",
             "-oClearAllForwardings=yes","-oForwardAgent=no",profile["host"]]
    if remove:
        return cmd+["docker","rm","-f",name]
    return cmd+["docker","run","--rm","--name",name,"--pull=never","--network=none",
                "--read-only","--user=65534:65534","--cap-drop=ALL","--security-opt=no-new-privileges",
                "--pids-limit=128","--memory=4g","--cpus=2","--tmpfs","/tmp:rw,nosuid,size=512m",
                "--env","HOME=/tmp","--gpus=all","--log-driver=none","-i","--entrypoint","timeout",
                profile["image"],"-k","5",str(seconds),"python","-I","-"]


def container(profile, source, event, seconds):
    import threading
    name="tryce-"+uuid.uuid4().hex
    try:
        status,out=command(docker_args(profile,name,seconds),event,seconds+35,source.encode())
        if status:
            if status in (125,126,127,255) or "CUDA unavailable" in out or "No module named 'torch'" in out:
                raise ValueError(f"GPU 节点不可用（退出码 {status}）。请检查连接、镜像、PyTorch 和 CUDA。")
            raise TrialError(f"容器失败（退出码 {status}）。"+out[-450:])
        return parse_output(out)
    finally:
        if event.is_set() or sys.exc_info()[0] is TimeoutError:
            try:
                command(docker_args(profile,name,seconds,True),threading.Event(),20)
            except (TimeoutError,OSError):
                pass


def kaggle(profile, source, event, seconds, remote, checkpoint):
    """At most one push per attempt. An uncertain push is recovered by its unique slug."""
    owner=profile["owner"]
    digest=hashlib.sha256(source.encode()).hexdigest()
    if remote:
        if remote["hash"]!=digest or not remote["id"].startswith(owner+"/"):
            raise ValueError("待回收的远程任务与当前方案不同，请先核对远端状态。")
        ident=remote["id"]
    else:
        status,out=command(["kaggle","quota","--format","json"],event,45)
        try:
            remaining=next(x["remaining"] for x in json.loads(out) if x["resource"]=="GPU")
            hours=float(remaining.removesuffix("h"))
            if status or not math.isfinite(hours) or hours*3600<seconds:
                raise ValueError()
        except (KeyError,StopIteration,TypeError,ValueError,AttributeError):
            raise ValueError("Kaggle GPU 额度查询失败或剩余额度不足，未提交。") from None
        slug="tryce-"+uuid.uuid4().hex[:16]
        ident=owner+"/"+slug
        with tempfile.TemporaryDirectory(prefix="tryce-kaggle-") as tmp:
            folder=Path(tmp)
            meta=dict(id=ident,title=slug,code_file="trial.py",language="python",kernel_type="script",
                      is_private=True,enable_gpu=True,enable_internet=False,dataset_sources=[],
                      kernel_sources=[],competition_sources=[])
            (folder/"kernel-metadata.json").write_text(json.dumps(meta),encoding="utf-8")
            (folder/"trial.py").write_text(source,encoding="utf-8")
            checkpoint({"id":ident,"hash":digest,"time":time.time()})
            status,_=command(["kaggle","kernels","push","-p",tmp,"--timeout",str(seconds),
                              "--accelerator","NvidiaTeslaT4"],event,90)
            if status:
                raise ValueError("提交状态不确定。请在 Kaggle 核对，恢复只查询原任务。")
    end=time.monotonic()+seconds+600
    while time.monotonic()<end:
        status,out=command(["kaggle","kernels","status",ident],event,50)
        if status:
            raise ValueError("未查询到 Kaggle 任务，请核对登录和任务状态。")
        if re.search(r"\b(?:complete|completed)\b",out,re.I):
            break
        if re.search(r"\b(?:failed|error|canceled|cancelled)\b",out,re.I):
            raise KaggleFailure("Kaggle 任务执行失败。已暂停自动提交，请核对日志与额度后再继续。")
        if event.wait(15):
            raise Cancelled()
    else:
        raise ValueError("等待远程结果超时，可继续查询。")
    with tempfile.TemporaryDirectory(prefix="tryce-fetch-") as tmp:
        status,_=command(["kaggle","kernels","output",ident,"-p",tmp,"--file-pattern",
                          r"^tryce-result\.json$","--quiet"],event,90)
        f=Path(tmp)/"tryce-result.json"
        if status or not f.is_file() or f.stat().st_size>4096:
            raise ValueError("未取回受支持的 Kaggle 输出，请核对任务。")
        return validate(json.loads(f.read_text("utf-8")))
