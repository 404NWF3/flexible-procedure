"""Recompute the prespecified time-window, independent-sample and paired comparisons."""
from pathlib import Path
from collections import defaultdict
from statistics import mean,stdev,variance
import csv,hashlib,json,math,sys
from scipy.stats import t
OUT=Path(__file__).resolve().parents[1]; ROOT=OUT.parents[1]; DATA=OUT/'实验数据'; VERIFY=OUT/'核验'
PK=next((ROOT/'05_第5次课正式提交').glob('*合并交付*20261120'))
PLAN={'A':'fifo_fifo_raw_E00000','B':'q3-4_family_raw_E00000','C':'q3-4_family_raw_E00010'}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def save(p,records):
    assert records
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
def ci(d,level=.95):
    m=mean(d);half=t.ppf((1+level)/2,len(d)-1)*stdev(d)/math.sqrt(len(d))
    return m,m-half,m+half
def welch(x,y,level):
    a=variance(x)/len(x);b=variance(y)/len(y);delta=mean(x)-mean(y)
    if not a+b:return delta,delta
    df=(a+b)**2/(a*a/(len(x)-1)+b*b/(len(y)-1))
    half=t.ppf((1+level)/2,df)*math.sqrt(a+b)
    return delta-half,delta+half
def margin(key,m):
    if key in ('Done','Value','Net'):return .05*m
    if key in ('P1','P2','P3','P4'):return max(3,.1*m)
    if key in ('External','Wip'):return max(3,.05*m)
    if key in ('WaitM1','WaitM3'):return .10*m
    return 3
LABEL={'Done':'总完工','P1':'P1完工','P2':'P2完工','P3':'P3完工','P4':'P4完工','M1Blocked':'M1阻塞率','M2Active':'M2加工及换模占比','M4Active':'M4加工及换模占比','External':'期末线外','Wip':'期末在制','Value':'完工估值','Net':'扣运行费与购机款后的累计差额','WaitM1':'M1已派工等待','WaitM3':'M3已派工等待'}
def unit(k):
    if k in ('M1Blocked','M2Active','M4Active'):return '百分比；差为百分点'
    if k in ('Value','Cost','Capex','Net'):return '元'
    if k.startswith('Wait'):return '分钟'
    return '件'
