"""Stochastic replications instrument the existing graphical Simio event graph, without extra time or RNG calls."""
from 原生模型 import *

TRACE=VERIFY/'共享随机输入与事件'
OBS='6bc85f44-60a1-4510-8271-9144de828525'
EXPERIMENT='Case22_Trace_2400'
api.SimioProjectFactory.SetExtensionsPath(str(MODELS))

def instrument():
    project,model=load(NATIVE)
    proc=api.procs(model)
    base={'JobNo':'ModelEntity.JobId','ProductNo':'ModelEntity.Prod','OperationNo':'ModelEntity.Step'}
    ctx={'StationNo':'Case22Context.S'}
    entries=[
      ('ArrivalLoop','InitializePart','CacheAllPT',1,{**base,'ValueA':'ModelEntity.BatchId','ValueB':'ModelEntity.ArrivalMin'}),
      ('CachePT','PositivePT','SavePT',2,{**base,'OperationNo':'ModelEntity.SampleStep','ValueA':'ModelEntity.Tmp'}),
      ('OnRunInitialized','DrawLife','PositiveLife',3,{'MachineNo':'InitK','ValueA':'Life[InitK]'}),
      ('Repair','R_DrawNextLife','R_PositiveLife',3,{**base,'MachineNo':'ModelEntity.Held','ValueA':'Life[ModelEntity.Held]'}),
      ('Repair','R_RecordRepairStart','R_RepairDelay',4,{**base,'MachineNo':'ModelEntity.Held','ValueA':'ModelEntity.RepairMin'}),
      ('Offer','RecordTicket','TryDispatch',5,{**base,**ctx}),
      ('OfferInternal','OI_RegisterRequest','OI_NotifyDispatcher',5,{**base,**ctx,'MachineNo':'ModelEntity.Held'}),
      ('Admit','A_RemovedExactlyOne','A_ReserveBufferPlace',6,{**base,**ctx,'ValueA':'M2Pending[1]','ValueB':'M2Pending[3]','ValueC':'M2NextSlot'}),
      ('StartSelected','S_TallyQueueWait','S_FreeBufferPlace',7,{**base,**ctx,'MachineNo':'Pick[Case22Context.S]','ValueA':'NowMin-ModelEntity.QueueMin'}),
      ('Work','W_StartProcessing','W_PhaseDone',8,{**base,'StationNo':'MachineStation[ModelEntity.Held]','MachineNo':'ModelEntity.Held'}),
      ('Work','W_SetupCompleted','W_PhaseDone',8,{**base,'StationNo':'MachineStation[ModelEntity.Held]','MachineNo':'ModelEntity.Held'}),
      ('Finish','F_HeldIndexValid','F_MoreOperations',9,{**base,'StationNo':'MachineStation[ModelEntity.Held]','MachineNo':'ModelEntity.Held'}),
      ('OnRunEnding','Begin','E_FirstInvocation',99,{})]
    for i,(p,a,b,code,fields) in enumerate(entries):
        nodes=api.steps(proc[p]);event=add_step(model,proc[p],OBS,'ObserveCase22_'+str(i),{'Code':str(code),**fields})
        connect(proc[p],nodes[a],event);connect(proc[p],event,nodes[b])
    d=spec(EXPERIMENT,2400,30);orig=d['scenarios']
    d['scenarios']=[{**orig[0],'name':'P00','replications':30},
                    {**orig[0],'name':'P12','controls':{**orig[0]['controls'],'FailOn':'0'},'replications':30},
                    {**orig[1],'name':'B','replications':1},{**orig[2],'name':'C','replications':1}]
    api.invoke(api.EB,'Configure',[model,je(d)])
    dest=VERIFY/'Case22_Trace.spfx'
    check(model);save(project,dest)
    return dest

if __name__=='__main__':
    TRACE.mkdir(exist_ok=True)
    os.environ['CASE22_TRACE_DIR']=str(TRACE)
    Environment.SetEnvironmentVariable('CASE22_TRACE_DIR',str(TRACE))
    path=instrument()
    experiment_run(path,EXPERIMENT,'原生随机逐件核验')
    assert len(list(TRACE.glob('*.csv.gz')))==62

