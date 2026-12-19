"""Data and experiment contracts for Auto Research, including the model-free benchmark."""
import ast
import math
import random
import hashlib
import inspect
import re
import statistics

from agent_compute import SEEDS
from workspace import field, find, CITE, NUMBERS


def retrieval(seed, data, device, power, width, fraction):
    """Mean reciprocal rank of the paired abstract for partially masked title queries."""
    import math
    import random
    import re
    from collections import Counter
    rng=random.Random(seed)
    def terms(text):
        tokens=re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]",text.lower())
        if width==1:
            return tokens
        return tokens+[" ".join(tokens[i:i+width]) for i in range(len(tokens)-width+1)]
    docs=[x for x in data if x["abstract"]]
    bags=[Counter(terms(x["abstract"])) for x in docs]
    df=Counter(t for bag in bags for t in bag)
    def vector(bag):
        return {t:v*(1+math.log((len(bags)+1)/(df[t]+1)))**power for t,v in bag.items()}
    def norm(v):
        return math.sqrt(sum(z*z for z in v.values())) or 1
    vectors=[vector(b) for b in bags]
    total=0
    for i,doc in enumerate(docs):
        words=doc["title"].split()
        keep=sorted(rng.sample(range(len(words)),max(1,round(len(words)*fraction))))
        q=vector(Counter(terms(" ".join(words[j] for j in keep))))
        scores=[sum(v.get(t,0)*z for t,z in q.items())/(norm(v)*norm(q)) for v in vectors]
        better=sum(s>scores[i] for s in scores)
        tied=sum(s==scores[i] for s in scores)
        total+=sum(1/(1+better+j) for j in range(tied))/tied
    return total/len(docs)


def baseline_code(trials):
    # Try IDF first, then bigrams at the incumbent setting, then refine the weight.
    best=next((t for t in reversed(trials) if t["kept"]),None)
    used=[tuple(t["params"]) for t in trials]
    power,width=best["params"] if best else (0,1)
    choices=[(0,1),(1,1),(power,2),(power+.5,width),(max(0,power-.5),width),
             (1,2),(0,2),(.5,1),(.5,2),(2,1),(2,2)]
    params=next(item for item in choices if item not in used)
    reason=("建立词频余弦相似度基线。" if not best else
            f'当前最佳为 R{best["round"]}，比较 IDF 权重指数 {params[0]}、最长词组 {params[1]} 的效果。')
    code=inspect.getsource(retrieval)+f"\n\ndef evaluate(seed, data, device):\n    return retrieval(seed,data,device,{params[0]},{params[1]},0.65)\n"
    return dict(code=code,reason=reason,params=list(params))


def english_query(topic):
    keys={"长上下文":"long context","大语言模型":"large language models","大模型":"language models",
          "推理":"reasoning","检索":"retrieval","问答":"question answering","分类":"classification",
          "机器学习":"machine learning","文本":"text","多模态":"multimodal","幻觉":"hallucination",
          "提示":"prompting","图像":"image","视觉":"vision","注意力":"attention","记忆":"memory",
          "强化学习":"reinforcement learning","深度学习":"deep learning","量化":"quantization",
          "自然语言处理":"natural language processing","翻译":"translation","分词":"tokenization",
          "时间序列":"time series","预测":"forecasting","推荐系统":"recommender systems"}
    if not re.search("[\u4e00-\u9fff]",topic):
        return topic[:160]
    phrases=[en for k,en in keys.items() if k in topic]
    return (" ".join(phrases[:4]+re.findall("[A-Za-z0-9-]{2,}",topic)[:5]) or topic)[:160]


def public_data(p):
    return [dict(id=x["id"],title=x["title"],abstract=x["quote"]) for x in p["sources"]
            if x["id"] in p["agent"]["selected"]]


def evidence(p):
    return [x|{"abstract":x["abstract"][:700]} for x in public_data(p)]


def method(p):
    a=p["agent"]
    return dict(topic=p["question"],focus=a.get("focus",""),gap=a.get("gap",""),instructions=a["notes"][-5:],idea=find(p["protocols"],a["protocol"])["idea"] if a.get("protocol") else (find(p["ideas"],p["active"]) if p["active"] else {}),
                protocol=(a.get("plan",{})|{"data":a["dataNote"]} if a.get("dataNote") else a.get("plan",{})), data_kind=a["dataKind"],
                # The model sees the schema, never private CSV rows.
                columns=a.get("columns",[]),papers=evidence(p))