def close(a,b):return math.isclose(a,b,rel_tol=1e-11,abs_tol=1e-5)
def main():
    assert load(DATA/'长期对照协议.json')['horizon_minutes']==1200000
    full={(r['plan'],int(r['seed'])):r for r in rows(PK/'长期实验数据/复核依据/720条生产层完整指标.csv')}
    archived={(r['plan'],int(r['seed'])):r for r in rows(PK/'长期实验数据/长期720条生产轨迹指标.csv')}
    assert len(archived)==len(full)==720
    actual={}; crn=defaultdict(set)
    for f in (DATA/'Simio长期逐次').glob('*.json'):
        r=load(f);s=r['scenario'][0];i=int(r['replication']);v=r['metrics']
        assert r['actual_hours']==20000 and v['EndMin']==1200000 and v['Error']==0
        assert (s,i) not in actual
        actual[s,i]=v;crn[i].add((r['arrival_fingerprint'],r['processing_key']))
    assert len(actual)==90 and len(crn)==30 and all(len(v)==1 for v in crn.values())
    assert len({next(iter(s)) for s in crn.values()})==30
    logs=load(VERIFY/'Simio长期_运行记录.json')
    assert len(logs)==90 and all(x['status']=='Completed' and x['ending_hours']==20000 and not x['error'] for x in logs)
    raw=load(DATA/'Simio长期_原始响应.json')['replications']
    for r in raw:
        assert r['available'] and close(r['value'],actual[r['scenario'][0],r['replication']][r['response']])
    hist={}; allreps=[]
    for s in PLAN:
        for seed in range(72,102):
            a=archived[PLAN[s],seed];b=full[PLAN[s],seed]
            v={k:float(a[col]) for k,col in [('Done','total'),('P1','done_P1'),('P2','done_P2'),('P3','done_P3'),('P4','done_P4'),('External','external'),('Wip','wip'),('SetupHours','setup_hours'),('Value','case_completed_value'),('Cost','cost'),('Capex','capex'),('Net','case_after_capex')]}
            for k,col in [('M1Blocked','m1_blocked'),('M2Active','active_M2'),('M4Active','active_M4')]:v[k]=100*float(a[col])
            v.update(Arrived=v['Done']+v['External']+v['Wip'],ActiveHours=float(a['cost'])/100,WaitM1=float(b['mean_wait_M1']),WaitM3=float(b['mean_wait_M3']))
            hist[s,seed]=v
    metrics=['Arrived',*LABEL,'Cost','Capex','ActiveHours','SetupHours']
    platforms={'Simio':actual,'SimPy':hist}
    def values(p,s,k):
        return [v[k] for (scene,i),v in sorted(platforms[p].items()) if scene==s]
    for p,numbers in platforms.items():
        for (s,i),v in sorted(numbers.items()):
            assert close(v['Cost'],100*v['ActiveHours']) and close(v['Value'],sum(v['P'+str(j)]*pr for j,pr in enumerate([200,180,250,300],1)))
            assert v['Capex']==(500000 if s=='C' else 0) and close(v['Net'],v['Value']-v['Cost']-v['Capex'])
            assert v['Done']==sum(v['P'+str(j)] for j in range(1,5)) and v['Arrived']==v['Done']+v['External']+v['Wip']
            allreps.append({'平台':p,'场景':s,'重复号或种子':i,'观察工时':20000,**{k:v[k] for k in metrics}})
    save(DATA/'长期逐重复复算.csv',allreps)
    comparison=[];paired=[];economics=[];averages=[]
    for s in PLAN:
        for p in platforms:
            vals={k:mean(values(p,s,k)) for k in metrics}
            vals['P3占比']=mean([v['P3']/v['Done']*100 for (sc,_),v in platforms[p].items() if sc==s])
            averages.append({'平台':p,'场景':s,'重复':30,**vals})
        for k,title in LABEL.items():
            x,y=values('SimPy',s,k),values('Simio',s,k)
            delta=mean(x)-mean(y);m=margin(k,mean(y));lo,hi=welch(x,y,.95);l,h=welch(x,y,.90)
            decision='区间通过' if l>=-m and h<=m else ('均值在带内，精度不足' if abs(delta)<=m else '均值超限')
            comparison.append({'场景':s,'指标':title,'字段':k,'单位':unit(k),'每平台重复':30,'Simio均值':mean(y),'SimPy均值':mean(x),'SimPy减Simio':delta,'相对差%':100*delta/mean(y) if mean(y) else '','95%下限':lo,'95%上限':hi,'90%下限':l,'90%上限':h,'容差半宽':m,'判读':decision})
    save(DATA/'长期场景均值.csv',averages)
    save(DATA/'长期跨平台区间与容差.csv',comparison)
    for p in platforms:
        for later,before in [('B','A'),('C','B')]:
            tag=later+'−'+before
            def diffs(k):return [after-prior for after,prior in zip(values(p,later,k),values(p,before,k))]
            for k in ['Done','P1','P2','P3','P4','M1Blocked','M2Active','M4Active','External','Wip','ActiveHours','Value','Cost','Capex','Net']:
                d,lo,hi=ci(diffs(k))
                paired.append({'平台':p,'比较':tag,'字段':k,'配对数':30,'单位':'台时' if k=='ActiveHours' else unit(k),'增量':d,'95%下限':lo,'95%上限':hi})
            for idx in range(30):
                assert close(diffs('Value')[idx]-diffs('Cost')[idx]-diffs('Capex')[idx],diffs('Net')[idx])
            for k,name in [('Value','完工估值增加'),('Cost','运行费增加'),('Capex','期初购机款增加'),('Net','扣费和购机款后累计差额增加')]:
                d,lo,hi=ci([x/10000 for x in diffs(k)])
                economics.append({'平台':p,'比较':tag,'项目':name,'单位':'万元／20,000工时','配对数':30,'均值':d,'95%下限':lo,'95%上限':hi})
    save(DATA/'长期同平台配对差.csv',paired);save(DATA/'经济增量分解.csv',economics)
    for s in ('P00_Base','P12_NoFailure'):
        key='T_QueueWait_1_Min_Mean' if s.startswith('P00') else 'T_QueueWait_3_Min_Mean'
        x,y=([float(r[key]) for r in rows(PK/f'双模型对照/{p}/逐重复对照指标.csv') if r['scenario']==s] for p in ('SimPy','Simio'))
        old=next(r for r in rows(PK/'双模型对照/关键指标误差与可接受程度.csv') if r['方案']==s and r['指标']==key)
        for name,val in [('差值_SimPy减Simio',mean(x)-mean(y)),('差值90下限',welch(x,y,.9)[0]),('差值90上限',welch(x,y,.9)[1]),('差值95下限',welch(x,y,.95)[0]),('差值95上限',welch(x,y,.95)[1])]:
            assert close(float(old[name]),val)
    save(DATA/'一周原超差两项.csv',[r for r in rows(PK/'双模型对照/关键指标误差与可接受程度.csv') if (r['方案'],r['指标']) in [('P00_Base','T_QueueWait_1_Min_Mean'),('P12_NoFailure','T_QueueWait_3_Min_Mean')]])
    print('Verified',len(allreps),'replications,',len(comparison),'Welch comparisons,',len(economics),'economic estimates',flush=True)

