"""Reproduce archived production seeds, retaining product-level stock and censored observations."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from time import perf_counter
import csv, gc, json, math, sys

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[1]
PACKAGE = next((ROOT / '05_第5次课正式提交').glob('*合并交付*20261120'))
ARCH = ROOT / '03_长期实验与阶段汇总/案例22_完整交付_20261119'
STUDY = ARCH / '04_SimPy研究与复现/outputs/case22-lesson5-20261111'
sys.path[:0] = [str(PACKAGE / '模型/SimPy模型/src'), str(ARCH / '05_生产与交付协同优化_20261114/订单实验/deps'), str(STUDY)]
import simpy
import study_model as sm

DEST = OUT / '实验数据/SimPy长期逐次'
PLANS = {'A': sm.Plan(), 'B': sm.Plan(admit='q3-4', dispatch='family'),
         'C': sm.Plan(admit='q3-4', dispatch='family', extra=(0, 0, 0, 1, 0))}
def run_seed(seed):
    with (PACKAGE/'长期实验数据/长期720条生产轨迹指标.csv').open(encoding='utf-8-sig') as f:
        archived = {r['plan']:r for r in csv.DictReader(f) if int(r['seed']) == seed}
    for label, plan in PLANS.items():
        path = DEST/f'{label}_{seed}.json'
        if path.is_file() and json.loads(path.read_text())['archive_check']: continue
        started = perf_counter()
        cfg = replace(sm.BASE_CONFIG,horizon=sm.HORIZON,machine_counts=dict(zip(sm.STATIONS,[n+x for n,x in zip(sm.BASE_COUNTS,plan.extra)])))
        line = sm.StudySimulation(plan,seed,None,cfg,None,sm.samples_for(sm.HORIZON,seed))
        for month in range(1,sm.MONTHS+1):
            end = month*sm.MONTH
            line.env.run(until=end)
            last = line.snapshot(end)
        cens = {name:{'n':len(st.waiting),'sum_min':sum(end-j.queue_entered_at for j in st.waiting)}
                for name,st in line.stations.items()}
        # Count physical outside stock separately from the conservation-based archived snapshot.
        from collections import Counter
        external = Counter(e[4] for st in line.stations.values() for e in st.raw)
        assert [external[p] for p in sm.PRODUCTS] == last['external']
        ref = archived[plan.key]
        assert last['done'] == [int(ref['done_P'+str(p)]) for p in range(1,5)]
        assert sum(last['external']) == int(ref['external']) and sum(last['wip']) == int(ref['wip'])
        assert math.isclose(sm.hours_active(last)*100,float(ref['cost']),abs_tol=.00001)
        assert sm.HORIZON == 1200000 and simpy.__version__ == '4.1.2'
        payload = {'platform':'SimPy '+simpy.__version__,'seed':seed,'scenario':label,'plan':plan.key,
                   'archive_check':True,'duration_seconds':perf_counter()-started,'end':last,'censored':cens}
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
        tmp.replace(path)
        del line
        gc.collect()
    sm.samples_for.cache_clear()
    sm.schedule_for.cache_clear()
    return seed

if __name__ == '__main__':
    DEST.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for finished in as_completed([pool.submit(run_seed,s) for s in range(72,102)]):
            print('Checked A/B/C',finished.result(),flush=True)
