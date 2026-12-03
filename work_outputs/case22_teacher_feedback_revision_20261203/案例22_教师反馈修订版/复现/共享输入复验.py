"""Replay the exact realized graphical Simio inputs in the archived SimPy implementations."""
from pathlib import Path
from collections import Counter,defaultdict
from dataclasses import replace
from itertools import groupby
from statistics import mean,median
from unittest.mock import patch
import csv,gzip,json,sys
import numpy as np
OUT=Path(__file__).resolve().parents[1];ROOT=OUT.parents[1]
PK=next((ROOT/'05_第5次课正式提交').glob('*合并交付*20261120'))
ARCH=ROOT/'03_长期实验与阶段汇总/案例22_完整交付_20261119'
STUDY=ARCH/'04_SimPy研究与复现/outputs/case22-lesson5-20261111'
sys.path[:0]=[str(PK/'模型/SimPy模型/src'),str(ARCH/'05_生产与交付协同优化_20261114/订单实验/deps'),str(STUDY)]
import soft_procedure.model.simulation as short_model
from soft_procedure.model.source import Arrival
from soft_procedure.config import SimulationConfig,ROUTES
import study_model
TRACE=OUT/'核验/共享随机输入与事件';DATA=OUT/'实验数据'
NAMES=['M1-1','M1-2','M2-1','M3-1','M3-2','M4-1','M4-2','M5-1','M5-2']
EVENTS={5:'request',6:'admit',7:'dispatch',8:'start',9:'processed'}
FIELDS=['minute','event','job','operation','station','machine','product','value']
def writecsv(path,rows):
    if not rows:return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def read_native(tag,rep):
    tape={'jobs':[],'life':{str(k):[] for k in range(1,10)},'repair':{str(k):[] for k in range(1,10)}}
    events=[];grants=[]
    with gzip.open(TRACE/f'{tag}_{rep}.csv.gz','rt') as f:
        for r in csv.DictReader(f):
            code,id,p,op,s,k=(int(r[n]) for n in ['code','job','product','operation','station','machine'])
            time=float(r['minute']);a,b,c=(float(r[k]) for k in ['a','b','c'])
            if code==1:
                assert id==len(tape['jobs'])+1
                tape['jobs'].append({'id':id,'batch':int(a),'product':p,'time':b,'pt':[]})
            elif code==2:
                pt=tape['jobs'][id-1]['pt'];assert len(pt)+1==op;pt.append(a)
            elif code in (3,4):tape['life' if code==3 else 'repair'][str(k)].append(a)
            elif code in EVENTS:
                events.append(dict(zip(FIELDS,[time,EVENTS[code],id,op,s,k,p,a if code==7 else 0])))
                if code==6 and s==2:grants.append({'minute':time,'job':id,'product':p,'p1_before':int(a),'p3_before':int(b),'slot_before':int(c)})
    for j in tape['jobs']:assert len(j['pt'])==len(ROUTES['P'+str(j['product'])])
    return tape,events,grants

class Draws:
    def __init__(self,values,name):self.values=iter(values);self.name=name
    def expovariate(self,unused):
        try:return next(self.values)
        except StopIteration:raise ValueError('Shared random-input tape exhausted: '+self.name)

def replay(tag,tape):
    counts={'M1':2,'M2':1,'M3':2,'M4':2 if tag=='C' else 1,'M5':2}
    cfg=SimulationConfig(horizon=2400,failures_enabled=tag!='P12',machine_counts=counts)
    def fixed_rng(seed,kind,name):return Draws(tape['life' if kind=='failure' else 'repair'][str(NAMES.index(name)+1)],kind+name)
    def pt(job):return tape['jobs'][job.job_id-1]['pt'][job.operation_index]
    schedule=[Arrival(group[0]['time'],b,tuple('P'+str(x['product']) for x in group)) for b,g in groupby(tape['jobs'],lambda x:x['batch']) if (group:=list(g))]
    if tag in ('B','C'):
        p=study_model.Plan(admit='q3-4',dispatch='family',extra=(0,0,0,tag=='C',0))
        with patch.object(study_model,'stream',fixed_rng):
            sim=study_model.StudySimulation(p,0,None,cfg,schedule,pt);sim.env.run(until=2400)
        return None,{'done':sim.done,'m2_contested':sim.stations['M2'].contested,'m2_p1':sim.stations['M2'].contested_p1,
                     'counts':{n:st.dispatched for n,st in sim.stations.items()},'wait':{n:st.wait_sum/max(1,st.dispatched) for n,st in sim.stations.items()}}
    with patch.object(short_model,'stream',fixed_rng),patch.object(short_model,'processing_duration',lambda c,s,j:pt(j)):
        sim=short_model.Simulation(cfg,0,schedule);sim.env.run(until=2400)
    events=[]
    def row(t,kind,job,op,station,machine=0,value=0):
        if t is not None:events.append(dict(zip(FIELDS,[t,kind,job.job_id,op,station,machine,int(job.product[1:]),value])))
    for j in sim.jobs:
        route=ROUTES[j.product]
        row(j.arrival_time,'request',j,1,int(route[0][0][1:]))
        for i,o in enumerate(j.operations):
            st=int(o['station'][1:]);mk=NAMES.index(o['machine'])+1 if 'machine' in o else 0
            row(o['queue_entered_at'],'admit',j,i+1,st)
            if o['start'] is not None:row(o['start'],'dispatch',j,i+1,st,mk,o['start']-o['queue_entered_at'])
            row(o['processing_start'],'start',j,i+1,st,mk);row(o['processed_at'],'processed',j,i+1,st,mk)
            if o['processed_at'] is not None and i+1<len(route):row(o['processed_at'],'request',j,i+2,int(route[i+1][0][1:]),mk)
    return events,{'done':[sum(j.product=='P'+str(p) for j in sim.completed) for p in range(1,5)]}

