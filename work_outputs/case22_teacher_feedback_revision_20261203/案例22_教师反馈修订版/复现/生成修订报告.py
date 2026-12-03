"""Apply the instructor's revisions to a copy of the submitted Word report."""
from pathlib import Path
from collections import Counter
from statistics import mean
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm,Pt,RGBColor
from 统计复算 import OUT,ROOT,PK,DATA,VERIFY,rows,load

SOURCE=next((ROOT/'05_第5次课正式提交').glob('*-1.docx'))
REPORT=OUT/'第7组_案例22_实验设计与仿真运行报告_教师反馈修订版.docx'
MATRIX=OUT/'教师意见逐条回应.docx'
def num(v,d=1):return f'{float(v):,.{d}f}'
def choose(records,**keys):return [r for r in records if all(str(r[k])==str(v) for k,v in keys.items())]
def avg(records,k):return mean([float(r[k]) for r in records if r[k]!=''])
def interval(row,d=1):return f"[{num(row['95%下限'],d)}, {num(row['95%上限'],d)}]"
def font(run,size=10,bold=False,color=None):
    run.font.name='宋体';run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
    run.font.size=Pt(size);run.bold=bold
    if color:run.font.color.rgb=RGBColor.from_string(color)
def paragraph(doc,anchor,text,cap=False):
    p=doc.add_paragraph()
    p.paragraph_format.space_before=Pt(5 if cap else 2);p.paragraph_format.space_after=Pt(3)
    p.paragraph_format.keep_with_next=cap
    p.paragraph_format.line_spacing=1.17
    font(p.add_run(text),10,cap,'294958' if cap else None)
    if anchor is not None:anchor.addnext(p._p)
    return p._p
def table(doc,anchor,headers,data,widths=None,size=9):
    n=len(headers);t=doc.add_table(rows=1+len(data),cols=n)
    t.style='Table Grid';t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    sec=doc.sections[0];span=(sec.page_width-sec.left_margin-sec.right_margin)
    widths=widths or [1]*n
    for col,w in zip(t.columns,widths):col.width=int(span*w/sum(widths))
    for i,row in enumerate([headers]+data):
        tr=t.rows[i];pr=tr._tr.get_or_add_trPr();pr.append(OxmlElement('w:cantSplit'))
        if i==0:pr.append(OxmlElement('w:tblHeader'))
        for j,(c,txt) in enumerate(zip(tr.cells,row)):
            c.width=t.columns[j].width;c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=c.paragraphs[0];padding=3 if size>=11 else 1.5
            p.paragraph_format.space_after=Pt(padding);p.paragraph_format.space_before=Pt(padding)
            p.paragraph_format.line_spacing=1.15 if size>=11 else 1.04;p.paragraph_format.keep_with_next=False
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT if (len(str(txt))>16 or j==0) else WD_ALIGN_PARAGRAPH.CENTER
            font(p.add_run(str(txt)),size,i==0,'233D49' if i==0 else None)
            if i==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'DCE8ED');c._tc.get_or_add_tcPr().append(sh)
    if anchor is not None:anchor.addnext(t._tbl)
    return t._tbl
def change(p,text):
    if p.runs:
        p.runs[0].text=text
        for r in p.runs[1:]:r.text=''
    else:p.add_run(text)
