"""Reload the delivered Simio projects and compare every saved experiment result with its export."""
from 日历模型 import *
import math
def main():
    out={}
    for path,title,label,minutes in [(NATIVE,SHORT,'原生短期回归',2400),(CALENDAR,CAL_LONG,'Simio长期',1200000),
                                     (SHORT_MODEL,CAL_SHORT,'日历短期',2400)]:
        p,m=load(path);check(m)
        exps=list(enum_as(m.Experiments,IExperiment))
        e=next(x for x in exps if str(x.Name)==title)
        r=api.tojson(api.invoke(api.EB,'Results',[e,None]))['replications']
        src=json.loads((DATA/(label+'_原始响应.json')).read_text(encoding='utf-8-sig'))['replications']
        def index(rr):return {(v['scenario'],v['replication'],v['response']):(v['available'],v.get('value')) for v in rr}
        s=index(src);observed=index(r)
        assert s.keys()==observed.keys() and s
        for k,(ok,val) in s.items():
            assert observed[k][0]==ok
            if ok:assert math.isclose(val,observed[k][1],rel_tol=1e-11,abs_tol=1e-7)
        props= {n:str(m.Properties[n].Value) for n in ('HorizonMin','Policy','M2Quota','AddM4')}
        window=(e.RunSetup.EndingTime-e.RunSetup.StartingTime).TotalMinutes
        assert window==minutes
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
            assets=sum(n.startswith(('Data/','ViewInfos/')) for n in z.namelist())
        out[path.name]={'sha256':api.sha(path),'zero_design_errors':True,'selected_experiment':title,
                        'end_minutes':window,'model_default_controls':props,'experiments':[str(x.Name) for x in exps],
                        'replications':len({k[:2] for k in s}),'reloaded_response_rows':len(s),'classroom_asset_entries':assets}
    base_doc=next((ROOT/'05_第5次课正式提交').glob('*-1.docx'))
    out['submitted']={'docx':api.sha(base_doc),'model':api.sha(BASE_MODEL)}
    assert out['submitted']['docx']=='467386361ef494a6360d034d4906821d70126d44c2c5ef01828045144cd735a8'
    assert out['submitted']['model']=='c974d3d000ccfa5fc67ecfddef0c1d63255779f774b209187f8906f93bedd13e'
    from System import Environment as Env
    personal=Path(str(Env.GetFolderPath(Env.SpecialFolder.MyDocuments)))/'SimioUserExtensions'
    out['extension_sha256']={x.name:api.sha(x) for x in MODELS.glob('*.dll')}
    assert all(api.sha(personal/k)==v for k,v in out['extension_sha256'].items())
    build=VERIFY/'原生模型构建核验.json';a=json.loads(build.read_text(encoding='utf-8-sig'))
    if a['revised_sha256']!=out[NATIVE.name]['sha256']:a['before_experiment_sha256']=a['revised_sha256']
    a['revised_sha256']=out[NATIVE.name]['sha256'];api.savejson(build,a)
    api.savejson(VERIFY/'模型重开与原始响应核验.json',out)
    print({k:(v['replications'],v['reloaded_response_rows']) for k,v in out.items() if 'replications' in v})
if __name__=='__main__':main()
