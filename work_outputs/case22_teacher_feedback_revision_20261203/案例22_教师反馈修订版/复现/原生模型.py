"""Build and run the revised standard-step Simio model from the submitted .spfx."""
from pathlib import Path
import csv
import datetime
import json
import os
import sys
import zipfile

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[1]
LEGACY = ROOT / '90_工具与复现/原工程目录'
PACKAGE = next((ROOT / '05_第5次课正式提交').glob('*合并交付*20261120'))
BASE_MODEL = PACKAGE / '模型/Case22_Lesson5_With_CrossPlatform_Check.spfx'
MODELS = OUT / '模型'
DATA = OUT / '实验数据'
VERIFY = OUT / '核验'
NATIVE = MODELS / 'Case22_M2Quota_Native.spfx'
for folder in (MODELS, DATA, VERIFY):
    folder.mkdir(exist_ok=True)
sys.path.insert(0, str(LEGACY / '模块精简工作_20261120'))
import native_support as api
from refactor_model import je, argument_snapshot
from regression import enum_as
from SimioAPI import IExperiment
from System import Array, Object, Environment
for key, value in {'SIMIO_INSTALL_PATH': str(api.INSTALL), 'SIMIO_MCP_READ_ROOTS': json.dumps([str(ROOT)]),
                   'SIMIO_MCP_WRITE_ROOTS': json.dumps([str(OUT)]), 'SIMIO_MCP_MODEL_OUTPUT_ROOT': str(MODELS)}.items():
    Environment.SetEnvironmentVariable(key, value)
SCENARIOS = {'A_FIFO': (0, 0, 0), 'B_QuotaFamily': (1, 1, 0), 'C_QuotaFamilyAddM4': (1, 1, 1)}
SHORT = 'Case22_Quota_Short'

def load(path):
    project = api.SimioProjectFactory.LoadProject(str(path))
    return project, next(m for m in project.Models if m.Name == 'Model')

def check(model):
    errors = api.errors(model)
    if errors:
        raise ValueError(json.dumps(errors, ensure_ascii=False)[:7000])

def mutate(project, model, **definition):
    api.invoke(api.NB, 'BuildNative', [project, model, je({'schema_version': 'case22-native-1.0', **definition})])

def append_assign(step, pairs):
    rows = [{'AssignmentsStateVariableName': variable, 'AssignmentsNewValue': expression}
            for variable, expression in pairs]
    api.invoke(api.NB, 'ApplyProperties', [step, je({'repeating': {'Assignments': rows}})])

def add_step(model, proc, kind, name, properties):
    asm = model.GetType().Assembly
    gs = model.GetType().GetProperty('eju', api.FLAGS).GetValue(model)
    factory = next(m for m in asm.GetType('t.tj').GetMethods(api.FLAGS)
                   if m.Name=='A' and [str(p.ParameterType.FullName) for p in m.GetParameters()]==['System.String','g.gs','W.Wu'])
    definition = factory.Invoke(None, Array[Object]([kind,gs,model]))
    if definition is None: raise ValueError('Simio step type unavailable: '+kind)
    result = api.method(proc,'A',['t.tj','System.String']).Invoke(proc,Array[Object]([definition,name]))
    api.invoke(api.NB,'ApplyProperties',[result,je({'properties':properties})])
    return result

def connect(proc, source, dest, exit_name='Main'):
    api.invoke(api.NB,'Connect',[proc,dest,source,exit_name])

def save(project, path, assets=BASE_MODEL):
    # Simio's headless save omits part of the classroom view assets.
    temp = path.with_suffix('.native-save.spfx')
    result = api.SimioProjectFactory.SaveProject(project, str(temp))
    if not result[0]:
        raise RuntimeError(str(result))
    tmpout=path.with_suffix('.writing.spfx')
    with zipfile.ZipFile(assets) as old, zipfile.ZipFile(temp) as new, zipfile.ZipFile(tmpout,'w') as dst:
        originals = {i.filename: i for i in old.infolist() if i.filename.startswith(('Data/','ViewInfos/'))}
        for item in new.infolist():
            if item.filename not in originals:
                dst.writestr(item,new.read(item.filename))
        for name,item in originals.items():
            dst.writestr(item,old.read(name))
    tmpout.replace(path)
    temp.unlink()