def cell(t,i,j,text):change(t.cell(i,j).paragraphs[0],text)
def main():
    doc=Document(SOURCE);P={i:p for i,p in enumerate(doc.paragraphs,1)};T=list(doc.tables)
    a=rows(DATA/'长期场景均值.csv');wc=rows(DATA/'长期跨平台区间与容差.csv')
    pd=rows(DATA/'长期同平台配对差.csv');ec=rows(DATA/'经济增量分解.csv')
    bal=rows(DATA/'长期分品种物料核对.csv');wb=rows(DATA/'一周分品种物料核对.csv')
    sw=rows(DATA/'一周等待样本构成与分位数.csv');lw=rows(DATA/'长期准入派工与删失.csv')
    old=rows(DATA/'一周原超差两项.csv');ev=load(DATA/'共享输入逐事件差异.json');cal=load(DATA/'日历与原生流程逐事件核验.json')
    weekly_formal=rows(DATA/'一周25场景分品种物料.csv')
    assert len(weekly_formal)==1000 and all(float(r['平衡差'])==0 for r in weekly_formal)
    bx=load(DATA/'长期B共享输入端点核验.json')
    flag=Counter(r['判读'] for r in wc)
    def scenario(p,s):return choose(a,平台=p,场景=s)[0]
    def pair(p,tag,k):return choose(pd,平台=p,比较=tag,字段=k)[0]
    def money(p,tag,k):return choose(ec,平台=p,比较=tag,项目=k)[0]
    g=choose(wc,场景='B',字段='Wip')[0]
    wp=rows(DATA/'长期B期末在制按位置分解.csv')
    loc=max([r for r in wp if r['B期末位置']!='合计'],key=lambda r:abs(float(r['SimPy减Simio'])))
    b_shared=(f"长期B另取Simio重复1，共{bx['arrival_count']:,}件毛坯。将其到达、产品、加工键及分机故障维修输入交给SimPy从空系统运行至同一终点。"
              f"对照{bx['measure_count']}项期末量与累计量，绝对差超过10⁻⁵的有{bx['mismatches']}项。")
    changes={
     2:'案例 22　实验设计与仿真运行（按11月24日教师反馈修订）',
     6:'原提交完成一周25个Simio方案各10次及8个场景的双平台各30次对照。本次在Simio中实现长期混产规则，实跑三个20,000工时场景各30次，并复核一周等待与长期经济账。',
     7:'一周FIFO正式实验平均完工337.3件，其中P3为289.5件，期末线外仍有2,698.6件毛坯。该结果使用40工时的10次样本。',
     9:f"八台机床固定时，采用M2竞争补位与同类优先，20,000工时中P3的完工占比在Simio和SimPy分别为{num(scenario('Simio','B')['P3占比'],2)}%和{num(scenario('SimPy','B')['P3占比'],2)}%（各30次）。",
     11:'混产后增购一台M4，同一20,000工时内Simio平均多完工51,684.5件，扣运行费与新增购机款后的累计差额增加853.20万元。SimPy对应为51,595.3件和852.17万元。',
     13:'表11a记录40工时，表11b记录20,000工时。两窗均从空系统开始、预热0，到终点分别清点完工、线外与线内在制。表11-4至11-6及表40a至40d给出本次复核。',
     22:'一周正式结果沿用已提交的图形模型。修订模型在Offer、OfferInternal、Dispatch和Admit中接入M2轮转。长期A/B/C通过Simio事件日历扩展执行，另保留可追踪同一业务规则的标准图形流程。两种执行方式在四组一周固定输入下逐件比对。',
     28:'原基模将49个同功能流程合并为9个参数化流程。该次重构后为45个流程、475个步骤（含Begin/End）。本次在共享准入/派工流程内加入补位条件与计数；五个工位仍分别保留缓冲与机床状态。',
     32:'五个工位设九个机床槽位，基准启用八台。实测范围包括一周图形流程及20,000工时A/B/C。两套实现均为案例模型，结论适用于表列场景和指标，现场产能及财务效果仍需生产记录支持。',
     69:'原提交已运行下列六个案例情景，对应P00、P11、R01、P06、P12、R03。合计25个一周方案列于表6-1和表6-2。本次额外运行的等待核验在第十一节单列。',
     74:'长期实验的筛选与三场景复验',
     83:'每次重复用元计价。P1、P2、P3、P4每件分别按200、180、250、300元估值。运行费按所有机床累计加工与换模分钟÷60×100元/台时计算。每台新增机床期初一次扣500,000元。一周表14单列购机款，长期表40d统一列20,000工时、未贴现累计万元。案例未给材料、折旧、税费、残值及实际销售价格，金额仅表示案例计价的生产贡献。',
     85:'表9　观察期、初态、重复与取数方式',
     87:'一周双平台各30次与正式10次分开。SimPy独立种子20261120—20261149；长期SimPy种子72—101、Simio重复号1—30。独立平台之间采用Welch差值区间。共享输入重放只核查同一工件或同一输入的处理。长期同平台的B−A与C−B使用共同输入配对。',
     89:'历史归档含一周25×10次、短窗双平台各8×30次及长期720条SimPy生产轨迹。本次用修订图形模型重跑一周全部250次，补出1,000行分品种物料；长期Simio新跑A/B/C各30次，SimPy重跑对应90条归档轨迹，补采期末库存与删失。同一批种子的重跑不另增独立样本数。',
     92:'表10　历史长期SimPy筛选及复验运行记录',
     94:'历史筛选使用种子42—51，独立复验使用72—81，追加至101。原生产轨迹索引在第5次课合并交付的“长期实验数据/复核依据”。修订版另存两平台90＋90份逐次长期数据。',
     97:'表11a　一周FIFO基准（Simio，40工时，空系统、预热0，正式重复1—10，件／次）',
     98:'一周FIFO平均吞吐8.43件/工时，M1阻塞83.58%。长期两平台FIFO平均吞吐约9.6件/工时，M1阻塞接近100%。一周含启动过程，长期积压持续增长。终点均不清空系统，绝对产量只在同一观察期内比较。',
     100:'表11-1（续）　历史SimPy长期FIFO基准描述统计（筛选种子42—51，10次）',
     101:'本小表保留历史筛选样本。表11b和表40a至40d使用长期复验样本，SimPy为种子72—101、Simio为重复1—30。',
     103:'长期A为FIFO，B同时改变M2补位及机床派工，C仅在B基础上多一台M4。按平台内相同种子/重复号计算B−A、C−B。Simio每组30个到达清单指纹与工时抽样键跨场景逐一相符，故障、维修按机床分流。不同平台的相同编号没有配对含义。',
     107:'同条件统计对照包括历史一周8个场景与本次长期A/B/C。长期其余历史筛选方案仍为SimPy研究。固定输入诊断检验事件和取数，独立输入实验估计平台间样本差异。表中Simio是参考模型，现场观测数据尚缺。',
     117:f"本次恢复两平台各自原有种子/重复号，表11-4的两个差值均复现。随后将Simio的批到达、品种、逐件工时、分机故障与维修序列交给SimPy重放。60条轨迹中，按工件号、工序与工位比对的{sum(r['native_events'] for r in ev):,}条申请、准入、派工、加工开始和完工记录均匹配，已派工机床一致，时刻核对精度为10⁻⁶分钟。",
     118:'共享输入后，两个场景的逐次等待均值、零等待数、样本品种及期末删失相符。原独立样本的等待分布仍有差异，保留原判读。此次未在这60条输入上发现需要改写的派工或计时逻辑。其他同时事件或其他流的外推仍需证据。',
     143:'一周同类优先下增购M4的增量为5.7件，区间跨0。完整25方案见第5次课附录A及CSV。图13-2至13-5和表19至40来自历史SimPy长期研究，新增长期双平台结果另见表40a至40d。',
     166:'历史SimPy的3/4补位与同类优先在10次独立复验中使P3完工占25.57%，扩展至30次为25.53%。原21种配置初筛中，M2与M4各增一台的完工量最高。本次只对A、B、C三个长期场景作双平台复验。',
     205:'表36至40为历史SimPy三组各30次（种子72—101）。表40a至40d使用相同长期口径，加入本次Simio的90次结果和独立平台区间。',
     211:'表40按同种子给出历史SimPy配对差。下表按平台分别报告20,000工时的累计产出与费用。M2活动占比按该站机床总可用台时作分母，M4增购后按两台计算。',
     227:'历史FIFO下单增一台M4只多约2.7件，配对区间跨0。在混产调度下，Simio的30对复验平均多51,684.5件，95%区间[51,121.0, 52,248.0]。SimPy多51,595.3件，区间[51,044.0, 52,146.5]。两平台期初同扣50万元，累计差额增量分别为853.20万元与852.17万元。',
     234:'结论范围为案例给定的来料、设备、价格及连续20,000工时。期末线外毛坯和未派工件都保留到截点，估值只计已完工品。购机款在期初支付，运行费在观察期内累计，费用比较采用未贴现累计金额。',
     235:'历史SimPy混产不增购的30次中，期末平均仍有1,255,208件线外毛坯，其中约312,445件是等待首入M2的P3。已在M1加工完并持机等位的P1计在线内。表40c分别列出已经获得准入的等待和期末尚未准入的年龄，二者的分母不同。',
     239:f"一周独立样本的两项等待仍超出原容差。20,000工时的三个总完工量均通过预设区间筛查；B期末在制的均值差为{num(g['SimPy减Simio'],2)}件，超过±{num(g['容差半宽'],2)}件。本次只支持已列场景及指标，现场观察和其余筛选方案需另行验证。",
     243:'在原提交Word副本上完成本次修订。AI辅助实现Simio补位、事件日历扩展与观测步骤，执行实验、逐件重放、守恒与费用复算，并编辑表格。模型、源码、运行状态与逐次响应一并归档，小组可依使用说明复算。',
     247:'☑ 区分一周正式10次、独立对照30次、共享输入诊断，以及每平台3×30次长期研究。单列等待和期末在制的超差。',
     248:'☑ 一周与长期分别清点线外、在制和完工，逐重复核算20,000工时的估值、运行费、购机款及配对区间。'}
    for i,txt in changes.items():change(P[i],txt)
    cell(T[0],3,3,'原提交 2026年11月20日\n反馈修订 2026年12月3日')
    cell(T[0],4,3,'教师反馈修订版\n40工时与20,000工时')
    cell(T[1],2,2,'独立等待超差；共享输入逐件核对')
    cell(T[1],3,1,'长期B的P3占比，Simio '+num(scenario('Simio','B')['P3占比'],2)+'%，SimPy 25.53%')
    cell(T[1],4,1,'累计差额增加853.20万元（Simio）、852.17万元（SimPy）')
    cell(T[5],5,1,'原提交工程保留25方案和8方案校验。本次两个主要工程分别重开，9条标准流程短窗重复和90条长期重复的全部已存响应与导出一致。')
    cell(T[18],0,2,'20,000工时长期研究')
    cell(T[18],2,2,'SimPy每次120个生产截面。Simio按事件推进，到1,200,000分钟导出期末量。')
    cell(T[18],3,2,'历史筛选各10次；本次A/B/C在Simio各30次，SimPy复跑同一批30个归档种子。')
    cell(T[18],4,2,'同平台配对95%区间；独立平台按Welch计算95%差值区间和90%容差筛查。')
    cell(T[18],7,2,'两平台逐次分品种物料、线外/线内、已观察及期末删失、累计费用分解。')
    cell(T[26],6,1,'P00/M1、P12/M3的独立样本等待差异保留。60条共享输入达到逐工件、机床和事件时刻匹配。')
    cell(T[59],7,1,'原一周8×30次对照外，补做长期A/B/C及共享输入重放。两种观察窗与原独立样本判读分别报告。')
    # Attach a small chronological example directly to the rule definition.
    hand=rows(DATA/'M2四次竞争示例.csv')
    an=paragraph(doc,P[56]._p,'表4前示例　同一固定输入的五次连续准入（B，第1次，分钟；轮次0至3）',True)
    an=table(doc,an,['准入时刻','待入P1/P3','轮次前→后','获得空位','机床及派工时刻'],
        [[num(r['minute'],2),r['p1_before']+'/'+r['p3_before'],r['slot_before']+'→'+r['slot_after'],'P'+r['product']+' / #'+r['job'],r['派工机床']+' / '+num(r['派工分钟'],2)] for r in hand],[1,1.05,1.08,1.15,1.6])
    paragraph(doc,an,'竞争时依次由P1、P1、P1、P3补位。202.00分钟时只有P3等位，轮次保持3；207.82分钟双方再竞争，P3取得第四个竞争名额。机床取件独立按派工规则，准入先后与加工先后可以不同。')
    paragraph(doc,P[77]._p,'本次三场景为A（原八台、FIFO）、B（八台，M2竞争补位、全线同类优先）、C（B基础上增购一台M4）。其他站的进站顺序沿用请求先后，同品种候选及无同类时按入缓冲时间、工件号排先后。')
    paragraph(doc,P[94]._p,'本次实跑时分设40与20,000工时工程，并同时核验实验终点及HorizonMin。长期Simio日志90条均为Completed、20,000工时。为保留百万件线外毛坯的到达顺序并减少实体开销，长期文件使用Simio扩展步骤登记到达、作业与维修事件。原图形流程另附，固定输入核对见表11-6。')
    # Original Table 11 was the only baseline table mixing time windows. Replace it with two real Word tables.
    original=T[21]._tbl;anchor=P[97]._p;original.getparent().remove(original)
    short=choose(weekly_formal,场景='P00_Base')
    assert len(short)==40 and len([r for r in wb if r['场景']=='P00' and int(r['重复'])<=10])==40
    hdr=['品种','累计到达','完工','期末线外毛坯','期末线内在制']
    fields=['累计到达','完工','期末线外','期末在制']
    def material(records,platform=False):
        out=[]
        for name in ([('Simio',choose(records,平台='Simio')),('SimPy',choose(records,平台='SimPy'))] if platform else [('',records)]):
            aa=[(p,[avg(choose(name[1],品种=p),k) for k in fields]) for p in ('P1','P2','P3','P4')]
            for p,vals in aa+[('合计',[sum(x[1][j] for x in aa) for j in range(4)])]:
                out.append(([name[0]] if platform else [])+[p]+[num(v) for v in vals])
        return out
    anchor=table(doc,anchor,hdr,material(short))
    anchor=paragraph(doc,anchor,'表11b　长期FIFO基准（空系统、预热0，连续20,000工时，每平台30次，件／次）',True)
    anchor=table(doc,anchor,['平台']+hdr,material(choose(bal,场景='A'),True),[.8,.7,1.3,1.2,1.35,1.05])
    paragraph(doc,anchor,'Simio为新实跑重复1—30；SimPy为历史种子72—101的复跑。逐次逐品种核对到达＝完工＋线外＋线内在制；表内为均值，显示位数可能造成尾差。')
    anchor=paragraph(doc,P[118]._p,'表11-4　一周独立样本的原超差两项（各30次，本次按原始逐次值复算，分钟）',True)
    anchor=table(doc,anchor,['场景／工位','Simio','SimPy','均值差','95%差值区间','90%差值区间','容差±'],
     [[r['方案'].split('_')[0]+'/'+('M1' if 'P00' in r['方案'] else 'M3'),num(r['Simio均值'],2),num(r['SimPy均值'],2),num(r['差值_SimPy减Simio'],2),
       '['+num(r['差值95下限'],2)+', '+num(r['差值95上限'],2)+']','['+num(r['差值90下限'],2)+', '+num(r['差值90上限'],2)+']',num(r['可接受绝对差'],2)] for r in old],[1,.8,.8,.75,1.6,1.6,.8])
    anchor=paragraph(doc,anchor,'表11-5　一周已派工等待分布和期末删失（每次重复先计算，再对30次取均值）',True)
    anchor=table(doc,anchor,['场景／工位','输入及平台','已派件数','均值/分','中位/分','P90/分','零等件数','期末未派件数'],
        [[r['场景']+'/M'+r['工位'],r['样本'].replace('图形流程','独立').replace('原独立种子','独立').replace('共享输入','重放'),*[num(r[k],2) for k in ('dispatch_n','mean','median','p90','zero_wait','censored_n')]] for r in sw],
        [.9,1.15,.83,.85,.85,1.02,.83,1.1])
    anchor=paragraph(doc,anchor,'等待从进入本站缓冲计至派工，立即派工记0，期末仍在缓冲者单列已等年龄；无符合样本记缺测。P00/M1的Simio与原独立SimPy平均每次均有50件未派，期末已等分别为1,962.83与2,047.81分钟。P12/M3两者中位数均为0，90分位分别为14.68与7.59分钟。各品种的派工件数及删失年龄见逐次CSV。')
    anchor=paragraph(doc,anchor,'表11-6　固定输入下的执行核验（本次实跑）',True)
    anchor=table(doc,anchor,['对照范围','输入／样本','核验结果'],[
        ['图形Simio ↔ SimPy','40工时，P00与P12各30组',f"{sum(r['native_events'] for r in ev):,}项逐件事件，差异0"],
        ['图形Simio ↔ Simio日历','40工时，P00、P12、B、C各1组',f"{sum(r['native_events'] for r in cal):,}项准入、派工与加工完成，差异0"],
        ['长期Simio日历 ↔ SimPy','20,000工时，B场景重复1',f"{bx['measure_count']}项累计及期末指标，超出10⁻⁵的有{bx['mismatches']}项"]],[1.7,2,2.3])
    paragraph(doc,anchor,b_shared+'同一时刻不同工件的全局日志次序只要不改变选件和计时，不计为逐件分歧。')
    # Append the three actual long scenarios and the economic ledger after the archived Table 40.
    anchor=paragraph(doc,P[211]._p,'表40a　同条件20,000工时的生产结果（每平台、每场景30次，件／次）',True)
    anchor=table(doc,anchor,['平台/场景','P1','P2','P3','P4','总完工','期末线外','期末在制'],
        [[r['平台']+'/'+r['场景'],*[num(r[k],1) for k in ('P1','P2','P3','P4','Done','External','Wip')]] for r in a],[1.05,1,1,1.08,1,1.25,1.4,.9])
    anchor=paragraph(doc,anchor,'表40b　长期工位状态与跨平台筛查（%为该站台时占比；产量差单位为件）',True)
    sides=[]
    for s in ('A','B','C'):
        z=choose(wc,场景=s,字段='Done')[0];f=scenario('Simio',s);y=scenario('SimPy',s)
        sides.append([s]+[num(f[k],2)+' / '+num(y[k],2) for k in ('M1Blocked','M2Active','M4Active')]+[num(z['SimPy减Simio']),interval(z),z['判读']])
    anchor=table(doc,anchor,['场景','M1阻塞\nSimio / SimPy','M2活动\nSimio / SimPy','M4活动\nSimio / SimPy','总完工差','95%差值区间','90%筛查'],sides,[.65,1.3,1.3,1.3,.85,1.4,.8])
    anchor=paragraph(doc,anchor,f"按运行前设定的标准，三个场景共42项筛查中{flag['区间通过']}项区间完整入带，{flag['均值在带内，精度不足']}项均值在带内但精度不足，{flag['均值超限']}项均值超限。B期末在制的Simio与SimPy均值为{num(g['Simio均值'],2)}和{num(g['SimPy均值'],2)}件，差{num(g['SimPy减Simio'],2)}件，95%区间{interval(g,2)}，预设容差±{num(g['容差半宽'],2)}件。A的P2产量及M1/M3等待、C的期末在制均未达到区间精度。逐指标95%与90%区间、容差和判读见《长期跨平台区间与容差.csv》。")
    anchor=paragraph(doc,anchor,f"B的在制由五站缓冲与机床占用组成。分位置清点，样本平均差绝对值最大的位置为{loc['B期末位置']}，Simio为{num(loc['Simio平均件数'],2)}件，SimPy为{num(loc['SimPy平均件数'],2)}件。此分解定位了独立样本的期末差异；表11-6另核查同一长期输入的期末状态。")
    anchor=paragraph(doc,anchor,'表40c　长期B的准入与派工（每次先计算，再对30次取均值）',True)
    cnt=[]
    for plat in ('Simio','SimPy'):
        for k in ('M2/P1','M2/P3','M1','M3'):
            sub=choose(lw,平台=plat,场景='B',工位或品种=k)
            nc=[r for r in sub if r['期末仍等待者平均已等_分钟']!='']
            cnt.append([plat,k+('准入' if '/' in k else '派工'),num(avg(sub,'已观察样本数')),num(avg(sub,'已观察平均等待_分钟')/60,2),num(avg(sub,'期末仍等待数')),num(avg(nc,'期末仍等待者平均已等_分钟')/60,2) if nc else '—'])
    anchor=table(doc,anchor,['平台','观察对象','已准入/派工件数','已观察平均等候/时','期末仍等待件数','期末平均已等/时'],cnt,[.8,1.15,1.5,1.3,1.35,1.3])
    anchor=paragraph(doc,anchor,'准入从申请M2空位开始，派工从进入本站缓冲开始。期末已等时间只在期末仍有等候者的重复内取均值。末件尚未发生的事件没有完成等待时长。')
    anchor=paragraph(doc,anchor,'表40d　20,000工时的配对增量与累计费用分解（未贴现，每平台30对）',True)
    costrows=[]
    for plat in ('Simio','SimPy'):
        for tag in ('B−A','C−B'):
            dd=pair(plat,tag,'Done');z=money(plat,tag,'扣费和购机款后累计差额增加')
            costrows.append([plat+'/'+tag,num(dd['增量'])+'\n'+interval(dd),*[num(money(plat,tag,k)['均值'],2) for k in ('完工估值增加','运行费增加','期初购机款增加')],num(z['均值'],2)+'\n'+interval(z,2)])
    anchor=table(doc,anchor,['平台／比较','完工增量/件\n[95%区间]','估值增加\n万元','运行费增加\n万元','期初购机款\n万元','累计差额增量/万元\n[95%区间]'],costrows,[1.1,1.85,.9,.95,.95,1.65])
    paragraph(doc,anchor,'以C−B为例，Simio为1,134.77－231.57－50.00＝853.20万元；SimPy为1,133.39－231.22－50.00＝852.17万元。先在同一重复内按元计算差额，再求均值、配对95%区间并换成万元。B−A是补位与同类优先的联合改变，C−B只改变M4台数。')
    doc.core_properties.title='案例22 决策仿真实验设计与运行报告（教师反馈修订版）'
    doc.save(REPORT)
    matrix(bx,flag)
