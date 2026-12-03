"""Replay one complete 20,000-hour Simio experiment input on the archived SimPy production line."""
from 长期SimPy期末复跑 import OUT, sm
from unittest.mock import patch
from dataclasses import replace
from pathlib import Path
import json,math,struct
from soft_procedure.model.source import Arrival

MASK=(1<<64)-1
def mix(x):
    x=(x+0x9e3779b97f4a7c15)&MASK
    x=((x^(x>>30))*0xbf58476d1ce4e5b9)&MASK
    x=((x^(x>>27))*0x94d049bb133111eb)&MASK
    return x^(x>>31)
def unit(x):return ((x>>12)+.5)/4503599627370496
def fixed_processing(key,job):
    op=job.operation_index
    x=mix(key^((job.job_id<<4)|op))
    avg=sm.ROUTES[job.product][op][1]
    while True:
        value=avg*(1+.1*math.sqrt(-2*math.log(unit(x)))*math.cos(2*math.pi*unit(mix(x))))
        if value>0:return value
        x=mix(mix(x))
def arrivals(path):
    buf=path.read_bytes();i=0;b=0;ps=('','P1','P2','P3','P4')
    while i<len(buf):
        time,n=struct.unpack_from('<dB',buf,i);i+=9
        products=tuple(ps[p] for p in buf[i:i+n]);i+=n;b+=1
        assert len(products)==n
        yield Arrival(time,b,products)
class Draws:
    def __init__(self,values):self.values=iter(values)
    def expovariate(self,_):return next(self.values)
def main():
    folder=OUT/'核验/长期B共享输入'
    draws=json.loads((folder/'B1_draws.json').read_text())
    native=json.loads(next((OUT/'实验数据/Simio长期逐次').glob('*_B_QuotaFamily_1.json')).read_text())
    assert draws['ptKey']==native['processing_key'] and native['metrics']['Arrived']==draws['arrivals']
    key=int(draws['ptKey'],16)
    names=['M1-1','M1-2','M2-1','M3-1','M3-2','M4-1','M4-2','M5-1','M5-2']
    def rng(seed,kind,name):return Draws(draws['life' if kind=='failure' else 'repair'][str(names.index(name)+1)])
    cfg=replace(sm.BASE_CONFIG,horizon=1200000)
    with patch.object(sm,'stream',rng):
        line=sm.StudySimulation(sm.Plan(admit='q3-4',dispatch='family'),0,None,cfg,arrivals(folder/'B1_arrivals.bin'),lambda job:fixed_processing(key,job))
        line.env.run(until=1200000)
        e=line.snapshot(1200000)
    measures={**{'ArrivedP'+str(i):n for i,n in enumerate(e['arrived'],1)},**{'P'+str(i):n for i,n in enumerate(e['done'],1)},
              **{'ExternalP'+str(i):n for i,n in enumerate(e['external'],1)},**{'WipP'+str(i):n for i,n in enumerate(e['wip'],1)},
              'Wip':sum(e['wip']),'External':sum(e['external']),'Done':sum(e['done']),'ActiveHours':sm.hours_active(e),
              'Competitions':e['m2']['contested'],'WinsP1':e['m2']['contested_p1']}
    for idx,p in enumerate((1,3)):
        measures.update({f'PendingP{p}':e['m2']['waiting'][idx],f'M2AdmittedP{p}':e['m2']['admitted'][idx]})
    for i in range(1,6):
        s=e['stations'][f'M{i}'];tot=s['states']
        measures.update({f'M{i}Blocked':100*tot.get('blocked',0)/(s['n']*1200000),f'M{i}Active':100*(tot.get('setup',0)+tot.get('processing',0))/(s['n']*1200000),
                         f'DispatchN{i}':s['dispatches'],f'WaitM{i}':s['wait']/s['dispatches'],
                         f'CensoredN{i}':len(line.stations[f'M{i}'].waiting)})
    exam=[{'measure':k,'Simio':native['metrics'][k],'SimPy':v,'difference':v-native['metrics'][k],
           'within':math.isclose(v,native['metrics'][k],rel_tol=0,abs_tol=1e-5)} for k,v in measures.items()]
    result={'scenario':'B','Simio_replication':1,'hours':20000,'input_batches':draws['batches'],'arrival_count':draws['arrivals'],
            'measure_count':len(exam),'mismatches':sum(not x['within'] for x in exam),'absolute_tolerance':1e-5,'measures':exam}
    (OUT/'实验数据/长期B共享输入端点核验.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('long shared-input B, measures:',len(exam),'mismatches:',result['mismatches'],flush=True)
if __name__=='__main__':main()