def end_balance():
    material=[];wait=[];residual=defaultdict(float)
    original={(r['plan'],int(r['seed'])):r for r in rows(PK/'长期实验数据/复核依据/720条生产层完整指标.csv')}
    study=ROOT/'03_长期实验与阶段汇总/案例22_完整交付_20261119/04_SimPy研究与复现/outputs/case22-lesson5-20261111/study_model.py'
    for s in PLAN:
        for platform in ('Simio','SimPy'):
            for rep in (range(1,31) if platform=='Simio' else range(72,102)):
                if platform=='SimPy':
                    data=load(DATA/'SimPy长期逐次'/f'{s}_{rep}.json')
                    e=data['end'];assert data['archive_check'] and e['time']==1200000
                    pieces=zip(e['arrived'],e['done'],e['external'],e['wip'])
                    m=e['m2']
                    admission=list(zip((1,3),m['admitted'],m['wait_admitted'],m['waiting'],m['wait_pending']))
                    dispatch=[(st['dispatches'],st['wait'],data['censored'][name]['n'],data['censored'][name]['sum_min']) for name,st in e['stations'].items()]
                    old=original[PLAN[s],rep];station=e['stations']
                    def ratio(name,*states):
                        return sum(station[name]['states'].get(k,0) for k in states)/(station[name]['n']*e['time'])
                    tests={'external':sum(e['external']),'wip':sum(e['wip']),'total':sum(e['done']),
                           'm1_blocked':ratio('M1','blocked'),'active_M2':ratio('M2','setup','processing'),
                           'active_M4':ratio('M4','setup','processing'),'contested':m['contested'],'contested_p1':m['contested_p1']}
                    for j,st in station.items():
                        tests['mean_wait_'+j]=st['wait']/st['dispatches']
                    for j,p in enumerate((1,3)):
                        tests['pending_m2_P'+str(p)]=m['waiting'][j]
                        tests['admitted_m2_P'+str(p)]=m['admitted'][j]
                        tests['wait_admitted_m2_P'+str(p)]=m['wait_admitted'][j]/m['admitted'][j]/60
                    for k,v in tests.items():
                        delta=abs(float(old[k])-v);residual[k]=max(residual[k],delta);assert close(float(old[k]),v)
                else:
                    f=next((DATA/'Simio长期逐次').glob(f'*_{s}_*_{rep}.json'));v=load(f)['metrics']
                    pieces=[tuple(v[k+str(p)] for k in ('ArrivedP','P','ExternalP','WipP')) for p in range(1,5)]
                    admission=[(p,v['M2AdmittedP'+str(p)],v['M2AdmittedWaitSumP'+str(p)],v['PendingP'+str(p)],v['M2CensoredWaitSumP'+str(p)]) for p in (1,3)]
                    dispatch=[(v['DispatchN'+str(i)],v['WaitM'+str(i)]*v['DispatchN'+str(i)] if v['DispatchN'+str(i)] else 0,v['CensoredN'+str(i)],v['CensoredSum'+str(i)]) for i in range(1,6)]
                prefix={'时域工时':20000,'平台':platform,'场景':s,'重复号或种子':rep}
                for p,(a,d,ex,w) in enumerate(pieces,1):
                    assert a==d+ex+w
                    material.append({**prefix,'品种':'P'+str(p),'累计到达':a,'完工':d,'期末线外':ex,'期末在制':w,'平衡差':0})
                for what,station,n,total,c,total_c in [('申请至准入','M2/P'+str(p),n,ts,c,tc) for p,n,ts,c,tc in admission]+[('缓冲至派工','M'+str(i),n,ts,c,tc) for i,(n,ts,c,tc) in enumerate(dispatch,1)]:
                    wait.append({**prefix,'口径':what,'工位或品种':station,'已观察样本数':n,'已观察平均等待_分钟':total/n if n else '', '期末仍等待数':c,'期末已等总分钟':total_c,'期末仍等待者平均已等_分钟':total_c/c if c else ''})
    save(DATA/'长期分品种物料核对.csv',material);save(DATA/'长期准入派工与删失.csv',wait)
    # Disassemble B's excess endpoint stock into the five physical buffers and held machine positions.
    decomp=defaultdict(dict)
    for plat in ('Simio','SimPy'):
        items=[r for r in material if r['平台']==plat and r['场景']=='B']
        for rep in sorted({r['重复号或种子'] for r in items}):
            total=sum(r['期末在制'] for r in items if r['重复号或种子']==rep)
            counts={r['工位或品种']:r['期末仍等待数'] for r in wait if r['平台']==plat and r['场景']=='B' and r['口径']=='缓冲至派工' and r['重复号或种子']==rep}
            assert len(counts)==5
            held=total-sum(counts.values());assert 0<=held<=8
            decomp[plat][rep]={**counts,'机床上（含持机阻塞）':held,'合计':total}
    detail=[]
    for key in [f'M{i}' for i in range(1,6)]+['机床上（含持机阻塞）','合计']:
        x,y=([v[key] for v in decomp[p].values()] for p in ('SimPy','Simio'))
        low,high=welch(x,y,.95)
        detail.append({'B期末位置':key,'Simio平均件数':mean(y),'SimPy平均件数':mean(x),'SimPy减Simio':mean(x)-mean(y),'95%下限':low,'95%上限':high})
    save(DATA/'长期B期末在制按位置分解.csv',detail)
    def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
    provenance={'replications_matched':90,'seeds':list(range(72,102)),'hours':20000,'simpy_version':'4.1.2',
                'max_absolute_difference_vs_archive':dict(residual),
                'study_source':str(study.relative_to(ROOT)),'study_sha256':sha(study),
                'archive_sha256':sha(PK/'长期实验数据/复核依据/720条生产层完整指标.csv'),
                'case_valuation_sha256':sha(PK/'长期实验数据/长期720条生产轨迹指标.csv')}
    (VERIFY/'SimPy长期复跑与版本.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Verified 720 product balances and',len(wait),'waiting rows',flush=True)

if __name__=='__main__':
    if '--end' in sys.argv:end_balance()
    else:main()