def responses():
    design=json.loads((PACKAGE/'双模型对照/Simio/实验设计.json').read_text(encoding='utf-8-sig'))
    result=list(design['responses'])
    extra={name:name for name in ['M2Competitions','M2WinsP1','M2NextSlot','M2PhaseErrors']}
    for p in range(1,5):
        extra.update({f'ArrivedP{p}':f'TypeArrivals[{p}]',f'ExternalP{p}':f'TypeArrivals[{p}]-TypeEntry[{p}]',
                      f'WipP{p}':f'TypeEntry[{p}]-Done[{p}]'})
    for p in (1,3):
        extra.update({f'M2PendingP{p}':f'M2Pending[{p}]',f'M2AdmittedP{p}':f'M2Admissions[{p}]',
                      f'M2AdmittedWaitSumP{p}':f'M2WaitSum[{p}]',f'M2CensoredWaitSumP{p}':f'M2Pending[{p}]*EndMin-M2PendingSince[{p}]'})
    return result+[{'name':k,'expression':v} for k,v in extra.items()]

def spec(title,horizon,reps):
    previous=json.loads((PACKAGE/'双模型对照/Simio/实验设计.json').read_text(encoding='utf-8-sig'))
    original=previous['scenarios'][0]['controls']
    scenarios=[]
    for label,(quota,family,m4) in SCENARIOS.items():
        controls={**original,'M2Quota':str(quota),'Policy':str(family),'AddM4':str(m4),'HorizonMin':str(horizon)}
        scenarios.append({'name':label,'controls':controls,'replications':reps})
    return {'experiment_name':title,'start_time':'2026-11-20T08:00:00','run_minutes':horizon,
            'warmup_minutes':0,'replications':reps,'responses':responses(),'scenarios':scenarios}

