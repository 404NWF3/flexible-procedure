using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Text;
using SimioAPI;
using SimioAPI.Extensions;

namespace Case22.Group7 {
public sealed class TraceDefinition : IStepDefinition {
    public string Name => "Case22Group7Observer";
    public string Description => "只记录工件、工序、时刻、机床和输入抽样。";
    public Guid UniqueID => new Guid("6bc85f44-60a1-4510-8271-9144de828525");
    public System.Drawing.Image Icon => null;
    public int NumberOfExits => 1;
    static readonly string[] Fields={"Code","JobNo","ProductNo","OperationNo","StationNo","MachineNo","ValueA","ValueB","ValueC"};
    public void DefineSchema(IPropertyDefinitions p){foreach(var f in Fields)p.AddExpressionProperty(f,"0");}
    public IStep CreateStep(IPropertyReaders p)=>new Observer(p);
    sealed class Writer {
        internal readonly string Name;internal readonly StreamWriter Output;
        internal Writer(IExecutionInformation i){
            string folder=Environment.GetEnvironmentVariable("CASE22_TRACE_DIR") ?? throw new InvalidOperationException("CASE22_TRACE_DIR is required");
            Directory.CreateDirectory(folder);
            Name=Path.Combine(folder,i.ScenarioName+"_"+i.ReplicationNumber+".csv.gz");
            Output=new StreamWriter(new GZipStream(File.Create(Name+".partial"),CompressionLevel.Fastest),new UTF8Encoding(false));
            Output.WriteLine("minute,code,job,product,operation,station,machine,a,b,c");
        }
        internal void Close(){Output.Dispose();File.Move(Name+".partial",Name,true);}
    }
    sealed class Observer : IStep {
        readonly IExpressionPropertyReader[] fields=new IExpressionPropertyReader[Fields.Length];
        public Observer(IPropertyReaders p){for(int i=0;i<fields.Length;i++)fields[i]=(IExpressionPropertyReader)p.GetProperty(Fields[i]);}
        public ExitType Execute(IStepExecutionContext context){
            const string key="Case22.Group7.NativeObserver.v1";
            double Read(int i)=>Convert.ToDouble(fields[i].GetExpressionValue(context),CultureInfo.InvariantCulture);
            int code=(int)Read(0);
            var writer=context.ModelGlobalData.GetData(key) as Writer;
            if(writer==null){writer=new Writer(context.ExecutionInformation);context.ModelGlobalData.SetData(key,writer);}
            if(code==99){writer.Close();return ExitType.FirstExit;}
            var b=new StringBuilder(110).Append((context.Calendar.TimeNow*60).ToString("R",CultureInfo.InvariantCulture)).Append(',').Append(code);
            for(int i=1;i<fields.Length;i++)b.Append(',').Append(Read(i).ToString("R",CultureInfo.InvariantCulture));
            writer.Output.WriteLine(b.ToString());return ExitType.FirstExit;
        }
    }
}
}

