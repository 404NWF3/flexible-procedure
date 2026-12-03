"""Rerun all 25 submitted one-week scenarios on the revised native graph and tally endpoint stock by product."""
from 原生模型 import *
from collections import defaultdict
def main():
    d=json.loads((PACKAGE/'实验数据/实验设计.json').read_text(encoding='utf-8-sig'))
    name='Case22_WeeklyBalance_2400'
    d['experiment_name']=name;d.pop('model_properties',None)
    fields={'EndMin':'EndMin','Completed':'Completed','External':'External','Arrived':'Arrived','Wip':'Wip'}
    for i in range(1,5):
        fields.update({f'ArrivedP{i}':f'TypeArrivals[{i}]',f'DoneP{i}':f'Done[{i}]',f'ExternalP{i}':f'TypeArrivals[{i}]-TypeEntry[{i}]',f'WipP{i}':f'TypeEntry[{i}]-Done[{i}]'})
    for alias in ('WipContentsError','WipDirectContentsError'):
        fields[alias]=next(x['expression'] for x in d['responses'] if x['name']==alias)
    for s in d['scenarios']:s['controls']['M2Quota']='0'
    d['responses']=[{'name':k,'expression':v} for k,v in fields.items()]
    proj,m=load(NATIVE);api.invoke(api.EB,'Configure',[m,je(d)]);check(m)
    api.savejson(DATA/(name+'_设计.json'),d)
    raw=experiment_run(NATIVE,name,'一周25场景分品种',loaded=(proj,m))['replications']
    result=defaultdict(dict)
    for r in raw:
        assert r['available']
        result[r['scenario'],r['replication']][r['response']]=r['value']
    with (PACKAGE/'实验数据/逐重复核心指标.csv').open(encoding='utf-8-sig') as f:
        old={(r['方案'],int(r['重复'])):r for r in csv.DictReader(f)}
    assert set(result)==set(old) and len(result)==250
    out=[]
    for (sc,rep),v in sorted(result.items()):
        assert v['EndMin']==2400 and v['WipContentsError']==v['WipDirectContentsError']==0
        for k in ['Arrived','Completed','External','Wip','DoneP1','DoneP2','DoneP3','DoneP4']:assert v[k]==float(old[sc,rep][k]),(sc,rep,k)
        for p in range(1,5):
            a,d,e,w=(v[n+str(p)] for n in ('ArrivedP','DoneP','ExternalP','WipP'))
            assert a==d+e+w
            out.append({'场景':sc,'重复':rep,'品种':'P'+str(p),'累计到达':a,'完工':d,'期末线外':e,'期末在制':w,'平衡差':0})
    with (DATA/'一周25场景分品种物料.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=out[0]);writer.writeheader();writer.writerows(out)
    print('Matched original 250 runs; 1000 product balances',flush=True)
if __name__=='__main__':main()
