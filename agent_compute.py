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
CHECK_SEEDS = tuple(range(100,110))
CODEX = "codex-cli"
MARK = "TRYCE_RESULT="


class Cancelled(Exception):
    pass


class TrialError(ValueError):
    pass


class KaggleFailure(ValueError):
    pass


class KaggleBusy(KaggleFailure):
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
        # Kaggle can otherwise prefix JSON/CSV with a version update message on stdout.
        flags = ["-W"] if argv[0] == "kaggle" else []
        with subprocess.Popen([shutil.which(argv[0]) or argv[0], *flags, *argv[1:]], stdin=inp, stdout=out, stderr=err, cwd=cwd,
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
            if proc.returncode and argv[:2] == ["kaggle", "benchmarks"]:
                err.seek(0)
                msg = err.read(4096)+raw[:4096]
                # Never propagate URLs, identifiers or authentication diagnostics.
                if re.search(rb"\b403\b", msg) and re.search(rb"reserv(?:e|ation)|pending budget", msg, re.I):
                    return proc.returncode, "HTTP 403 reservation"
                return proc.returncode, "benchmark CLI error"
            if proc.returncode and argv[:2]==["kaggle","kernels"]:
                err.seek(0)
                # Only share an HTTP category. Diagnostics may contain signed URLs.
                msg=err.read(4096)+raw[:4096]
                if re.search(rb"\b404 (?:Client Error|Not Found)",msg,re.I):
                    return proc.returncode,"HTTP 404"
                if b"Permission 'kernels.get' was denied" in msg:
                    return proc.returncode,"kernel not visible"
                busy=re.search(rb"maximum batch gpu session count of \d+ reached",msg,re.I)
                if busy:
                    return proc.returncode,"Kernel push error: "+busy.group().decode()
                if argv[2]=="push":
                    category=re.search(rb"\b(4\d\d|5\d\d) (?:Client|Server) Error",msg)
                    return proc.returncode,("HTTP "+category.group(1).decode() if category else "CLI error")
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


def program(code, data, gpu=False, kaggle=False, *, compare=None):
    """Run one method, or a frozen pair on new simulation seeds, inside the guest."""
    head = "import json as _j, math as _m, time as _time\n"
    if gpu:
        head += ("import os as _os, sys as _sys\n_sys.stderr = _sys.stdout\n"
                 "_os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')\nimport torch as _torch\n"
                 "if not _torch.cuda.is_available(): raise RuntimeError('CUDA unavailable')\n"
                 "_gpu = _torch.cuda.get_device_name(0)\n_torch.cuda.reset_peak_memory_stats()\n")
    else:
        head += "_gpu = 'WASI CPU'\n"
    seeds = CHECK_SEEDS if compare is not None else SEEDS
    device = "cuda" if gpu else "cpu"
    body = head + "_raw_data = "+repr(json.dumps(data,ensure_ascii=True))+"\n"
    body += f"_seeds = {seeds!r}\n_device = {device!r}\n"
    body += """
def _run_group(fn):
    groups = []
    for _seed in _seeds:
        _v = fn(_seed, _j.loads(_raw_data), _device)
        _vs = _v if isinstance(_v, (list,tuple)) else [_v]
        if not 1 <= len(_vs) <= 16 or any(isinstance(_x,bool) for _x in _vs):
            raise ValueError('Return one score or up to 16 replicate scores per seed')
        _row = [float(_x) for _x in _vs]
        if not all(_m.isfinite(_x) for _x in _row):
            raise ValueError('Nonfinite score')
        if groups and len(_row) != len(groups[0]):
            raise ValueError('Inconsistent number of replicates')
        groups.append(_row)
    return groups
_start = _time.perf_counter()
"""
    body += code + "\n_first = _run_group(evaluate)\n"
    if compare is not None:
        body += compare + "\n_second = _run_group(evaluate)\n"
        body += "_result = dict(paired=[_first,_second], seeds=_seeds)\n"
    else:
        body += "_result = dict(scores=[_m.fsum(_g)/len(_g) for _g in _first], observations=_first)\n"
    if gpu:
        body += ("_torch.cuda.synchronize()\nif not _torch.cuda.max_memory_allocated(): raise RuntimeError('No CUDA tensors allocated')\n"
                 "_result.update(torchVersion=str(_torch.__version__),cudaVersion=str(_torch.version.cuda),"
                 "peakBytes=_torch.cuda.max_memory_allocated())\n")
    body += ("_result.update(device=_gpu,computeSeconds=_time.perf_counter()-_start)\n"
             "_answer = _j.dumps(_result,allow_nan=False)\n")
    if kaggle:
        body += "open('/kaggle/working/tryce-result.json','w').write(_answer)\n"
    return body+"print('TRYCE_RESULT='+_answer)\n"


def finite(n):
    return type(n) in (float,int) and abs(n)<=1e15


def groups(x,count):
    if (not isinstance(x,list) or len(x)!=count or
            any(not isinstance(row,list) or not 1<=len(row)<=16 or not all(map(finite,row)) for row in x)
            or len({len(row) for row in x})!=1):
        raise TrialError("重复观测缺失、无效或数量不一致。")
    return x


def validate(result):
    if not isinstance(result,dict):
        raise TrialError("实验未返回结果对象")
    out=dict(device=str(result.get("device",""))[:120])
    for k in ("torchVersion","cudaVersion"):
        if k in result:
            out[k]=str(result[k])[:45]
    for k in ("peakBytes","computeSeconds"):
        if finite(result.get(k)) and result[k]>=0:
            out[k]=result[k]
    if "paired" in result:
        pair=result["paired"]
        if result.get("seeds")!=list(CHECK_SEEDS) or not isinstance(pair,list) or len(pair)!=2:
            raise TrialError("复验种子或配对数据无效。")
        left,right=(groups(x,len(CHECK_SEEDS)) for x in pair)
        if len(left[0])!=len(right[0]):
            raise TrialError("复验缺少配对观测。")
        return out|dict(paired=pair,seeds=list(CHECK_SEEDS))
    scores = result.get("scores")
    if not isinstance(scores,list) or len(scores)!=len(SEEDS) or not all(map(finite,scores)):
        raise TrialError("需要每个种子返回一个有限的数值")
    if "observations" in result:
        obs=groups(result["observations"],len(SEEDS))
        if any(not math.isclose(math.fsum(row)/len(row),v,abs_tol=1e-12) for row,v in zip(obs,scores)):
            raise TrialError("分数与逐次观测均值不一致。")
        out["observations"]=obs
    return out|dict(scores=scores)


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


def verify_missing(ident,event,previous=None):
    """Require an absent session AND an authenticated, owner-scoped listing."""
    status,reply=command(["kaggle","kernels","status",ident],event,45)
    hidden=reply=="kernel not visible"
    owner=ident.split("/")[0]+"/"
    if not status or not (reply=="HTTP 404" or (hidden and previous and previous.startswith(owner))):
        raise ValueError("无法确认原任务未创建。请先恢复查询。")
    for order in ("dateRun","dateCreated") if hidden else ("dateRun",):
        status,listing=command(["kaggle","kernels","list","--mine","--sort-by",order,"--page-size","50","--format","csv"],event,45)
        refs={s.split(",",1)[0] for s in listing.splitlines() if s.startswith(owner)}
        if status or "ref,title," not in listing or not refs or ident in refs or (hidden and previous not in refs):
            raise ValueError("无法从登录账号核实任务缺失。未重新提交。")


def check_push(status,out,ident):
    # Kaggle CLI may exit zero even when the service explicitly rejects a push.
    if re.search(r"(?im)^kernel push error:",out):
        if re.search(r"maximum batch gpu session count of \d+ reached",out,re.I):
            raise KaggleBusy("Kaggle GPU 并发已满。")
        if re.search(r"concurrent|active|running|sessions|simultaneous|too many",out,re.I):
            raise KaggleFailure("Kaggle 拒绝提交，当前可用并发槽位不足。保留代码，空出槽位后可重试。")
        if re.search(r"quota|exhausted|gpu hours",out,re.I):
            raise KaggleFailure("Kaggle 拒绝提交，请核对 GPU 额度。")
        detail=re.search(r"(?im)^kernel push error:\s*([^\r\n]+)",out)
        reason=detail.group(1)[:220] if detail else ""
        if re.search(r"(?i)@|://|token|secret|password|authorization|api.key|[A-Za-z0-9_/-]{32,}",reason):
            reason=""
        raise KaggleFailure("Kaggle 拒绝创建任务。"+(reason or "请检查账号与资源限制。"))
    if status and out=="HTTP 429":
        raise ValueError("Kaggle 暂时限制请求（HTTP 429）。已停止提交，请等待限流解除并核实原任务。")
    if status or "successfully pushed" not in out.lower() or ident not in out:
        category="（"+out+"）" if re.fullmatch(r"HTTP \d{3}|CLI error",out) else ""
        raise ValueError("提交状态不确定"+category+"。请在 Kaggle 核对，恢复只查询原任务。")


def sessions_busy(owner,event):
    """Conservative, read-only preflight after a confirmed GPU session-limit rejection."""
    status,listing=command(["kaggle","kernels","list","--mine","--sort-by","dateRun","--page-size","6","--format","csv"],event,45)
    if status or "ref,title," not in listing:
        return True
    active=0
    for line in listing.splitlines():
        ref=line.split(",",1)[0]
        if not ref.startswith(owner+"/") or not re.fullmatch(r"[\w-]+/[\w.-]+",ref):
            continue
        status,out=command(["kaggle","kernels","status",ref],event,45)
        if status:
            return True
        if re.search(r"\b(queued|starting|running|pending)\b",out,re.I):
            active+=1
            if active>=2:
                return True
    return False


def kaggle(profile, source, event, seconds, remote, checkpoint, *, package=None):
    """Only a confirmed capacity rejection permits a new automatic submission."""
    pending=remote if remote and remote.get("state")=="capacity" else None
    if pending and pending["hash"]!=hashlib.sha256(source.encode()).hexdigest():
        raise ValueError("待提交的程序已改变，未执行。")
    began=pending["since"] if pending else time.time()
    attempt=pending["attempt"] if pending else 0
    while True:
        if pending:
            if time.time()-began>=3600 or attempt>=20:
                raise KaggleFailure("并发名额等待超时，未启动 GPU。可在资源空闲时重试。")
            if event.wait(max(0,pending["retryAfter"]-time.time())):
                raise Cancelled()
            if sessions_busy(profile["owner"],event):
                pending=pending|dict(retryAfter=time.time()+240,checking=True)
                checkpoint(pending)
                continue
            remote=None
        try:
            return _kaggle_once(profile,source,event,seconds,remote,checkpoint,package=package)
        except KaggleBusy:
            attempt+=1
            delay=min(120*attempt,480)
            pending=dict(state="capacity",since=began,attempt=attempt,retryAfter=time.time()+delay,
                         hash=hashlib.sha256(source.encode()).hexdigest())
            checkpoint(pending)


def _kaggle_once(profile,source,event,seconds,remote,checkpoint, *, package=None):
    """An uncertain push is recovered by its unique slug without resubmitting."""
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
            if package is not None:
                meta.update(enable_internet=package["internet"], dataset_sources=package["datasets"])
            (folder/"kernel-metadata.json").write_text(json.dumps(meta),encoding="utf-8")
            (folder/"trial.py").write_text(source,encoding="utf-8")
            remote={"id":ident,"hash":digest,"time":time.time(),"state":"submitting"}
            checkpoint(remote)
            status,out=command(["kaggle","kernels","push","-p",tmp,"--timeout",str(seconds),
                              "--accelerator","NvidiaTeslaT4"],event,90)
            check_push(status,out,ident)
            remote=remote|dict(state="submitted")
            checkpoint(remote)
    # Kaggle queue and startup time are separate from the GPU execution limit.
    end=time.monotonic()+seconds+3600
    failures=0
    while time.monotonic()<end:
        try:
            status,out=command(["kaggle","kernels","status",ident],event,50)
        except TimeoutError:
            status,out=1,""
        if status:
            failures+=1
            if failures>=3:
                raise ValueError("未查询到 Kaggle 任务，请核对登录和任务状态。恢复时只查询原任务。")
        else:
            failures=0
            match=re.search(r'(?:has status "?|\bKernelWorkerStatus\.)(?:KernelWorkerStatus\.)?([A-Za-z_]+)',out,re.I)
            state=match.group(1).lower() if match else out.strip().lower()
            if state in ("complete","completed"):
                break
            if state in ("failed","error","canceled","cancelled","timed_out","timeout"):
                raise KaggleFailure("Kaggle 任务执行失败。已暂停自动提交，请核对日志与额度后再继续。")
            if state in ("queued","running","starting") and remote.get("state")!=state:
                remote=remote|dict(state=state,changed=time.time())
                checkpoint(remote)
        if event.wait(15):
            raise Cancelled()
    else:
        raise ValueError("等待远程结果超时，可继续查询。")
    with tempfile.TemporaryDirectory(prefix="tryce-fetch-") as tmp:
        status,_=command(["kaggle","kernels","output",ident,"-p",tmp,"--file-pattern",
                          r"^tryce-result\.json$","--quiet"],event,90)
        f=Path(tmp)/"tryce-result.json"
        if package is not None:
            if status or not f.is_file() or f.is_symlink() or f.stat().st_size > 32*1024**2:
                raise ValueError("Missing or oversized harness output")
            return f.read_bytes()
        if status or not f.is_file() or f.stat().st_size>16384:
            raise ValueError("未取回受支持的 Kaggle 输出，请核对任务。")
        return validate(json.loads(f.read_text("utf-8")))


def score_in_wasi(source, event, seconds=60):
    """Run a locked scoring module without host filesystem, subprocess or network access."""
    if (RUNTIME/"wasi_python").exists() and str(RUNTIME) not in sys.path:
        sys.path.insert(0, str(RUNTIME))
    from wasi_python import run
    result = run(["-c", source], cancel=event, deadline_s=seconds, memory_bytes=512*1024**2,
                 output_bytes=4*1024**2, output_keep="tail", root=False)
    if event.is_set() or result.trapped or result.exit_code:
        raise TrialError("WASI scorer failed")
    return result.stdout
