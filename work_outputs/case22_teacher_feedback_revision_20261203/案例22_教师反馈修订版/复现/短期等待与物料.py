"""Independently recount the short-window samples, product balance and admission sequence."""
from 共享输入复验 import *
import math
def csvrows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def avg(rows,k):
    vals=[float(r[k]) for r in rows if r[k]!='']
    return mean(vals) if vals else ''
def main():
    archive={platform:{(r['scenario'][:3],int(r['replication'])):r for r in csvrows(PK/f'双模型对照/{platform}/逐重复对照指标.csv')}
             for platform in ('Simio','SimPy')}
    original=json.loads((DATA/'原生随机逐件核验_原始响应.json').read_text(encoding='utf-8-sig'))['replications']
    lookup={(r['scenario'],r['replication'],r['response']):r['value'] for r in original if r['available']}
    formal={int(r['重复']):r for r in csvrows(PK/'实验数据/逐重复核心指标.csv') if r['方案']=='P00_Base'}
    sums=csvrows(DATA/'共享输入等待分布.csv')
    material=[];records=[]
    for tag in ('P00','P12','B','C'):
        for rep in range(1,31 if tag in ('P00','P12') else 2):
            tape,ev,_=read_native(tag,rep)
            arrived=Counter(j['product'] for j in tape['jobs'])
            first=Counter(j['product'] for j in ev if j['event']=='admit' and j['operation']==1)
            done=Counter(j['product'] for j in ev if j['event']=='processed' and j['operation']==len(ROUTES['P'+str(j['product'])]))
            for p in range(1,5):
                a,d=arrived[p],done[p];e=a-first[p];w=first[p]-d
                for field,val in [('ArrivedP',a),('DoneP',d),('ExternalP',e),('WipP',w)]:
                    assert lookup[tag,rep,field+str(p)]==val
                assert a==d+e+w
                material.append({'场景':tag,'重复':rep,'品种':'P'+str(p),'累计到达':a,'完工':d,'期末线外':e,'期末在制':w,'平衡差':0})
            if tag=='P00' and rep<=10:
                for field,v in [('Arrived',sum(arrived.values())),('Completed',sum(done.values())),('External',sum(arrived.values())-sum(first.values())),('Wip',sum(first.values())-sum(done.values()))]:
                    assert float(formal[rep][field])==v
            if tag in ('P00','P12'):
                st=1 if tag=='P00' else 3
                key=f'T_QueueWait_{st}_Min_Mean'
                native=float(lookup[tag,rep,key])
                legacy=float(archive['Simio'][tag,rep][key])
                assert abs(native-legacy)<1e-7
                seed=int(archive['SimPy'][tag,rep]['seed'])
                cfg=SimulationConfig(horizon=2400,failures_enabled=tag!='P12')
                sim=short_model.Simulation(cfg,seed);sim.env.run(until=2400)
                py=[]
                for j in sim.jobs:
                    for i,op in enumerate(j.operations):
                        base={'job':j.job_id,'operation':i+1,'station':int(op['station'][1:]),'product':int(j.product[1:])}
                        py.append({**base,'event':'admit','minute':op['queue_entered_at']})
                        if op['start'] is not None:
                            py.append({**base,'event':'dispatch','minute':op['start'],'value':op['start']-op['queue_entered_at']})
                rows=summarize(py,tag,rep,'SimPy原独立种子')
                independent=next(r['mean'] for r in rows if r['station']==st)
                assert abs(float(archive['SimPy'][tag,rep][key])-independent)<1e-7
                sums+=rows
                records.append({'场景':tag,'工位':st,'重复':rep,'SimPy独立种子':seed,'Simio原归档':legacy,'Simio本次图形重跑':native,'SimPy原归档':float(archive['SimPy'][tag,rep][key]),'SimPy独立种子重跑':independent})
    writecsv(DATA/'一周分品种物料核对.csv',material)
    writecsv(DATA/'一周原独立样本恢复核对.csv',records)
    summary=[]
    for tag,st in [('P00',1),('P12',3)]:
        for name in ('Simio图形流程','SimPy原独立种子','SimPy共享输入'):
            rows=[r for r in sums if r['scenario']==tag and int(r['station'])==st and r['platform']==name]
            summary.append({'场景':tag,'工位':st,'样本':name,'重复数':len(rows),
                            **{k:avg(rows,k) for k in ('dispatch_n','mean','median','p90','zero_wait','censored_n','censored_age_mean','sample_P1','sample_P2','sample_P3','sample_P4')}})
    writecsv(DATA/'一周等待样本构成与分位数.csv',summary)
    writecsv(DATA/'一周等待各次分布.csv',sums)
    grants=[r for r in csvrows(DATA/'M2准入轮转逐条核对.csv') if r['scenario']=='B']
    contested=[i for i,r in enumerate(grants) if r['is_contested']=='1']
    choices=[grants[i:j+1] for i,j in zip(contested,contested[3:]) if grants[i]['slot_before']=='0' and j-i>3]
    selected=min(choices,key=len)
    assert [r['product'] for r in selected if r['is_contested']=='1']==['1','1','1','3']
    _,ev,_=read_native('B',1)
    dispatch={r['job']:r for r in ev if r['station']==2 and r['event']=='dispatch'}
    for r in selected:
        hit=dispatch.get(int(r['job']))
        r['派工机床']=NAMES[hit['machine']-1] if hit else '期末未派工'
        r['派工分钟']=hit['minute'] if hit else ''
    writecsv(DATA/'M2四次竞争示例.csv',selected)
    print('material rows',len(material),'historical waiting means verified',len(records),'worked example',len(selected))
if __name__=='__main__':main()
