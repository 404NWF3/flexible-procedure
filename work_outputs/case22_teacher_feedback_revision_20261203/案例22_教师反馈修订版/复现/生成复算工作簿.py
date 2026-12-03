"""Create an Excel workbook with editable case prices, paired differences and cached formula results."""
from 统计复算 import *
import xlsxwriter
def main():
    raw=rows(DATA/'长期逐重复复算.csv');cross=rows(DATA/'长期跨平台区间与容差.csv')
    assert len(raw)==180
    file=OUT/'长期场景与经济复算.xlsx'
    book=xlsxwriter.Workbook(file)
    title=book.add_format({'bold':1,'font_color':'#FFFFFF','bg_color':'#315769','text_wrap':True,'valign':'vcenter'})
    plain=book.add_format({'font_name':'等线','font_size':10})
    whole=book.add_format({'num_format':'#,##0','font_name':'等线'})
    val=book.add_format({'num_format':'#,##0.00;[Red]-#,##0.00;0.00','font_name':'等线'})
    editable=book.add_format({'bg_color':'#E8F4F3','font_color':'#11594B','num_format':'#,##0.00'})
    def sheet(name,head,widths):
        s=book.add_worksheet(name);s.freeze_panes(1,2);s.hide_gridlines(2);s.set_row(0,30)
        for j,(label,w) in enumerate(zip(head,widths)):s.write(0,j,label,title);s.set_column(j,j,w)
        return s
    pa=sheet('案例参数',['项目','取值','单位及说明'],[30,18,48])
    for i,(name,amount,description) in enumerate([('P1单价',200,'元/完工件'),('P2单价',180,'元/完工件'),
        ('P3单价',250,'元/完工件'),('P4单价',300,'元/完工件'),('设备计费',100,'元/台时，加工及换模'),
        ('期初单台购机',500000,'元/台，C多1台'),('观察工时',20000,'各重复均从空系统起步，预热0'),
        ('元换算成万元',10000,'展示单位，原始金额以元计算')],1):
        pa.write(i,0,name,plain);pa.write_number(i,1,amount,editable);pa.write(i,2,description,plain)
    pa.write(9,0,'30对双侧95% t临界值',plain)
    pa.write_formula(9,1,'=TINV(0.05,29)',val,float(t.ppf(.975,29)))
    pa.write(10,0,'平台内分别配对',plain);pa.write(10,2,'Simio用重复号1—30，SimPy用种子72—101。',plain)
    de=sheet('逐次运行',['平台','场景','重复号或种子','P1件','P2件','P3件','P4件','加工＋换模台时','新增台数','总完工/件','完工估值/元','运行费/元','购机款/元','累计差额/元','原估值/元','原运行费/元','原累计差额/元','最大对账差/元'],[11,8,15,13,13,14,13,20,12,16,20,20,18,20,20,20,20,19])
    where={};lookup={}
    for i,r in enumerate(raw,1):
        p,s,k=r['平台'],r['场景'],int(r['重复号或种子']);where[p,s,k]=i+1;lookup[p,s,k]=r;e=i+1
        de.write(i,0,p,plain);de.write(i,1,s,plain);de.write_number(i,2,k,whole)
        for j in range(4):de.write_number(i,3+j,float(r['P'+str(j+1)]),whole)
        de.write_number(i,7,float(r['ActiveHours']),val);de.write_number(i,8,int(s=='C'),whole)
        formula=[(f'SUM(D{e}:G{e})','Done',whole),
                 ('+'.join(f"{col}{e}*'案例参数'!$B$"+str(j) for j,col in enumerate('DEFG',2)),'Value',val),
                 (f"H{e}*'案例参数'!$B$6",'Cost',val),(f"I{e}*'案例参数'!$B$7",'Capex',val),
                 (f'K{e}-L{e}-M{e}','Net',val)]
        for j,(f,key,fmt) in enumerate(formula,9):de.write_formula(i,j,'='+f,fmt,float(r[key]))
        for j,key in enumerate(('Value','Cost','Net'),14):de.write_number(i,j,float(r[key]),val)
        de.write_formula(i,17,f'=MAX(ABS(K{e}-O{e}),ABS(L{e}-P{e}),ABS(N{e}-Q{e}))',val,0)
    de.autofilter(0,0,len(raw),17)
    pairs=sheet('配对逐次',['平台','比较','重复号或种子','完工差/件','估值差/万元','运行费差/万元','购机款差/万元','累计差额增量/万元'],[12,11,16,19,20,20,20,24])
    summary=sheet('增量与区间',['平台','同平台比较','完工增量/件','95%下限/件','95%上限/件','估值增加/万元','运行费增加/万元','购机增加/万元','累计差额增量/万元','95%下限/万元','95%上限/万元'],[12,15,18,18,18,19,20,18,23,19,19])
    line=1;srow=1
    for p in ['Simio','SimPy']:
        for a,b in [('B','A'),('C','B')]:
            start=line+1;dd=defaultdict(list)
            for k in (range(1,31) if p=='Simio' else range(72,102)):
                e1=where[p,a,k];e0=where[p,b,k]
                pairs.write(line,0,p,plain);pairs.write(line,1,a+'−'+b,plain);pairs.write_number(line,2,k,whole)
                for j,(col,key) in enumerate(zip('JKLMN',['Done','Value','Cost','Capex','Net']),3):
                    expr=f"('逐次运行'!{col}{e1}-'逐次运行'!{col}{e0})"
                    money=(key!='Done')
                    if money:expr+="/'案例参数'!$B$9"
                    v=(float(lookup[p,a,k][key])-float(lookup[p,b,k][key]))/(10000 if money else 1)
                    pairs.write_formula(line,j,'='+expr,val if money else whole,v);dd[key].append(v)
                line+=1
            end=line
            summary.write(srow,0,p,plain);summary.write(srow,1,a+'−'+b,plain)
            for col,key,j in [('D','Done',2),('E','Value',5),('F','Cost',6),('G','Capex',7),('H','Net',8)]:
                area=f"'配对逐次'!{col}{start}:{col}{end}";mid=f'AVERAGE({area})';v,lo,hi=ci(dd[key])
                summary.write_formula(srow,j,'='+mid,val,v)
                if key in ('Done','Net'):
                    half=f"'案例参数'!$B$10*STDEV({area})/SQRT(COUNT({area}))"
                    summary.write_formula(srow,j+1,'='+mid+'-'+half,val,lo);summary.write_formula(srow,j+2,'='+mid+'+'+half,val,hi)
            srow+=1
    pairs.autofilter(0,0,line-1,7);summary.activate();summary.set_first_sheet()
    keys=['场景','指标','单位','Simio均值','SimPy均值','SimPy减Simio','相对差%','95%下限','95%上限','90%下限','90%上限','容差半宽','判读']
    tab=sheet('长期跨平台误差',keys,[8,31,23,18,18,18,14,18,18,18,18,18,25])
    for i,r in enumerate(cross,1):
        for j,k in enumerate(keys):
            if 3<=j<=11:tab.write_number(i,j,float(r[k]),val)
            else:tab.write(i,j,r[k],plain)
    tab.autofilter(0,0,len(cross),len(keys)-1)
    book.close()
    print(file)
if __name__=='__main__':main()
