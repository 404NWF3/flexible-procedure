"""Add the Simio-calendar execution option to a derivative of the graphical model."""
from 原生模型 import *

CALENDAR = MODELS / 'Case22_M2Quota_20000h.spfx'
SHORT_MODEL = VERIFY / 'Case22_Calendar_2400.spfx'
CAL_LONG = 'Case22_Calendar_20000h'
CAL_SHORT = 'Case22_Calendar_2400'
api.SimioProjectFactory.SetExtensionsPath(str(MODELS))
OUTPUTS = ('EndMin Arrived Done P1 P2 P3 P4 External Wip M1Blocked M2Active M4Active SetupHours ActiveHours '
           'Value Cost Capex Net Competitions WinsP1 WaitM1 WaitM3 PendingP1 PendingP3 Error').split()
OUTPUTS += [prefix+str(p) for p in range(1,5) for prefix in ('ArrivedP','ExternalP','WipP')]
OUTPUTS += [prefix+str(p) for p in (1,3) for prefix in ('M2AdmittedP','M2AdmittedWaitSumP','M2CensoredWaitSumP')]
OUTPUTS += [prefix+str(s) for s in range(1,6) for prefix in ('DispatchN','CensoredN','CensoredSum')]

def build_calendar():
    project,model=load(NATIVE)
    mutate(project,model,properties=[{'name':n,'type':'Integer','value':0} for n in ['CalendarMode','CalendarReplay']],
           states=[{'name':'Cal'+n,'scope':'Model','type':'Real','shape':[],'initial':0} for n in OUTPUTS])
    settings={'Quota':'M2Quota','Family':'Policy','AddM4':'AddM4','Horizon':'HorizonMin','Buffer':'BufferCap',
              'Arrival':'ArrivalMeanMin','CV':'CV','Setup':'SetupMin','Failures':'FailOn','MTBF':'MTBFMin',
              'MTTR':'MTTRMin','Rate':'CostHour','PriceMachine':'InvestmentPerMachine','Replay':'CalendarReplay'}
    graph=api.snapshot(project,model)
    for process_name,finish in [('OnRunInitialized',0),('OnRunEnding',1)]:
        proc=api.procs(model)[process_name]
        nodes=api.steps(proc)
        p=next(p for p in graph['processes'] if p['name']==process_name)
        anchor='Begin' if finish else 'InitializeControls'
        first=next(st['main'] for st in p['steps'] if st['name']==anchor)
        select=add_step(model,proc,'Decide','SelectCalendarMode',{'DecideType':'ConditionBased','ConditionOrProbability':'CalendarMode == 1'})
        cal=add_step(model,proc,'8c280692-e1d2-4207-95fa-114122672c51','FinishCalendar' if finish else 'StartCalendar',
                     {**settings,'Finish':str(finish),**{'Result'+n:'Cal'+n for n in OUTPUTS}})
        connect(proc,nodes[anchor],select)
        connect(proc,select,cal);connect(proc,select,nodes[first],'Alternate')
        if finish:
            publish=add_step(model,proc,'Assign','PublishCalendarCounters',{'StateVariableName':'EndMin','NewValue':'CalEndMin'})
            append_assign(publish,[('Arrived','CalArrived'),('External','CalExternal'),('Wip','CalWip')]+[(f'Done[{i}]',f'CalP{i}') for i in range(1,5)])
            connect(proc,cal,publish);connect(proc,publish,nodes['End'])
        else:connect(proc,cal,nodes['End'])
    check(model)
    for name,window,num,dest in [(CAL_SHORT,2400,3,SHORT_MODEL),(CAL_LONG,1200000,30,CALENDAR)]:
        model.Experiments.Clear()
        d=spec(name,window,num);d['responses']=[{'name':k,'expression':'Cal'+k} for k in OUTPUTS]
        for scenario in d['scenarios']:scenario['controls'].update(CalendarMode='1',CalendarReplay='0')
        api.invoke(api.EB,'Configure',[model,je(d)]);api.savejson(DATA/(name+'_设计.json'),d)
        for k,v in {'HorizonMin':window,'CalendarMode':1,'M2Quota':1,'Policy':1,'AddM4':0}.items():model.Properties[k].Value=str(v)
        save(project,dest)
        p,m=load(dest);check(m)
        exp=next(iter(enum_as(m.Experiments,IExperiment)))
        assert (exp.RunSetup.EndingTime-exp.RunSetup.StartingTime).TotalMinutes==window
        assert (m.RunSetup.EndingTime-m.RunSetup.StartingTime).TotalMinutes==window
    print('Saved and reloaded',CALENDAR,flush=True)

def run_calendar(long_run=False):
    name=CAL_LONG if long_run else CAL_SHORT
    folder=DATA/('Simio长期逐次' if long_run else '日历短期逐次')
    folder.mkdir(exist_ok=True)
    os.environ['CASE22_EVIDENCE_DIR']=str(folder)
    # Set also on the CLR side when Python.NET was initialized earlier.
    Environment.SetEnvironmentVariable('CASE22_EVIDENCE_DIR',str(folder))
    if long_run:
        inputs=str(VERIFY/'长期B共享输入')
        os.environ['CASE22_LONG_INPUTS']=inputs
        Environment.SetEnvironmentVariable('CASE22_LONG_INPUTS',inputs)
    path=CALENDAR if long_run else SHORT_MODEL
    data=experiment_run(path,name,'Simio长期' if long_run else '日历短期',path)
    n=90 if long_run else 9
    assert len({(r['scenario'],r['replication']) for r in data['replications']})==n
    for row in data['replications']:
        assert row['available'],row
        if row['response']=='Error':assert row['value']==0,row
        if row['response']=='EndMin':assert abs(row['value']-(1200000 if long_run else 2400))<1e-5,row
    print('Verified',name,n,flush=True)

if __name__=='__main__':
    arg=sys.argv[1] if len(sys.argv)>1 else 'build'
    if arg=='build':build_calendar()
    elif arg in ['short','long']:run_calendar(arg=='long')

