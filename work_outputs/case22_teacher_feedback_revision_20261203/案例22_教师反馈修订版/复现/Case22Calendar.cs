using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using SimioAPI;
using SimioAPI.Extensions;

namespace Case22.Group7 {
public sealed class CalendarStep : IStepDefinition {
    public string Name => "Case22Group7Calendar";
    public string Description => "案例22长期生产线。到达、加工、换模和维修使用Simio事件日历。";
    public Guid UniqueID => new Guid("8c280692-e1d2-4207-95fa-114122672c51");
    public System.Drawing.Image Icon => null;
    public int NumberOfExits => 1;
    public static readonly string[] Inputs = {"Finish","Quota","Family","AddM4","Horizon","Buffer","Arrival","CV","Setup","Failures","MTBF","MTTR","Rate","PriceMachine","Replay"};
    public static readonly string[] Outputs = new[]{"EndMin","Arrived","Done","P1","P2","P3","P4","External","Wip","M1Blocked","M2Active","M4Active","SetupHours","ActiveHours","Value","Cost","Capex","Net","Competitions","WinsP1","WaitM1","WaitM3","PendingP1","PendingP3","Error"}
        .Concat(Enumerable.Range(1,4).SelectMany(p=>new[]{"ArrivedP"+p,"ExternalP"+p,"WipP"+p}))
        .Concat(new[]{1,3}.SelectMany(p=>new[]{"M2AdmittedP"+p,"M2AdmittedWaitSumP"+p,"M2CensoredWaitSumP"+p}))
        .Concat(Enumerable.Range(1,5).SelectMany(s=>new[]{"DispatchN"+s,"CensoredN"+s,"CensoredSum"+s})).ToArray();
    public void DefineSchema(IPropertyDefinitions schema) {
        foreach (string name in Inputs) schema.AddExpressionProperty(name, "0");
        foreach (string name in Outputs) schema.AddStateProperty("Result"+name);
    }
    public IStep CreateStep(IPropertyReaders properties) => new RunStep(properties);
    sealed class RunStep : IStep {
        readonly IPropertyReaders props;
        public RunStep(IPropertyReaders p) { props=p; }
        public ExitType Execute(IStepExecutionContext ctx) {
            const string id="Case22.Group7.Calendar.v1";
            double Read(string name) => Convert.ToDouble(((IExpressionPropertyReader)props.GetProperty(name)).GetExpressionValue(ctx), CultureInfo.InvariantCulture);
            if (Read("Finish")==0) {
                var line=new ProductionLine(ctx,Read);
                ctx.ModelGlobalData.SetData(id,line);
                line.Start();
                return ExitType.Wait;
            } else {
                var line=(ProductionLine)ctx.ModelGlobalData.GetData(id);
                var measures=line.End();
                foreach(string name in Outputs)
                    ((IStateProperty)props.GetProperty("Result"+name)).GetState(ctx).StateValue=measures[name];
            }
            return ExitType.FirstExit;
        }
    }
}
internal sealed class ProductionLine {
    static readonly int[][] Route={Array.Empty<int>(),new[]{1,2,3,4,5},new[]{1,3,4,5},new[]{2,3,5},new[]{1,4,5}};
    static readonly double[][] Mean={Array.Empty<double>(),new double[]{5,8,6,4,3},new double[]{4,7,5,6},new double[]{6,5,8},new double[]{3,9,4}};
    static readonly int[] Price={0,200,180,250,300};
    static readonly int[] MachineStation={0,1,1,2,3,3,4,4,5,5};
    enum Phase { Idle, Setup, Processing, Repair, Blocked }
    sealed class Job {
        public int Id, Product, Op;
        public double Arrival, Entry, Request;
        public Machine Held;
    }
    readonly struct Raw {
        public readonly int Id,Product; public readonly double Arrival; public readonly long Ticket;
        public Raw(int id,int p,double time,long ticket) {Id=id;Product=p;Arrival=time;Ticket=ticket;}
    }
    sealed class Station {
        public readonly int Id;
        public readonly Queue<Raw> RawJobs=new();
        public readonly Queue<(Job Job,long Ticket)> Transfers=new();
        public readonly List<Job> Buffer=new();
        public readonly Queue<Machine> Idle=new();
        public long Serial,Dispatched;
        public double WaitSum;
        public bool Queued;
        public Station(int id){Id=id;}
    }
    sealed class Machine {
        public int Id,Last; public Station Station; public Job Job;
        public Phase State,WorkPhase;
        public double Since,Life,Remaining,Slice;
        public readonly double[] Dur=new double[5];
        public long Failures,Setups;
        public CalendarEventHandler WorkCallback,RepairCallback;
        public void Change(Phase state,double now){Dur[(int)State]+=now-Since;Since=now;State=state;}
    }
    sealed class Tape {
        public sealed class Piece {public int id{get;set;} public int batch{get;set;} public int product{get;set;} public double time{get;set;} public double[] pt{get;set;}}
        public Piece[] jobs{get;set;} public Dictionary<string,double[]> life{get;set;} public Dictionary<string,double[]> repair{get;set;}
    }
    readonly IStepExecutionContext context;
    readonly Station[] stations=new Station[6]; readonly Machine[] machines=new Machine[10]; readonly Queue<Station> ready=new();
    readonly bool quota,fail; readonly int policy,capacity,added;
    readonly double horizon,arrivalMean,cv,setup,mtbf,mttr,rate,buy;
    readonly int[] arrivals=new int[5],entered=new int[5],done=new int[5],m2Admit=new int[5],m2Pending=new int[5],lifeIndex=new int[10],repairIndex=new int[10];
    readonly double[] admittedWait=new double[5],pendingSince=new double[5];
    int serial,batch,turn,contests,wins,tapeIndex;
    ulong ptKey,inputHash=1469598103934665603UL;
    readonly Tape tape; readonly List<string> trace;
    readonly string auditDir;
    readonly BinaryWriter batchTape;
    readonly Dictionary<int,List<double>> lifeTape=new(), repairTape=new();
    readonly CalendarEventHandler arrivalCallback;
    double Now => context.Calendar.TimeNow*60.0;
    public ProductionLine(IStepExecutionContext ctx,Func<string,double> input) {
        context=ctx;quota=input("Quota")==1;policy=(int)input("Family");capacity=(int)input("Buffer");
        added=(int)input("AddM4");horizon=input("Horizon");arrivalMean=input("Arrival");cv=input("CV");setup=input("Setup");
        fail=input("Failures")==1;mtbf=input("MTBF");mttr=input("MTTR");rate=input("Rate");buy=input("PriceMachine");
        if(policy<0||policy>1||capacity<1||horizon<=0||arrivalMean<=0)throw new ArgumentException("Unsupported line controls");
        if(input("Replay")==1) {
            string path=Environment.GetEnvironmentVariable("CASE22_TAPE") ?? throw new InvalidOperationException("Provide CASE22_TAPE");
            tape=JsonSerializer.Deserialize<Tape>(File.ReadAllText(path)); trace=new List<string>();
        }
        var info=ctx.ExecutionInformation;
        var audit=Environment.GetEnvironmentVariable("CASE22_LONG_INPUTS");
        if(!string.IsNullOrWhiteSpace(audit) && info.ExperimentName=="Case22_Calendar_20000h" &&
           info.ScenarioName=="B_QuotaFamily" && info.ReplicationNumber==1) {
            auditDir=audit;Directory.CreateDirectory(audit);
            batchTape=new BinaryWriter(File.Create(Path.Combine(audit,"B1_arrivals.bin")));
            for(int k=1;k<=9;k++){lifeTape[k]=new List<double>();repairTape[k]=new List<double>();}
        }
        for(int s=1;s<=5;s++)stations[s]=new Station(s);
        for(int k=1;k<=9;k++){
            if(k==7&&added==0)continue;
            var m=new Machine{Id=k,Station=stations[MachineStation[k]]};
            m.WorkCallback=_=>FinishSlice(m);m.RepairCallback=_=>AfterRepair(m);
            machines[k]=m;m.Station.Idle.Enqueue(m);
        }
        arrivalCallback=_=>BatchArrival();
    }
    void Record(string what,Job job,int station,int machine=0,double value=0){
        if(trace!=null)trace.Add(FormattableString.Invariant($"{Now:R},{what},{job.Id},{job.Op+1},{station},{machine},{job.Product},{value:R}"));
    }
    double U(int stream){double v;do{v=context.Random.GetRandomSample(stream);}while(v<=0||v>=1);return v;}
    double Exponential(double mean,int stream)=>-mean*Math.Log(U(stream));
    double Lifetime(int k) {
        if(!fail)return double.PositiveInfinity;
        if(tape==null){double v=Exponential(mtbf,100+k);if(batchTape!=null)lifeTape[k].Add(v);return v;}
        int i=lifeIndex[k]++;var values=tape.life[k.ToString()];
        if(i>=values.Length)throw new InvalidOperationException("Lifetime tape exhausted for machine "+k);
        return values[i];
    }
    double RepairTime(int k){
        double value=tape==null?Exponential(mttr,200+k):tape.repair[k.ToString()][repairIndex[k]++];
        if(batchTape!=null)repairTape[k].Add(value);return value;
    }
    static ulong Mix(ulong x){x+=0x9e3779b97f4a7c15UL;x=(x^(x>>30))*0xbf58476d1ce4e5b9UL;x=(x^(x>>27))*0x94d049bb133111ebUL;return x^(x>>31);}
    static double Open(ulong x)=>((x>>12)+0.5)/4503599627370496.0;
    double Processing(Job j) {
        if(tape!=null)return tape.jobs[j.Id-1].pt[j.Op];
        double mean=Mean[j.Product][j.Op]; if(cv==0)return mean;
        ulong x=Mix(ptKey ^ (((ulong)j.Id<<4)|(uint)j.Op));
        while(true){
            double z=Math.Sqrt(-2*Math.Log(Open(x)))*Math.Cos(2*Math.PI*Open(Mix(x)));
            double v=mean*(1+cv*z);if(v>0)return v;x=Mix(Mix(x));
        }
    }
    void At(double minutes,CalendarEventHandler cb){if(minutes<horizon)context.Calendar.ScheduleEvent(minutes/60.0,null,cb);}
    public void Start(){
        ptKey=((ulong)(U(4)*4294967296.0)<<32) | (uint)(U(4)*4294967296.0);
        foreach(var m in machines)if(m!=null)m.Life=Lifetime(m.Id);
        if(tape==null)At(Exponential(arrivalMean,1),arrivalCallback);
        else if(tape.jobs.Length>0)At(tape.jobs[0].time,arrivalCallback);
    }
    void BatchArrival(){
        if(tape!=null){
            var first=tape.jobs[tapeIndex];batch=first.batch;
            while(tapeIndex<tape.jobs.Length && tape.jobs[tapeIndex].batch==batch){
                var t=tape.jobs[tapeIndex++];if(t.id!=serial+1)throw new InvalidOperationException("Tape order");
                OfferRaw(t.product,t.time);
            }
            if(tapeIndex<tape.jobs.Length)At(tape.jobs[tapeIndex].time,arrivalCallback);
        }else{
            batch++;int n=5+(int)(16*U(2));double time=Now;
            if(batchTape!=null){batchTape.Write(time);batchTape.Write((byte)n);}
            for(int i=0;i<n;i++){
                double p=U(3);int type=p<.30?1:p<.55?2:p<.80?3:4;
                batchTape?.Write((byte)type);OfferRaw(type,time);
            }
            At(time+Exponential(arrivalMean,1),arrivalCallback);
        }
    }
    void OfferRaw(int product,double time){
        var s=stations[Route[product][0]];int id=++serial;arrivals[product]++;
        inputHash=(inputHash^(ulong)BitConverter.DoubleToInt64Bits(time)^((ulong)product<<40)^(uint)id)*1099511628211UL;
        s.RawJobs.Enqueue(new Raw(id,product,time,++s.Serial));
        if(s.Id==2){m2Pending[3]++;pendingSince[3]+=time;}
        if(s.Buffer.Count<capacity||s.Idle.Count>0){Wake(s);Drain();}
    }
    void Wake(Station s){if(!s.Queued){s.Queued=true;ready.Enqueue(s);}}
    void Drain(){while(ready.Count>0){var s=ready.Dequeue();s.Queued=false;Pump(s);}}
    void Release(Machine m){
        m.Change(Phase.Idle,Now);m.Job=null;m.Station.Idle.Enqueue(m);Wake(m.Station);
    }
    void Admit(Station s){
        bool raw=s.RawJobs.Count>0,transfer=s.Transfers.Count>0, contested=raw&&transfer&&s.Id==2;
        bool takeTransfer=transfer&&(!raw||s.Transfers.Peek().Ticket<s.RawJobs.Peek().Ticket);
        if(contested){
            if(quota){takeTransfer=turn<3;turn=(turn+1)%4;}
            contests++;if(takeTransfer)wins++;
        }
        Job j;
        if(takeTransfer){j=s.Transfers.Dequeue().Job;var previous=j.Held;j.Held=null;Release(previous);}
        else{var a=s.RawJobs.Dequeue();j=new Job{Id=a.Id,Product=a.Product,Op=0,Arrival=a.Arrival,Request=a.Arrival};entered[j.Product]++;}
        if(s.Id==2){
            m2Pending[j.Product]--;pendingSince[j.Product]-=j.Request;
            m2Admit[j.Product]++;admittedWait[j.Product]+=Now-j.Request;
        }
        j.Entry=Now;s.Buffer.Add(j);Record("admit",j,s.Id,0,Now-j.Request);
        if(contested)Record("competition",j,s.Id,0,turn);
    }
    void Pump(Station s){
        while(true){
            while(s.Buffer.Count<capacity&&(s.RawJobs.Count+s.Transfers.Count)>0)Admit(s);
            if(s.Idle.Count==0||s.Buffer.Count==0)return;
            var m=s.Idle.Dequeue();int best=0;
            for(int i=1;i<s.Buffer.Count;i++){
                var a=s.Buffer[i];var b=s.Buffer[best];
                int ca=(policy==1&&m.Last!=0&&a.Product!=m.Last)?1:0,cb=(policy==1&&m.Last!=0&&b.Product!=m.Last)?1:0;
                if(ca<cb||(ca==cb&&(a.Entry<b.Entry||(a.Entry==b.Entry&&a.Id<b.Id))))best=i;
            }
            var j=s.Buffer[best];s.Buffer.RemoveAt(best);m.Job=j;j.Held=m;s.WaitSum+=Now-j.Entry;s.Dispatched++;
            Record("dispatch",j,s.Id,m.Id,Now-j.Entry);
            if(m.Last!=0&&m.Last!=j.Product&&setup>0){m.Setups++;BeginPhase(m,Phase.Setup,setup);}
            else{m.Last=j.Product;BeginPhase(m,Phase.Processing,Processing(j));}
        }
    }
    void BeginPhase(Machine m,Phase phase,double duration){
        m.WorkPhase=phase;m.Remaining=duration;Continue(m);
    }
    void Continue(Machine m){
        if(m.Life<=0){
            m.Failures++;m.Change(Phase.Repair,Now);At(Now+RepairTime(m.Id),m.RepairCallback);return;
        }
        m.Change(m.WorkPhase,Now);m.Slice=Math.Min(m.Remaining,m.Life);At(Now+m.Slice,m.WorkCallback);
    }
    void AfterRepair(Machine m){m.Life=Lifetime(m.Id);Continue(m);}
    void FinishSlice(Machine m){
        m.Remaining=Math.Max(0,m.Remaining-m.Slice);m.Life-=m.Slice;
        if(m.Remaining>0){Continue(m);return;}
        var j=m.Job;
        if(m.WorkPhase==Phase.Setup){m.Last=j.Product;BeginPhase(m,Phase.Processing,Processing(j));return;}
        Record("processed",j,m.Station.Id,m.Id);
        if(j.Op+1==Route[j.Product].Length){done[j.Product]++;Release(m);}
        else{
            m.Change(Phase.Blocked,Now);j.Op++;j.Request=Now;
            var next=stations[Route[j.Product][j.Op]];next.Transfers.Enqueue((j,++next.Serial));
            if(next.Id==2){m2Pending[1]++;pendingSince[1]+=Now;}
            Wake(next);
        }
        Drain();
    }
    public Dictionary<string,double> End(){
        double end=Now;if(Math.Abs(end-horizon)>0.00001)throw new InvalidOperationException("Actual end time differs from Horizon");
        var result=new Dictionary<string,double>{{"EndMin",end},{"Arrived",serial},{"Done",done.Sum()},
            {"External",serial-entered.Sum()},{"Wip",entered.Sum()-done.Sum()},{"Competitions",contests},{"WinsP1",wins},
            {"PendingP1",m2Pending[1]},{"PendingP3",m2Pending[3]},{"Capex",added*buy}};
        int[] physical=new int[5];
        foreach(var s in stations.Skip(1))foreach(var j in s.Buffer)physical[j.Product]++;
        foreach(var m in machines)if(m!=null){m.Change(m.State,end);if(m.Job!=null)physical[m.Job.Product]++;}
        double active=0,setupHours=0;int err=0;
        foreach(var s in stations.Skip(1)){
            var ms=machines.Where(m=>m!=null&&m.Station==s).ToArray();
            double a=ms.Sum(m=>m.Dur[(int)Phase.Processing]+m.Dur[(int)Phase.Setup]);
            active+=a/60;setupHours+=ms.Sum(m=>m.Dur[(int)Phase.Setup])/60;
            result["M"+s.Id+"Blocked"]=100*ms.Sum(m=>m.Dur[(int)Phase.Blocked])/(end*ms.Length);
            result["M"+s.Id+"Active"]=100*a/(end*ms.Length);
            result["WaitM"+s.Id]=s.Dispatched==0?double.NaN:s.WaitSum/s.Dispatched;
            result["DispatchN"+s.Id]=s.Dispatched;result["CensoredN"+s.Id]=s.Buffer.Count;
            result["CensoredSum"+s.Id]=s.Buffer.Sum(j=>end-j.Entry);
            if(s.Buffer.Count>capacity||ms.Any(m=>Math.Abs(m.Dur.Sum()-end)>0.001))err++;
        }
        int[] external=new int[5];
        foreach(var s in stations.Skip(1))foreach(var raw in s.RawJobs)external[raw.Product]++;
        for(int p=1;p<=4;p++){
            result["P"+p]=done[p];result["ArrivedP"+p]=arrivals[p];result["ExternalP"+p]=external[p];result["WipP"+p]=physical[p];
            if(arrivals[p]!=done[p]+external[p]+physical[p]||entered[p]!=done[p]+physical[p])err++;
        }
        foreach(int p in new[]{1,3}){
            result["M2AdmittedP"+p]=m2Admit[p];result["M2AdmittedWaitSumP"+p]=admittedWait[p];
            result["M2CensoredWaitSumP"+p]=m2Pending[p]*end-pendingSince[p];
        }
        if(quota&&(wins!=3*(contests/4)+Math.Min(3,contests%4)||turn!=contests%4))err++;
        if(m2Pending[3]!=stations[2].RawJobs.Count||m2Pending[1]!=stations[2].Transfers.Count)err++;
        result["ActiveHours"]=active;result["SetupHours"]=setupHours;
        result["Value"]=Enumerable.Range(1,4).Sum(p=>(double)Price[p]*done[p]);
        result["Cost"]=active*rate;result["Net"]=result["Value"]-result["Cost"]-result["Capex"];result["Error"]=err;
        if(batchTape!=null){
            batchTape.Dispose();
            File.WriteAllText(Path.Combine(auditDir,"B1_draws.json"),JsonSerializer.Serialize(new {
                batches=batch,arrivals=serial,ptKey=ptKey.ToString("X16"),life=lifeTape,repair=repairTape
            }));
        }
        string folder=Environment.GetEnvironmentVariable("CASE22_EVIDENCE_DIR");
        if(!string.IsNullOrEmpty(folder)){
            Directory.CreateDirectory(folder);var info=context.ExecutionInformation;
            string stem=String.Join("_",info.ExperimentName,info.ScenarioName,info.ReplicationNumber.ToString(CultureInfo.InvariantCulture));
            string path=Path.Combine(folder,stem+".json");
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            var export=result.ToDictionary(kv=>kv.Key,kv=>double.IsFinite(kv.Value)?(double?)kv.Value:null);
            File.WriteAllText(tmp,JsonSerializer.Serialize(new {scenario=info.ScenarioName,replication=info.ReplicationNumber,experiment=info.ExperimentName,
                actual_hours=context.Calendar.TimeNow,arrival_fingerprint=inputHash.ToString("X16"),processing_key=ptKey.ToString("X16"),metrics=export}));
            File.Move(tmp,path,true);
            if(trace!=null)File.WriteAllLines(Path.Combine(folder,stem+"_events.csv"),new[]{"minute,event,job,operation,station,machine,product,value"}.Concat(trace));
        }
        if(err>0)throw new InvalidOperationException("Production conservation/rotation error: "+err);
        context.ProceedOut(ExitType.FirstExit);
        return result;
    }
}
}

