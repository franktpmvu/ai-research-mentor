# -*- coding: utf-8 -*-
"""正式評估（R07 步驟 5）：用候選池裡記錄的排名＋qrels 標註算分數，不需要重跑 encoder 或 Ollama。

候選池（build_pool.py）記下每個組合（任務 × 問句版本 × encoder）各自的前 depth 段，而候選池的每一段都標過，
所以 @depth 以內的指標可以直接算。

  python eval/score_pool.py                              用 eval/qrels.jsonl
  python eval/score_pool.py --qrels eval/qrels_strict.jsonl --tag strict   換一份標註（穩健性檢查）

指標（k = 候選池深度，預設 5）：
- 段落層級：nDCG@k（分級：增益 2^rel−1，理想排序取自這題已標註的全部相關段落）、P@k（rel≥1 的比例）、
  MRR@k（第一個 rel≥1 的名次倒數）、Success@k（前 k 有沒有 rel≥1）。
- 文件層級（只有任務 A）：把段落排名依序換成文件（去重），文件相關＝它有 rel≥1 的段落；算 Success@k、MRR@k。
- 任務 A 的「相關」看全部文件；任務 B 只看 context_doc_id 那篇裡的段落。
- 沒有任何相關段落的題目不列入平均，另外列出（answerable=false 的候選）。
"""
import os
import sys
import json
import math
import datetime
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv):
    qf = argv[argv.index('--qrels') + 1] if '--qrels' in argv else os.path.join(ROOT, 'eval', 'qrels.jsonl')
    tag = argv[argv.index('--tag') + 1] if '--tag' in argv else 'main'
    qs = {json.loads(l)['id']: json.loads(l) for l in open(os.path.join(ROOT, 'eval', 'questions.jsonl'), encoding='utf-8')}
    pool = [json.loads(l) for l in open(os.path.join(ROOT, 'eval', 'pool.jsonl'), encoding='utf-8') if l.strip()]
    rel = {(r['id'], r['para_id']): int(r['rel'])
           for r in map(json.loads, filter(str.strip, open(qf, encoding='utf-8')))}
    doc_of = {p['para_id']: p['doc_id'] for p in pool}

    # 每個組合、每題的排名：runs[(task, variant, enc)][qid] = [(rank, para_id)]
    runs = collections.defaultdict(lambda: collections.defaultdict(list))
    k = 0
    for p in pool:
        for t in p['found_by']:
            cfg, r = t.rsplit('@', 1)
            task, variant, enc = cfg.split('/', 2)
            runs[(task, variant, enc)][p['id']].append((int(r), p['para_id']))
            k = max(k, int(r))

    # 每題的相關段落（任務 A：全部；任務 B：只在 context 那篇）
    judged = collections.defaultdict(dict)
    for (qid, pid), v in rel.items():
        judged[qid][pid] = v
    def relevant(qid, task):
        ctx = qs[qid].get('context_doc_id')
        return {pid: v for pid, v in judged[qid].items() if v > 0 and (task == 'A' or doc_of.get(pid) == ctx)}

    def dcg(gains):
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(gains))

    rows, unans = [], {}
    for (task, variant, enc), per_q in sorted(runs.items()):
        m = collections.defaultdict(list)
        for qid in qs:
            if task == 'B' and not qs[qid].get('context_doc_id'):
                continue
            R = relevant(qid, task)
            if not R:
                unans.setdefault(task, set()).add(qid); continue
            ranked = [pid for _, pid in sorted(per_q.get(qid, []))][:k]
            g = [rel.get((qid, pid), 0) for pid in ranked]
            ideal = sorted(R.values(), reverse=True)[:k]
            m['nDCG'].append(dcg(g) / dcg(ideal))
            m['P'].append(sum(x > 0 for x in g) / k)
            first = next((i + 1 for i, x in enumerate(g) if x > 0), None)
            m['MRR'].append(1 / first if first else 0)
            m['Succ'].append(1 if first else 0)
            if task == 'A':
                rel_docs = {doc_of[pid] for pid in R}
                docs = list(dict.fromkeys(doc_of[pid] for pid in ranked))
                fd = next((i + 1 for i, d in enumerate(docs) if d in rel_docs), None)
                m['docSucc'].append(1 if fd else 0)
                m['docMRR'].append(1 / fd if fd else 0)
        n = len(m['nDCG'])
        rows.append((task, variant, enc, n, {x: sum(v) / len(v) for x, v in m.items() if v}))

    out = os.path.join(ROOT, 'eval', 'results', f'{datetime.date.today():%y%m%d}_pool_{tag}.md')
    v = json.load(open(os.path.join(ROOT, 'data', 'derived', 'index_version.json')))
    by = collections.Counter(r.get('by') for r in map(json.loads, filter(str.strip, open(qf, encoding='utf-8'))))
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'# 正式評估（候選池＋標註，{tag}）｜{datetime.datetime.now():%Y-%m-%d %H:%M}\n\n'
                f'- index_version {v["version"]}｜pipeline {v.get("pipeline")}\n'
                f'- 標註：{os.path.relpath(qf, ROOT)}（{dict(by)}）｜候選池深度 k={k}\n'
                f'- 沒有相關段落、不列入平均的題目：任務 A {len(unans.get("A", []))} 題、任務 B {len(unans.get("B", []))} 題\n\n')
        for task in ('A', 'B'):
            title = '任務 A：跨文件（找哪篇／哪段）' if task == 'A' else '任務 B：文件內（已知論文，找哪段）'
            f.write(f'## {title}\n\n')
            cols = ['nDCG', 'P', 'MRR', 'Succ'] + (['docSucc', 'docMRR'] if task == 'A' else [])
            f.write('| 問句 | encoder | 題數 | ' + ' | '.join(f'{c}@{k}' for c in cols) + ' |\n')
            f.write('|---|---|---|' + '---|' * len(cols) + '\n')
            for t, var, enc, n, m in rows:
                if t == task:
                    f.write(f'| {var} | {enc} | {n} | ' + ' | '.join(f'{m.get(c, 0):.3f}' for c in cols) + ' |\n')
            f.write('\n')
        f.write('## 沒有相關段落的題目\n')
        for task, ids in sorted(unans.items()):
            f.write(f'- 任務 {task}：{" ".join(sorted(ids))}\n')
    print(open(out, encoding='utf-8').read())
    print('→', os.path.relpath(out, ROOT))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main(sys.argv[1:])