def build():
    project,model=load(BASE_MODEL)
    original_args=argument_snapshot(model)
    declarations=[]
    for nm,kind,shape in [('M2Pending','Integer',[4]),('M2Admissions','Integer',[4]),('M2WaitSum','Real',[4]),
                           ('M2PendingSince','Real',[4]),('M2NextSlot','Integer',[]),('M2Competitions','Integer',[]),
                           ('M2WinsP1','Integer',[]),('M2PhaseErrors','Integer',[]),('TypeArrivals','Integer',[4]),('TypeEntry','Integer',[4])]:
        declarations.append({'scope':'Model','name':nm,'type':kind,'shape':shape,'initial':0})
    declarations.append({'scope':'ModelEntity','name':'RequestMin','type':'Real','shape':[],'initial':0})
    mutate(project,model,states=declarations,properties=[{'name':'M2Quota','type':'Integer','value':0,
        'description':'M2两类申请同时等位时，1启用P1、P1、P1、P3补位。单方直接接纳且保留轮次。'}])
    procs=api.procs(model)
    def step(p,n):return api.steps(procs[p])[n]
    st='Case22Context.S'; p='ModelEntity.Prod'
    is_m2=f'{st} == 2'
    contested=f'{is_m2} && M2Pending[1] > 0 && M2Pending[3] > 0'
    granted=f'{contested} && M2Quota == 1'
    register=[('ModelEntity.RequestMin','NowMin'),(f'M2Pending[{p}]',f'M2Pending[{p}] + Math.If({is_m2},1,0)'),
              (f'M2PendingSince[{p}]',f'M2PendingSince[{p}] + Math.If({is_m2},NowMin,0)')]
    append_assign(step('Offer','RecordTicket'),register)
    append_assign(step('OfferInternal','OI_RegisterRequest'),register)
    api.setprop(step('Dispatch','D_SearchPending'),'MatchCondition',
        f'{st} != 2 || M2Quota == 0 || M2Pending[1] == 0 || M2Pending[3] == 0 || Candidate.ModelEntity.Prod == Math.If(M2NextSlot < 3,1,3)')
    append_assign(step('Admit','A_ReserveBufferPlace'), [
        ('M2PhaseErrors',f'M2PhaseErrors + Math.If({granted} && {p} != Math.If(M2NextSlot < 3,1,3),1,0)'),
        ('M2Competitions',f'M2Competitions + Math.If({contested},1,0)'),
        ('M2WinsP1',f'M2WinsP1 + Math.If({contested} && {p} == 1,1,0)'),
        ('M2NextSlot',f'Math.If({granted},Math.If(M2NextSlot == 3,0,M2NextSlot+1),M2NextSlot)'),
        (f'M2Admissions[{p}]',f'M2Admissions[{p}] + Math.If({is_m2},1,0)'),
        (f'M2WaitSum[{p}]',f'M2WaitSum[{p}] + Math.If({is_m2},NowMin-ModelEntity.RequestMin,0)'),
        (f'M2PendingSince[{p}]',f'M2PendingSince[{p}] - Math.If({is_m2},ModelEntity.RequestMin,0)'),
        (f'M2Pending[{p}]',f'M2Pending[{p}] - Math.If({is_m2},1,0)')])
    append_assign(step('ArrivalLoop','InitializePart'),[(f'TypeArrivals[{p}]',f'TypeArrivals[{p}]+1')])
    append_assign(step('Admit','A_RecordFirstAdmission'),[(f'TypeEntry[{p}]',f'TypeEntry[{p}]+1')])
    for title,horizon,reps in [(SHORT,2400,3)]:
        design=spec(title,horizon,reps)
        api.invoke(api.EB,'Configure',[model,je(design)])
        api.savejson(DATA/(title+'_设计.json'),design)
    check(model)
    save(project,NATIVE)
    reloaded,other=load(NATIVE)
    check(other)
    assert argument_snapshot(other)==original_args
    assert api.props(api.steps(api.procs(other)['Dispatch'])['D_SearchPending'])['MatchCondition'].Value
    api.savejson(VERIFY/'原生模型构建核验.json',{'base_sha256':api.sha(BASE_MODEL),'revised_sha256':api.sha(NATIVE),
        'saved_and_reloaded':True,'design_errors':api.errors(other),'existing_argument_bindings_verified':len(original_args),
        'experiments':[str(x.Name) for x in enum_as(other.Experiments,IExperiment)]})
    print(NATIVE,flush=True)

def experiment_run(path,title,target,save_results=None,loaded=None):
    project,model=loaded if loaded is not None else load(path)
    check(model)
    exp=next(x for x in enum_as(model.Experiments,IExperiment) if str(x.Name)==title)
    # The simulated experiment is in memory. Clear its persisted response cache so Run really executes.
    exp.Reset()
    events=[]
    def end(_,v):
        events.append({'scenario':str(v.Scenario.Name),'replication':int(v.ReplicationNumber),'status':str(v.ReplicationEndedState),
                       'error':str(v.ErrorMessage or ''),'ending_hours':float(v.EndingSimulationTime),'seconds':float(v.ActualRuntimeInSeconds)})
        if len(events)%10==0:print(title,len(events),flush=True)
    exp.ReplicationEnded+=end
    exp.Run()
    check(model)
    data=api.tojson(api.invoke(api.EB,'Results',[exp,None]))
    if not events or any(x['status']!='Completed' or x['error'] for x in events):raise RuntimeError(str(events)[-2000:])
    api.savejson(VERIFY/(target+'_运行记录.json'),events)
    api.savejson(DATA/(target+'_原始响应.json'),data)
    if save_results:save(project,save_results)
    return data

if __name__=='__main__':
    if sys.argv[1:]==['short']:
        experiment_run(NATIVE,SHORT,'原生短期回归',NATIVE)
        audit=VERIFY/'原生模型构建核验.json'
        data=json.loads(audit.read_text(encoding='utf-8-sig'))
        data['before_experiment_sha256']=data['revised_sha256']
        data['revised_sha256']=api.sha(NATIVE)
        api.savejson(audit,data)
    else:
        build()

