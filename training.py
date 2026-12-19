"""Offline text classification trials using train-only character n-grams."""
import math
from collections import Counter

from analysis_tools import table

SAMPLE = """id,split,text,label
1,train,退货申请,退货
2,train,我要退货,退货
3,train,怎么退货退款,退货
4,train,我要查物流,物流
5,train,物流到哪里了,物流
6,train,物流查询,物流
7,dev,退货流程,退货
8,dev,查一下物流,物流
9,dev,退货怎么申请,退货
10,dev,物流还没到,物流
11,test,物流进度,物流
12,test,可以退货吗,退货
13,test,包裹在哪,物流
14,test,我要退款,退货"""


def train(raw, budget):
    header, rows = table(raw)
    if header != ["id", "split", "text", "label"] or type(budget) is not int or budget not in (3, 6, 9):
        raise ValueError("训练需要 id,split,text,label 四列，预算为 3、6 或 9。")
    parts = {k: [] for k in ("train", "dev", "test")}
    ids, texts = set(), set()
    for ident, split, text, label in rows:
        text = " ".join(text.casefold().split())
        if split not in parts or len(label) > 80 or len(ident) > 100:
            raise ValueError("检查 split、标签长度（80 字以内）和 ID（100 字以内）。")
        if ident in ids or text in texts:
            raise ValueError("请先去重，ID 和规范化文本都需要唯一。")
        ids.add(ident)
        texts.add(text)
        parts[split].append((ident, text, label))
    if not all(parts.values()) or sum(map(len, texts)) > 160000:
        raise ValueError("请分别提供 train、dev、test，文本合计最多 16 万字符。")
    counts = Counter(label for _, _, label in parts["train"])
    labels = sorted(counts)
    if not 2 <= len(labels) <= 12 or any(y not in counts for _, _, _, y in rows):
        raise ValueError("支持 2 到 12 个类别，训练集需包含全部类别。")
    majority = max(labels, key=counts.get)
    size = len(parts["train"])

    def classify(n, alpha):
        def tokens(s):
            return (s[i:i+n] for i in range(len(s)-n+1))
        freq = {y: Counter() for y in labels}
        for _, text, y in parts["train"]:
            freq[y].update(tokens(text))
        vocab = set().union(*freq.values())
        den = {y: sum(freq[y].values()) + alpha * len(vocab) for y in labels}
        prior = {y: math.log(counts[y] / size) for y in labels}

        def predict(text):
            scores = prior.copy()
            for token, weight in Counter(tokens(text)).items():
                if token in vocab:
                    for y in labels:
                        scores[y] += weight * math.log((freq[y][token] + alpha) / den[y])
            return max(labels, key=scores.get)
        return predict

    dev = parts["dev"]
    test = parts["test"]
    def accuracy(fn, rows):
        return 100 * sum(fn(text) == y for _, text, y in rows) / len(rows)

    def baseline(_):
        return majority

    best = baseline
    score = accuracy(best, dev)
    winner = "majority"
    trials = [dict(config=winner, accuracy=score, decision="基线")]
    for i in range(budget):
        n, alpha = 1 + i % 3, (1, 0.1, 10)[i // 3]
        predict = classify(n, alpha)
        value = accuracy(predict, dev)
        key = f"{n}g/{alpha}"
        keep = value > score
        if keep:
            best, score, winner = predict, value, key
        trials.append(dict(config=key, accuracy=value, decision="保留" if keep else "舍弃"))
    holdout = dict(winner=winner, majority=majority, baseline=accuracy(baseline, test),
                   selected=accuracy(best, test), train_n=size, dev_n=len(dev), test_n=len(test))
    predictions = [dict(id=ident, actual=y, predicted=best(text)) for ident, text, y in test]
    return dict(axis="字符 n-gram / α", series=["开发集准确率"], rows=len(rows),
                points=[dict(x=t["config"], cells=[dict(n=len(dev), mean=t["accuracy"], sd=None)]) for t in trials],
                trials=trials, holdout=holdout, predictions=predictions, budget=budget)