def study_program(code, fixed=""):
    """Keep the baseline data split and scorer across rounds. Isolation is the compute layer's job."""
    try:
        tree=ast.parse(code)
    except (SyntaxError,RecursionError) as err:
        raise ValueError("Python 语法错误 · "+str(err)[:150]) from None
    defs={}
    for f in tree.body:
        if (not isinstance(f,ast.FunctionDef) or f.name not in ("evaluate","predict") or f.name in defs
                or f.decorator_list or f.args.defaults or f.args.kwonlyargs or f.args.vararg or f.args.kwarg):
            raise ValueError("只提供 predict 和 evaluate 函数，所有 import 和辅助定义放在函数内。")
        defs[f.name]=ast.get_source_segment(code,f)
    if "predict" not in defs:
        raise ValueError("缺少 predict 函数。")
    if fixed and "evaluate" in defs and defs["evaluate"]!=fixed:
        raise ValueError("评估函数已锁定，请只修改 predict。")
    evaluator=fixed or defs.get("evaluate")
    if not evaluator or not re.search(r"\bpredict\s*\(",evaluator):
        raise ValueError("需要在 evaluate(seed, data, device) 中调用 predict，并独立评分。")
    return defs["predict"]+"\n\n"+evaluator, evaluator


def model_code_spec(a):
    gpu=a["kind"]!="cpu"
    env=("Use PyTorch. Compute the core experiment with real CUDA tensors on device and seed torch."
         if gpu else "Use Python stdlib, optionally numpy or scipy. No torch, parallelism or native extensions.")
    interface=("Return ONLY the new predict function. The evaluate function in incumbent is immutable and will "
               "be appended by the runner. Keep the predict signature identical. " if a.get("evaluator") else
               "Define exactly two top-level functions. predict implements the baseline method. "
               "evaluate(seed, data, device) prepares data and splits, calls predict with inputs (never test labels), "
               "then computes the metric independently. This evaluate function will be frozen. ")
    return (interface+
        "Return JSON strings code (complete runnable Python) and reason (Chinese). "
        "All imports and helpers INSIDE functions. No decorators, default arguments or top-level statements. "
        "evaluate returns ONE finite numeric metric or for batched simulations a list of up to 16 per-draw "
        "scores of equal length per seed, in stable paired order. The runner averages each list. "
        "Called independently for seeds 17,29,53 during selection. Reset RNGs inside evaluate. "
        "Each simulation seed MUST generate new independent data. Never just reshuffle fixed repetitions. "
        "Do not implement a phase schedule inside evaluate. The same evaluator may be reused with fresh seeds. "
        "data is a list of dicts with keys id,title,abstract when data_kind is papers (some abstracts empty), "
        "a list of string-valued dicts with supplied column names if csv, or [] if simulation. "
        "Use ONLY the named data source. Simulations generate observations from seed. No internet, files, "
        "tools, shell or downloads. Never hard-code scores. Use the same dataset, metric, split, seed and "
        "budget each round. Baseline on round 1, then ONE substantive modification to the incumbent informed "
        "by observed scores. Fix reported errors. Keep runtime under "+str(a["timeout"])+" seconds total. "+env)


def summarize(trials):
    return [{k:t[k] for k in ("round","mean","sd","kept","reason")} for t in trials]


def trial_record(a, result):
    vals=result["scores"]
    avg=statistics.fmean(vals)
    best=next((t for t in reversed(a["trials"]) if t["kept"]),None)
    gain=None if not best else (avg-best["mean"])*(1 if a["plan"]["direction"]=="max" else -1)
    return dict(**a["candidate"],**result,round=len(a["trials"])+1,mean=avg,sd=statistics.stdev(vals),
                kept=gain is None or gain>0,gain=gain,seconds=a["timeout"],node=a["compute"],
                sha256=hashlib.sha256(a["candidate"]["code"].encode()).hexdigest())


