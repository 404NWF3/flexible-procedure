"""Use frozen inputs from graphical Simio runs to test the calendar execution mode."""
from 日历模型 import *
from SimioAPI import RunPlanOptions
from 共享输入复验 import read_native,compare,writecsv
import math, csv

def main():
    rows=[]
    for tag in ['P00','P12','B','C']:
        folder=VERIFY/'日历固定输入核验'/tag;folder.mkdir(parents=True,exist_ok=True)
        tape=VERIFY/'共享随机输入与事件'/(tag+'_固定输入.json')
        for key,val in {'CASE22_TAPE':str(tape),'CASE22_EVIDENCE_DIR':str(folder)}.items():
            os.environ[key]=val;Environment.SetEnvironmentVariable(key,val)
        project,m=load(SHORT_MODEL)
        for k,v in {'CalendarReplay':1,'CalendarMode':1,'Policy':int(tag in ('B','C')),'M2Quota':int(tag in ('B','C')),
                    'AddM4':int(tag=='C'),'FailOn':int(tag!='P12'),'HorizonMin':2400}.items():m.Properties[k].Value=str(v)
        opts=RunPlanOptions();opts.AllowDesignErrors=False;m.Plan.RunPlan(opts);check(m)
        fn=next(folder.glob('*_events.csv'))
        with fn.open(encoding='utf-8-sig') as f:
            fast=[{'minute':float(r['minute']),'event':r['event'],'job':int(r['job']),'operation':int(r['operation']),
                   'station':int(r['station']),'machine':int(r['machine']),'product':int(r['product']),'value':float(r['value'])}
                  for r in csv.DictReader(f) if r['event'] in ('admit','dispatch','processed')]
        _,native,_=read_native(tag,1);native=[r for r in native if r['event'] in ('admit','dispatch','processed')]
        comparison=compare(native,fast)
        metrics=json.loads(next(folder.glob('*.json')).read_text())['metrics']
        rows.append({'scenario':tag,**comparison,'compact_done':metrics['Done'],'conservation_error':metrics['Error']})
        print(tag,comparison['different'],comparison['first'],flush=True)
    api.savejson(DATA/'日历与原生流程逐事件核验.json',rows)
    assert len(rows)==4 and all(r['different']==0 and r['conservation_error']==0 for r in rows)
    folder=VERIFY/'零到达边界';folder.mkdir(exist_ok=True)
    tape=folder/'inputs.json'
    tape.write_text('{"jobs":[],"life":{},"repair":{}}',encoding='utf-8')
    for key,value in {'CASE22_TAPE':str(tape),'CASE22_EVIDENCE_DIR':str(folder)}.items():
        os.environ[key]=value;Environment.SetEnvironmentVariable(key,value)
    project,m=load(SHORT_MODEL)
    for key,value in {'CalendarReplay':1,'CalendarMode':1,'FailOn':0}.items():m.Properties[key].Value=str(value)
    opts=RunPlanOptions();opts.AllowDesignErrors=False;m.Plan.RunPlan(opts);check(m)
    report=next(f for f in folder.glob('*.json') if f!=tape)
    v=json.loads(report.read_text())['metrics']
    assert v['Arrived']==v['Done']==v['Error']==0 and v['EndMin']==2400
    assert all(v['DispatchN'+str(i)]==0 and v['WaitM'+str(i)] is None for i in range(1,6))
    print('Empty-input boundary: five missing waiting means, zero dispatches',flush=True)

if __name__=='__main__':main()