def matrix(bx,flag):
    d=Document();sec=d.sections[0];sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=sec.right_margin=Cm(1.85);sec.top_margin=Cm(1.65);sec.bottom_margin=Cm(1.6)
    p=d.add_paragraph();font(p.add_run('第7组｜案例22'),11,True,'315769')
    p=d.add_paragraph();font(p.add_run('教师意见逐条回应'),21,True,'203843');p.paragraph_format.space_after=Pt(4)
    paragraph(d,None,'邵志芳老师11月24日反馈　　修订日期 2026年12月3日')
    table(d,None,['教师意见','实际改动与结果','报告位置／证据文件','待解决项'],[
     ['长期混产补做Simio验证','在图形流程实现M2竞争时P1、P1、P1、P3轮转，单方准入保留轮次。长期Simio A/B/C各30次达到20,000工时。','第三、五、九、十一节，表4前示例、11-6、40a/b。模型/Case22_M2Quota_20000h.spfx；核验/Simio长期_运行记录.json。','长期筛选中的其他调度、设备配置及实际工厂数据尚未验证。'],
     ['分开时域并清点外等','拆开原表11。分别报告P1–P4到达、完工、线外、线内，长期两平台180次共720行品种守恒；另报期末等待年龄。','第八、十、十三节，表11a、11b、40a/c。实验数据/长期分品种物料核对.csv。','混产B的期末在制点差−13.87件，超过±10.10件；保留独立样本差异。'],
     ['复核M1和无故障M3等待','复算两处原超差，分列零等待、中位数、90分位和右删失。两场景各30次共享输入，504,687项逐件记录匹配。','第十一节，表11-4至11-6。实验数据/一周等待样本构成与分位数.csv、共享输入逐事件差异.json。','独立样本仍超出±10%。共享输入支持受检路径，尚无现场等待分布。'],
     ['统一购机与运行费期间','全部用20,000工时累计元先逐次复算，再换万元。C−B含期初50万元购机款，Simio增加853.20万元，SimPy增加852.17万元。','第七、十三、十四节，表40d。实验数据/经济增量分解.csv、长期逐重复复算.csv。','材料等成本和实际销量未给出，结论限定为案例完工估值。']
    ],[1.05,2.65,2.55,1.75],size=11)
    paragraph(d,None,f"附加检验：对长期B重复1共享全部外生输入，核对{bx['measure_count']}个期末／累计指标，其中{bx['mismatches']}项超过固定输入核对精度。所有数值均可从随附逐次数据复算。")
    d.core_properties.title='教师意见逐条回应';d.save(MATRIX)
if __name__=='__main__':main()