def benchmark_sections(p):
    a=p["agent"]
    ts=a["trials"]
    best=next(t for t in reversed(ts) if t["kept"])
    first=ts[0]
    n=sum(bool(d["abstract"]) for d in public_data(p))
    names=[x for x in public_data(p) if x["abstract"]][:3]
    corpus=" · ".join(x["title"]+f' [{x["id"]}]' for x in names)
    r=f'R{best["round"]}'
    base=f'{first["mean"]:.5f}'
    value=f'{best["mean"]:.5f}'
    delta=f'{best["mean"]-first["mean"]:+.5f}'
    refs=f'[{a["experiment"]}] [{a["figure"]}]'
    power,width=best["params"]
    return [
      (f'我们用关于「{p["question"]}」的 {n} 篇论文构建匹配任务，测试残缺标题检索原摘要的能力。最佳平均倒数排名为 {value}，结果仅描述该候选集。',
       f'We used {n} papers retrieved for “{a["query"]}” to test whether partial titles retrieve their paired abstracts. The best mean reciprocal rank was {value} on this candidate set.'),
      ('当检索词只保留标题中的部分信息时，高频词可能会给无关论文较高分。我们比较词频和逆文档频率加权对排序的影响。',
       'Frequent words may assign high scores to unrelated papers when a query retains only part of a title. We examine how inverse document frequency weighting affects the ranking.'),
      ('候选文献包括 '+corpus+'。这里将标题与摘要视为配对文本，文献本身的研究结论不作为实验标签。',
       'The candidate papers include '+corpus+'. We paired titles with abstracts without treating the findings of the papers as experimental labels.'),
      (f'每次随机保留约 65% 的标题词，按原顺序组成查询。根据余弦相似度排列全部摘要，用并列位置的平均倒数计分。每轮使用随机种子 17、29、53，共比较 {len(ts)} 组配置。',
       f'We sampled about 65% of title words in their original order and ranked all abstracts by cosine similarity. Ties received the mean reciprocal rank across tied positions. We compared {len(ts)} configurations using seeds 17, 29 and 53.'),
      (f'在该候选集上，词频基线的平均倒数排名为 {base}。{r} 达到 {value}，相对基线变化为 {delta}。该配置的 IDF 指数为 {power}，最长词组为 {width}。{refs}',
       f'In order to quantify retrieval performance, we measured a baseline mean reciprocal rank of {base}. {r} achieved {value}, a change of {delta} from baseline. Its IDF exponent was {power} and the maximum term length was {width}. {refs}'),
      ('是否改进取决于部分标题和原摘要中的词汇重叠。表面的词语匹配不能说明检索系统理解了论文，也无法直接回答该研究方向的领域问题。',
       'Lexical overlap between partial titles and their abstracts affects the comparison. Matching words does not establish semantic understanding or resolve the underlying domain question.'),
      ('配置选择和报告使用相同候选集。随机种子只改变标题采样，不能代表独立语料。下一步可在新文献和人工问题上复验。',
       'Configuration selection and reporting used the same candidates. The seeds varied only the sampled queries. Future work could test independent papers and human queries.')
    ]


def paired_summary(result, direction):
    """Compare frozen methods on aligned draws. Resample pairs, never individual arms."""
    base,selected=([v for batch in arm for v in batch] for arm in result["paired"])
    n=len(base)
    sign=1 if direction=="max" else -1
    diff=[sign*(y-x) for x,y in zip(base,selected)]
    out=dict(n=n,baseline=statistics.fmean(base),selected=statistics.fmean(selected),
             baselineSD=statistics.stdev(base),selectedSD=statistics.stdev(selected),
             meanGain=statistics.fmean(diff),wins=sum(d>0 for d in diff),ties=diff.count(0))
    # Relative gains only have the intended interpretation for a positive baseline.
    if all(v>0 for v in base):
        rel=[100*(d/v) for d,v in zip(diff,base)]
        if all(math.isfinite(x) and abs(x)<1e100 for x in rel):
            out["relative"]=statistics.fmean(rel)
            rng=random.Random(2026)
            means=sorted(statistics.fmean(rng.choices(rel,k=n)) for _ in range(10000))
            def percentile(p):
                x=p*(len(means)-1)
                lo=int(x)
                return means[lo]+(x-lo)*(means[lo+1]-means[lo])
            out["interval"]=[percentile(.025),percentile(.975)]
    return out


def verification_text(a):
    v=a["verification"]
    s=v["summary"]
    n=s["n"]
    r=v["round"]
    metric=a["plan"]["metric"]
    baseline=f'{s["baseline"]:.6g} ± {s["baselineSD"]:.6g}'
    score=f'{s["selected"]:.6g} ± {s["selectedSD"]:.6g}'
    zh=(f'在 {n} 对新模拟观测中，R1 与 R{r} 的 {metric} 均值 ± 样本标准差分别为 '
        f'{baseline} 和 {score}。R{r} 在 {s["wins"]}/{n} 对中优于 R1。')
    en=(f'On {n} fresh simulation pairs, mean {metric} ± sample SD was {baseline} for R1 '
        f'and {score} for R{r}. R{r} improved on R1 in {s["wins"]}/{n} pairs.')
    if "interval" in s:
        lo,hi=s["interval"]
        zh+=f'配对相对改善的均值为 {s["relative"]:.3f}%（95% 自助法区间 {lo:.3f}% 至 {hi:.3f}%）。'
        en+=f' Mean paired relative improvement was {s["relative"]:.3f}% (95% bootstrap interval {lo:.3f}% to {hi:.3f}%).'
    refs=f' [{v["experiment"]}] [{v["figure"]}]'
    return dict(zh=zh+refs,en=en+refs)