def summarize(events,tag,rep,platform):
    bystage=defaultdict(dict)
    for r in events:bystage[r['event']][(r['job'],r['operation'],r['station'])]=r
    output=[]
    for st in (1,3):
        done=[r for k,r in bystage['dispatch'].items() if k[2]==st]
        cens=[2400-r['minute'] for k,r in bystage['admit'].items() if k[2]==st and k not in bystage['dispatch']]
        waits=[r['value'] for r in done];counts=Counter(r['product'] for r in done)
        output.append({'scenario':tag,'rep':rep,'platform':platform,'station':st,'dispatch_n':len(waits),'mean':mean(waits) if waits else '',
                       'median':median(waits) if waits else '','p90':float(np.quantile(waits,.9)) if waits else '',
                       'zero_wait':sum(abs(x)<1e-8 for x in waits),'censored_n':len(cens),'censored_age_mean':mean(cens) if cens else '',
                       **{'sample_P'+str(p):counts[p] for p in range(1,5)}})
    return output

def compare(a,b):
    def index(events):return {(r['event'],r['job'],r['operation'],r['station']):r for r in events}
    x=index(a);y=index(b);earliest=None;bad=0
    if len(x)!=len(a) or len(y)!=len(b):raise ValueError('Duplicate event for the same physical operation')
    for k in x.keys()|y.keys():
        u=x.get(k);v=y.get(k)
        if u is None or v is None or abs(u['minute']-v['minute'])>1e-6 or (k[0] in ('dispatch','processed','start') and u['machine']!=v['machine']):
            bad+=1;t=min(i['minute'] for i in (u,v) if i is not None)
            if earliest is None or (t,k)<(earliest[0],earliest[1]):earliest=(t,k,u,v)
    return {'native_events':len(x),'replay_events':len(y),'different':bad,'first':earliest}

def main():
    sums=[];diff=[];quota=[];bc={}
    for tag in ['P00','P12','B','C']:
        for rep in range(1,31 if tag in ('P00','P12') else 2):
            tape,native,grants=read_native(tag,rep)
            py,details=replay(tag,tape)
            if rep==1:
                (TRACE/(tag+'_固定输入.json')).write_text(json.dumps(tape,separators=(',',':')),encoding='utf-8')
                if py:writecsv(TRACE/(tag+'_SimPy逐件_第1次.csv'),sorted(py,key=lambda r:r['minute']))
            sums.extend(summarize(native,tag,rep,'Simio图形流程'))
            if py is not None:
                sums.extend(summarize(py,tag,rep,'SimPy共享输入'));diff.append({'scenario':tag,'rep':rep,**compare(native,py)})
            else:
                counts={};waits={}
                for s in range(1,6):
                    times=[e['value'] for e in native if e['event']=='dispatch' and e['station']==s]
                    counts['M'+str(s)]=len(times);waits['M'+str(s)]=mean(times)
                finished=Counter(e['product'] for e in native if e['event']=='processed' and e['operation']==len(ROUTES['P'+str(e['product'])]))
                assert [finished[i] for i in range(1,5)]==details['done'] and counts==details['counts']
                assert all(abs(waits[s]-details['wait'][s])<1e-6 for s in waits)
                last=0;comp=0
                for g in grants:
                    c=g['p1_before']>0 and g['p3_before']>0
                    assert g['slot_before']==last
                    if c:
                        assert g['product']==(1 if last<3 else 3)
                        comp+=1;last=(last+1)%4
                    else:assert g['product']==(1 if g['p1_before'] else 3)
                    quota.append({'scenario':tag,'competition_number':comp,'is_contested':int(c),**g,'slot_after':last})
                wins=sum(g['product']==1 and g['p1_before']>0 and g['p3_before']>0 for g in grants)
                assert comp==details['m2_contested'] and wins==details['m2_p1']
                bc[tag]={**details,'matched_native_done_counts_and_waits':True}
    writecsv(DATA/'共享输入等待分布.csv',sums);writecsv(DATA/'M2准入轮转逐条核对.csv',quota)
    (DATA/'共享输入逐事件差异.json').write_text(json.dumps(diff,ensure_ascii=False,indent=2),encoding='utf-8')
    (DATA/'共享输入长期规则SimPy短窗核查.json').write_text(json.dumps(bc,ensure_ascii=False,indent=2),encoding='utf-8')
    assert len(diff)==60 and all(row['different']==0 for row in diff)
    print('replayed',len(diff),'weekly traces; divergent traces',sum(d['different']>0 for d in diff),'quota grant records',len(quota),flush=True)

if __name__=='__main__':main()