# Give each section a distinct job so the same abstract does not reappear in the introduction or discussion.
SECTION_FOCUS = {
    "P1": "Give the question, design, main outcome and scope in up to 160 English words. "
          "Include the main numerical finding. Also supply a concise English title in field titleEn. "
          "Do not add a separate simulation prefix.",
    "P2": "Motivate the question, explain the mechanism and state the testable prediction. "
          "Leave the literature survey, sample counts, protocol details and scores to later sections.",
    "P3": "Compare the supplied studies by scope and methods. Cite their supplied abstract IDs in brackets, "
          "e.g. [S1]. Identify the distinction relevant to our question. Do not recap our protocol or "
          "assert a gap in all prior research based on these abstracts.",
    "P4": "Describe the executed methods, comparison arms, splits, stopping rules and statistical analysis. "
          "If a fresh confirmation was run, separate selection from confirmation. Use up to 450 English words.",
    "P5": "The application supplies exact measurements and references. Provide only a short qualitative "
          "interpretation without digits, references or IDs.",
    "P6": "Interpret the pattern, consider an alternative explanation, and evaluate the hypothesis against "
          "its decision rule. Distinguish evidence from conjecture. Avoid recapping methods or listing scores.",
    "P7": "Explain the main limitations and propose a concrete next study. Clearly mark unrun controls as "
          "future work. Avoid repeating the discussion or the abstract."
}


def draft_context(p):
    a=p["agent"]
    v=a.get("verification")
    verified={} if not v else dict(round=v["round"],**v["summary"],outer_seeds=v["seeds"],
                  experiment=v["experiment"],figure=v["figure"],device=v["device"],
                  bootstrap="10000 paired draws, RNG 2026, percentile 95% CI of mean paired relative improvement (%)" if "interval" in v["summary"] else None)
    return method(p)|dict(results=summarize(a["trials"]),seeds=SEEDS,experiment=a["experiment"],
                          selected=a["best"],confirmation=verified,selection_sd="sample SD of the three group means",
                          draws_per_seed=len(a["trials"][0].get("observations",[[None]])[0]),
                          figure=a["figure"],terms=p["terms"],input_rows=len(a["data"]), synthetic=a["dataKind"]=="simulation" or a["synthetic"])


def results_block(a):
    label=f'R{a["best"]}'
    values=[f'R{t["round"]} ({t["mean"]:.6g} ± {t["sd"]:.6g})' for t in a["trials"]]
    refs=f'[{a["experiment"]}] [{a["figure"]}]'
    metric=a["plan"]["metric"]
    order="最低" if a["plan"]["direction"]=="min" else "最高"
    target="lowest" if a["plan"]["direction"]=="min" else "highest"
    block=dict(
        zh=f'按 3 个开发种子的组均值计算，各轮 {metric} 均值 ± 样本标准差为{"、".join(values)}。{label} 的均值{order}，入选最终方案。{refs}',
        en=f'Across 3 development seed groups, mean {metric} ± sample SD by round was {", ".join(values)}. '
           f'We selected {label} for its {target} mean {metric}. {refs}')

    if a.get("verification"):
        extra=verification_text(a)
        return {k:block[k]+"\n\n"+extra[k] for k in block}
    return block


def validate_text(p, item, original=None):
    a=p["agent"]
    valid={x["id"] for x in public_data(p) if x["abstract"]}|{a["experiment"],a["figure"]}
    if a.get("verification"):
        valid.update(a["verification"][k] for k in ("experiment","figure"))
    texts={k:field(item,k,28000) for k in ("zh","en")}
    for k,v in texts.items():
        if set(CITE.findall(v))-valid:
            raise ValueError("生成的章节使用了未选文献或不存在的引用")
        if original and (sorted(CITE.findall(v))!=sorted(CITE.findall(original[k])) or
                         sorted(NUMBERS.findall(CITE.sub("",v)))!=sorted(NUMBERS.findall(CITE.sub("",original[k])))):
            raise ValueError("精修改变了数字或引用，保留原文")
    if sorted(CITE.findall(texts["zh"]))!=sorted(CITE.findall(texts["en"])):
        raise ValueError("两种语言的引文不一致")
    return texts
