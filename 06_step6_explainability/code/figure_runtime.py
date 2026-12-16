"""Publication figures from immutable saved labels/ranks. No scientific inference."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
import csv,json,hashlib,math,sys,platform,uuid,zipfile,io,struct,re,xml.etree.ElementTree as ET
csv.field_size_limit(100000000)
PROCS=['P01','P02','P03','P04','CB01','CB03','CB04','LG01','LG04']
POPS=['SOURCE_HELD_OUT','EXTERNAL'];TIERS=['Tier 1','Tier 2','Tier 3','Unassigned']
CLASS={'TIER_1':'Tier 1','TIER_2':'Tier 2','TIER_3':'Tier 3','TIER_NOT_ASSIGNED_INSUFFICIENT_EVIDENCE':'Unassigned'}
CONSTRUCTS={'Age':'Age','Sex_Gender':'Sex/gender','Marital_Status':'Marital status','Compensation':'Compensation','Department':'Department','Job_Role':'Job role','Satisfaction':'Satisfaction','Performance':'Performance'}
COLORS=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9','#6A3D9A','#333333']
MARKERS=['o','s','^','D','v','P','X','*'];DASHES=['-','--','-.',':',(0,(5,1)),(0,(3,1,1,1)),(0,(1,1)),(0,(7,2))]
CACHE={}

def need(ok,reason):
    if not ok:raise ValueError(reason)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def pin(p):p=Path(p);return {'Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size}
def checked(r):
    p=Path(r['Path']);need(p.is_file(),'Exact input missing: '+str(p));key=(str(p),r['SHA256']);sig=(p.stat().st_size,p.stat().st_mtime_ns)
    if CACHE.get(key)!=sig:need(sha(p)==r['SHA256'],'SHA256 mismatch: '+str(p));CACHE[key]=sig
    return p
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def put(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False)
def table(p,rs,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rs for k in r))
    with Path(p).open('x',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rs)
def family_name(x):
    return {'Logistic Regression':'Logistic regression','CatBoost':'CatBoost','LightGBM':'LightGBM'}[x]
def direction_name(m):
    return {'IBM':'IBM','HR_PRIMARY':'HR Primary'}[m['Source_Cohort']]+' → '+{'IBM':'IBM','HR_PRIMARY':'HR Primary'}[m['External_Cohort']]
def display_model(m):return family_name(m['Model_Family'])+' ('+m['Procedure_ID']+')\n'+direction_name(m)+' · '+m['Configuration'].capitalize()
def model_order(m):return (0 if m['Source_Cohort']=='IBM' else 1,0 if m['Configuration']=='STRICT' else 1,{'Logistic Regression':0,'CatBoost':1,'LightGBM':2}[m['Model_Family']])

def start(config,code,project='/content/drive/MyDrive/Step6_Project'):
    root=Path(project);need(root.is_dir(),'Mount Google Drive first: '+str(root));out=root/'10_reports'/('S6_PUBLICATION_FIGURES_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
    for d in ['reports','private','code']:(out/d).mkdir()
    (out/'code/figure_runtime.py').write_text(code,encoding='utf-8');put(out/'Configuration.json',{'Project_Root':str(root),'Settings':config,'Scope':'FIGURE_PRODUCTION_ONLY','Step6_Overall':'OPEN'})
    print('NEW FIGURE RUN:',out);return out

def bind(out):
    out=Path(out);cfg=read(out/'Configuration.json');root=Path(cfg['Project_Root']);c=cfg['Settings'];state={'Common':'FAIL','Figure_1':'NOT RUN','Figure_2':'NOT RUN','Errors':{},'Input_Pins':[]}
    try:
        fbase=root/'09_verification/S6_V6_BLOCKER_CLOSURE_20261203T213148010664Z_4e420041';fp=checked({'Path':str(fbase/'frozen_package/Step6_Freeze_Receipt.json'),'SHA256':c['Freeze_SHA256']});fr=read(fp);sp=fbase/'Step6_v6_FROZEN_PACKAGE.zip.seal.json';seal=read(sp);zp=checked({'Path':str(fbase/'Step6_v6_FROZEN_PACKAGE.zip'),'SHA256':seal['ZIP_SHA256']})
        need(fr['Status']=='FROZEN' and seal['Status']=='COMMITTED_VERIFIED_FROZEN_PACKAGE' and seal['Freeze_Receipt_SHA256']==c['Freeze_SHA256'],'Frozen receipt/seal status differs');state['Input_Pins'] += [pin(fp),pin(sp),pin(zp)]
        with zipfile.ZipFile(zp) as z:
            need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Frozen archive invalid')
            raw=z.read('Step6_Frozen_Package_Inventory.json');need(hashlib.sha256(raw).hexdigest()==seal['Inventory_SHA256'],'Frozen inventory hash differs');inv=json.loads(raw)
            for r in inv['Files']:need(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen member identity differs: '+r['File'])
            need(z.read('Step6_Freeze_Receipt.json')==fp.read_bytes(),'Loose/packaged freeze receipt mismatch')
            official=fr['Frozen_Official_Files'];need(len(official)==7,'Frozen plan and six registers must have seven records')
            for r in official:need(hashlib.sha256(z.read(r['File'])).hexdigest()==r['SHA256'],'Frozen official record differs')
            n=next(r['File'] for r in official if 'Explanation_Experiment_Register' in r['File']);models=list(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'))));metricname=next(r['File'] for r in official if 'Stability_Metric_Register' in r['File']);metricrows=list(csv.DictReader(io.StringIO(z.read(metricname).decode('utf-8-sig'))))
        selected=[m for m in models if m['Included_For_Explanations']=='TRUE' and m['Fit_Scope']=='OUTER_SOURCE_REFIT'];need(len(selected)==135 and {m['Procedure_ID'] for m in selected}==set(PROCS),'Frozen retained outer universe differs')
        representatives={}
        for proc in PROCS:
            mm=[m for m in selected if m['Procedure_ID']==proc];need(len(mm)==15,'Frozen schedule differs for '+proc)
            fields=['Model_Family','Direction','Source_Cohort','External_Cohort','Source_Target','External_Target','Configuration','Constructs_JSON','Compensation_Representation']
            need(all(len({m[k] for m in mm})==1 for k in fields),'Procedure metadata varies within frozen schedule: '+proc)
            representatives[proc]={k:mm[0][k] for k in fields+['Procedure_ID']};family_name(representatives[proc]['Model_Family']);direction_name(representatives[proc])
        order=sorted(PROCS,key=lambda p:model_order(representatives[p]));put(out/'private/Frozen_Outer_Models.json',selected);put(out/'private/Procedure_Display_Metadata.json',{'Order':order,'Procedures':representatives,'Model_Register_Frozen_Member':n,'Freeze':pin(fp)})
        table(out/'Construct_Display_Label_Mapping.csv',[{'Stored_Construct_ID':k,'Display_Label':v,'Color':COLORS[i],'Marker':MARKERS[i],'Definition':'Display mapping only; no scientific variable or rank changed'} for i,(k,v) in enumerate(CONSTRUCTS.items())]);state['Common']='PASS'
    except Exception as e:state['Errors']['Common']=type(e).__name__+': '+str(e);put(out/'reports/Input_Binding.json',state);print('COMMON INPUT BINDING FAILED:',state['Errors']);return state
    try:
        base=root/'07_reliability_tiers'/c['Tier_Run'];tp=checked({'Path':str(base/'reports/Step6_Explanation_Reliability_Tier_Receipt.json'),'SHA256':c['Tier_Receipt_SHA256']});rp=checked({'Path':str(base/'reports/External_Evidence_Recovery_Receipt.json'),'SHA256':c['Recovery_Receipt_SHA256']});tr=read(tp);rr=read(rp)
        need(tr['Tier_Assessment_Complete'] is True and not tr['Failures'],'Successful successor tier receipt is not complete')
        need(rr['Successor_Tier_Receipt']['SHA256']==c['Tier_Receipt_SHA256'],'Recovery/tier receipt link differs');need(rr['Source_Assessments_Preserved_Unchanged']==135 and rr['External_Assessments']==135,'Recovery population coverage differs')
        csvp=checked(tr['Tier_Table']);need(csvp==base/'results/Step6_Explanation_Reliability_Tiers.csv','Tier table points outside exact successful successor');need(rr['Successor_Tier_Table']['SHA256']==tr['Tier_Table']['SHA256'],'Receipt table hashes disagree')
        a=rows(csvp);need(len(a)==270 and len({(r['Procedure'],r['Repetition'],r['Fold'],r['Population']) for r in a})==270,'Tier grain/coverage is not270 distinct outer assessments')
        frozen={m['Fitting_Unit_ID']:m for m in selected}
        for r in a:
            need(r['Unit'] in frozen,'Tier unit absent from frozen register: '+r['Unit']);m=frozen[r['Unit']]
            for k,mk in [('Procedure','Procedure_ID'),('Direction','Direction'),('Configuration','Configuration'),('Source_Target','Source_Target'),('External_Target','External_Target'),('Compensation','Compensation_Representation'),('Fit_Scope','Fit_Scope'),('Repetition','Repetition'),('Fold','Outer_Fold'),('Model_SHA256','Model_Recorded_SHA256')]:need(r[k]==m[mk],'Tier/frozen identity differs: '+r['Unit']+'/'+k)
            need(r['Population'] in POPS and r['Classification'] in CLASS,'Unsupported tier classification/population; cannot label technical failure as insufficient-evidence Unassigned')
            expected={'TIER_1':'1','TIER_2':'2','TIER_3':'3','TIER_NOT_ASSIGNED_INSUFFICIENT_EVIDENCE':''}[r['Classification']];need(r['Assigned_Tier']==expected,'Stored numeric tier/classification disagree')
        counts=Counter((r['Procedure'],r['Population'],CLASS[r['Classification']]) for r in a);plot=[]
        for i,p in enumerate(order):
            m=representatives[p]
            for pop in POPS:
                need(sum(counts[(p,pop,t)] for t in TIERS)==15,'Bar does not total15: '+p+'/'+pop)
                for j,t in enumerate(TIERS):plot.append({'Procedure':p,'Model_Family':m['Model_Family'],'Direction':m['Direction'],'Configuration':m['Configuration'],'Population':pop,'Tier':t,'Count':counts[(p,pop,t)],'Registered_Outer_Refits':15,'Procedure_Order':i,'Population_Order':POPS.index(pop),'Stack_Order':j,'Procedure_Display_Label':display_model(m)})
        totals={pop:{t:sum(counts[(p,pop,t)] for p in PROCS) for t in TIERS} for pop in POPS};need(totals==c['Validation_Targets'],'CSV-derived tier totals differ from supplied validation targets: '+str(totals))
        for pop in POPS:
            previous=next(r for r in rr['Counts_By_Population'] if r['Population']==pop);rc={CLASS[k]:v for k,v in previous['Tier_Counts'].items()};need(all(totals[pop][t]==rc.get(t,0) for t in TIERS),'Recovery receipt population counts differ')
        companion=[]
        for p in order:
            for t in ['Tier 1','Tier 2']:
                n=counts[(p,'EXTERNAL',t)]
                if n:companion.append({'Procedure':p,'Model_Family':representatives[p]['Model_Family'],'Direction':representatives[p]['Direction'],'Configuration':representatives[p]['Configuration'],'External_Assignment':t,'Count':n,'Registered_Outer_Refits':15})
        need(sum(r['Count'] for r in companion if r['External_Assignment']=='Tier 1')==2 and sum(r['Count'] for r in companion if r['External_Assignment']=='Tier 2')==5,'External companion counts do not sum to2/5')
        table(out/'Figure_1_Reliability_After_Transfer_Plot_Data.csv',plot);table(out/'Figure_1_External_Tier1_Tier2_Procedures.csv',companion,fields=['Procedure','Model_Family','Direction','Configuration','External_Assignment','Count','Registered_Outer_Refits']);table(out/'private/Figure_1_Selected_Tier_Records.csv',a);put(out/'private/Tier_Population_Totals.json',totals)
        state['Figure_1']='PASS';state['Figure_1_Selected_Rows']=270;state['Figure_1_Bars']=18;state['Input_Pins'] += [pin(tp),pin(rp),pin(csvp)]
    except Exception as e:state['Figure_1']='FAIL';state['Errors']['Figure_1']=type(e).__name__+': '+str(e)
    try:
        base=root/'06_stability'/c['Stability_Run'];rp=checked({'Path':str(base/'reports/Step6_Stability_Completion_Receipt.json'),'SHA256':c['Stability_Receipt_SHA256']});sr=read(rp);ip=checked(sr['Output_Inventory']);inv=rows(ip);rec=next(r for r in inv if r['Relative_Path']=='results/Step6_Repetition_Overall_Constructs.csv');csvp=checked({'Path':str(base/rec['Relative_Path']),'SHA256':rec['SHA256']});allr=rows(csvp)
        required={'Procedure','Direction','Configuration','Model_Family','Source_Cohort','External_Cohort','Source_Target','External_Target','Level','Repetition','Fold','Fit_Scope','Population','Construct','Rank','Status','Reason'};need(allr and required<=set(allr[0]),'Actual saved rank schema differs: '+str(list(allr[0]) if allr else []))
        level_counts=Counter(r['Level'] for r in allr);need(c['Overall_Level'] in level_counts,'Requested overall level not present in actual saved schema: '+str(level_counts))
        filtered=[r for r in allr if r['Level']==c['Overall_Level'] and r['Repetition']=='0' and r['Fold']=='0' and r['Fit_Scope']=='OUTER_SOURCE_REFIT' and r['Population'] in POPS and r['Procedure'] in PROCS]
        need(len(filtered)==104 and len({(r['Procedure'],r['Population'],r['Construct']) for r in filtered})==104,'Overall rank coverage/unique keys not104')
        undefined_rule=next(r['Undefined_Or_Failure_Rule'] for r in metricrows if r['Metric_ID']=='IMPORTANCE_SHARE');need('ALL_ZERO_IMPORTANCE' in undefined_rule and 'undefined' in undefined_rule,'Frozen undefined-rank handling not verified')
        index={}
        for r in filtered:
            m=representatives[r['Procedure']]
            for k,mk in [('Direction','Direction'),('Configuration','Configuration'),('Model_Family','Model_Family'),('Source_Cohort','Source_Cohort'),('External_Cohort','External_Cohort'),('Source_Target','Source_Target'),('External_Target','External_Target')]:need(r[k]==m[mk],'Overall rank/frozen metadata mismatch: '+r['Procedure']+'/'+k)
            expected=json.loads(m['Constructs_JSON']);need(r['Construct'] in expected and r['Construct'] in CONSTRUCTS,'Unknown or out-of-scope construct')
            if r['Rank']=='':need(r['Status']=='UNDEFINED' and r['Reason']=='ALL_ZERO_IMPORTANCE','Undefined rank not supported by saved reason and frozen rule')
            else:
                d=Decimal(r['Rank']);need(d.is_finite() and Decimal(1)<=d<=Decimal(len(expected)),'Stored rank outside its defined construct range')
            index[(r['Procedure'],r['Population'],r['Construct'])]=r
        plot=[]
        for i,p in enumerate(order):
            m=representatives[p];expected=json.loads(m['Constructs_JSON']);need(len(expected)==(4 if m['Configuration']=='STRICT' else 8),'Frozen construct count differs')
            for construct in expected:
                a=index[(p,'SOURCE_HELD_OUT',construct)];b=index[(p,'EXTERNAL',construct)]
                plot.append({'Procedure':p,'Model_Family':m['Model_Family'],'Direction':m['Direction'],'Configuration':m['Configuration'],'Construct':construct,'Construct_Display_Label':CONSTRUCTS[construct],'Source_Held_Out_Rank':a['Rank'],'External_Rank':b['Rank'],'Source_Rank_Status':a['Status'],'External_Rank_Status':b['Status'],'Source_Undefined_Reason':a['Reason'] if not a['Rank'] else '','External_Undefined_Reason':b['Reason'] if not b['Rank'] else '','Stored_Level':a['Level'],'Procedure_Order':i})
        table(out/'Figure_2_Feature_Rank_Stability_Plot_Data.csv',plot);table(out/'private/Figure_2_Selected_Overall_Rows.csv',filtered)
        selection={'Actual_Columns':list(allr[0]),'Actual_Level_Counts':dict(level_counts),'Filter':"Level == 'OVERALL_EQUAL_THREE_REPETITIONS' AND Repetition == '0' AND Fold == '0' AND Fit_Scope == 'OUTER_SOURCE_REFIT' AND Population IN ['SOURCE_HELD_OUT','EXTERNAL'] AND Procedure IN frozen retained nine procedures",'Selected_Endpoint_Rows':len(filtered),'Plotted_Constructs':len(plot),'Stored_Ranks_Used_Verbatim':True,'Ranks_Recomputed':False,'Frozen_Undefined_Rule':undefined_rule}
        put(out/'reports/Figure_2_Row_Selection.json',selection);print('ACTUAL RANK SCHEMA:',list(allr[0]));print('RANK FILTER:',selection['Filter']);print('RANK COVERAGE:104 endpoints /52 constructs /9 procedures')
        state['Figure_2']='PASS';state['Figure_2_Selected_Endpoints']=104;state['Input_Pins'] += [pin(rp),pin(ip),pin(csvp)]
    except Exception as e:state['Figure_2']='FAIL';state['Errors']['Figure_2']=type(e).__name__+': '+str(e)
    put(out/'reports/Input_Binding.json',state);print('FIGURE INPUT BINDING:',{k:state[k] for k in ['Common','Figure_1','Figure_2','Errors']});return state

def plot_style():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.titlesize':8,'axes.labelsize':8,'xtick.labelsize':7,'ytick.labelsize':7,'legend.fontsize':7.5,'svg.fonttype':'none','pdf.fonttype':42,'ps.fonttype':42,'axes.linewidth':.6,'savefig.dpi':300,'figure.dpi':150,'hatch.linewidth':.35})
    return plt

def export(fig,out,name,text_checks=True):
    fig.canvas.draw();renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height();clipped=[]
    from matplotlib.text import Text
    for item in fig.findobj(match=Text):
        if not item.get_visible() or not item.get_text().strip():continue
        box=item.get_window_extent(renderer)
        if box.width>0 and (box.x0<-.8 or box.y0<-.8 or box.x1>w+.8 or box.y1>h+.8):clipped.append({'Text':item.get_text(),'Bounds':[box.x0,box.y0,box.x1,box.y1]})
    need(not clipped,'Figure has clipped text: '+str(clipped))
    for ext in ['svg','pdf','png']:fig.savefig(out/(name+'.'+ext),format=ext,dpi=300,facecolor='white')
    png=(out/(name+'.png')).read_bytes();need(png[:8]==b'\x89PNG\r\n\x1a\n','PNG invalid');px=struct.unpack('>II',png[16:24]);expected=tuple(int(round(v*300)) for v in fig.get_size_inches());need(all(abs(a-b)<=1 for a,b in zip(px,expected)),'PNG dimensions differ from300dpi fixed-size figure')
    svg=ET.fromstring((out/(name+'.svg')).read_bytes());need(not any(e.tag.rsplit('}',1)[-1]=='image' for e in svg.iter()),'SVG contains raster images')
    pdf=(out/(name+'.pdf')).read_bytes();need(pdf.startswith(b'%PDF') and not re.search(rb'/Subtype\s*/Image\b',pdf),'PDF is invalid or contains raster images');need(b'/FontFile2' in pdf,'PDF TrueType font embedding not verified')
    return {'Status':'PASS','Canvas_Inches':fig.get_size_inches().tolist(),'PNG_Pixels':list(px),'DPI':300,'All_Text_Within_Canvas':True,'PDF_Vector_No_Image_XObjects':True,'PDF_Fonts_Embedded':True,'SVG_XML_Readback':'PASS_VECTOR_NO_IMAGE_NODES','Files':[pin(out/(name+'.'+x)) for x in ['svg','pdf','png']]}

def figure1(out):
    plt=plot_style();out=Path(out);data=rows(out/'Figure_1_Reliability_After_Transfer_Plot_Data.csv');meta=read(out/'private/Procedure_Display_Metadata.json');order=meta['Order'];by={(r['Procedure'],r['Population'],r['Tier']):int(r['Count']) for r in data};fig,ax=plt.subplots(figsize=(7.16,7.4));fig.subplots_adjust(left=.51,right=.98,bottom=.095,top=.89)
    ax.set_xlim(0,15);ax.set_ylim(len(order)-.45,-.55)
    colors=['#0072B2','#E69F00','#CC6677','#EEEEEE'];hatches=['','///','...','xx'];marks=[];texts=[]
    for i,p in enumerate(order):
        m=meta['Procedures'][p]
        for j,pop in enumerate(POPS):
            y=i+(-.16 if j==0 else .16);left=0
            for k,tier in enumerate(TIERS):
                count=by[(p,pop,tier)];patch=ax.barh(y,count,left=left,height=.26,color=colors[k],edgecolor='#222222',linewidth=.35,hatch=hatches[k],zorder=2)[0]
                marks.append({'Procedure':p,'Population':pop,'Tier':tier,'Expected_Count':count,'Rendered_Width':float(patch.get_width()),'Rendered_Left':float(patch.get_x())})
                if count:
                    text=ax.text(left+count/2,y,str(count),ha='center',va='center',fontsize=7.1,color='white' if k==0 else '#111111',zorder=4,bbox={'facecolor':colors[k],'edgecolor':'none','pad':.1});texts.append((text,patch))
                left+=count
            ax.text(-.022,y,'Source-held-out' if j==0 else 'External',transform=ax.get_yaxis_transform(),ha='right',va='center',fontsize=6.8)
        # Procedure titles occupy a separate left column, never over the bars.
        fig.canvas.draw();yy=fig.transFigure.inverted().transform(ax.transData.transform((0,i)))[1]
        fig.text(.018,yy,display_model(m),ha='left',va='center',fontsize=7.5,linespacing=1.35)
        if i<len(order)-1 and (m['Direction'],m['Configuration'])!=(meta['Procedures'][order[i+1]]['Direction'],meta['Procedures'][order[i+1]]['Configuration']):ax.axhline(i+.5,color='#CCCCCC',linewidth=.45,zorder=0)
    ax.set_xlim(0,15);ax.set_ylim(len(order)-.45,-.55);ax.set_xticks([0,3,6,9,12,15]);ax.set_xlabel('Number of outer refits',labelpad=7);ax.set_yticks([]);ax.grid(axis='x',color='#DDDDDD',linewidth=.4,zorder=0)
    for s in ['top','right','left']:ax.spines[s].set_visible(False)
    from matplotlib.patches import Patch
    handles=[Patch(facecolor=colors[i],edgecolor='#222222',linewidth=.4,hatch=hatches[i],label=t) for i,t in enumerate(TIERS)]
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.60,.957),ncol=4,frameon=False,handlelength=1.7,columnspacing=1.3)
    fig.suptitle('Reliability tiers before and after transfer',fontsize=9.5,y=.991)
    fig.canvas.draw();renderer=fig.canvas.get_renderer()
    for text,patch in texts:
        box=text.get_window_extent(renderer);pb=patch.get_window_extent(renderer);need(box.width<pb.width and box.height<pb.height+1,'Direct count label does not fit its segment; cannot obscure a one-refit segment')
    need(len(marks)==72 and all(m['Expected_Count']==m['Rendered_Width'] for m in marks),'Rendered bar segment widths differ from saved plot data')
    table(out/'reports/Figure_1_Rendered_Bar_Readback.csv',marks);result=export(fig,out,'Figure_1_Reliability_After_Transfer');plt.close(fig);return result

def figure2(out):
    plt=plot_style();out=Path(out);data=rows(out/'Figure_2_Feature_Rank_Stability_Plot_Data.csv');meta=read(out/'private/Procedure_Display_Metadata.json')
    import textwrap
    missing_notes=[]
    for p in meta['Order']:
        for pop,col in [('source','Source_Held_Out_Rank'),('external','External_Rank')]:
            names=[r['Construct_Display_Label'] for r in data if r['Procedure']==p and not r[col]]
            if names:missing_notes.extend(textwrap.wrap(p+' '+pop+' rank unavailable: '+', '.join(names)+'.',width=115))
    extra=.15+.13*len(missing_notes) if missing_notes else 0.;height_inches=10+extra
    yfig=lambda v:(v*10+extra)/height_inches
    fig=plt.figure(figsize=(7.16,height_inches));fig.suptitle('Construct-rank stability across transfer',fontsize=9.5,y=yfig(.991));fig.text(.07,yfig(.951),'1 = most important',fontsize=8);fig.text(.07,yfig(.917),'Strict · four constructs',fontsize=9,fontweight='bold');fig.text(.07,yfig(.502),'Expanded · eight constructs',fontsize=9,fontweight='bold');endpoints=[];undefined=[]
    if missing_notes:fig.text(.07,(extra-.04)/height_inches,'\n'.join(missing_notes),fontsize=6.8,va='top',linespacing=1.2)
    for config in ['STRICT','EXPANDED']:
        procs=[p for p in meta['Order'] if meta['Procedures'][p]['Configuration']==config];ncols=3 if config=='STRICT' else 2
        for i,p in enumerate(procs):
            row,col=divmod(i,ncols);left=[.09,.40,.71][col] if config=='STRICT' else [.10,.57][col];bottom=([.745,.555] if config=='STRICT' else [.335,.145])[row];width=.23 if config=='STRICT' else .35;height=.13 if config=='STRICT' else .125;ax=fig.add_axes([left,yfig(bottom),width,height*10/height_inches]);rr=[r for r in data if r['Procedure']==p];d=4 if config=='STRICT' else 8
            need(len(rr)==d,'Panel construct coverage differs');observed_ticks=set(range(1,d+1));notes=[];ties=[Counter(),Counter()]
            for r in rr:
                k=list(CONSTRUCTS).index(r['Construct']);vals=[float(r['Source_Held_Out_Rank']) if r['Source_Held_Out_Rank'] else None,float(r['External_Rank']) if r['External_Rank'] else None];x=[j for j,v in enumerate(vals) if v is not None];y=[vals[j] for j in x]
                for j,v in enumerate(vals):
                    if v is None:
                        reason=r['Source_Undefined_Reason'] if j==0 else r['External_Undefined_Reason'];notes.append(CONSTRUCTS[r['Construct']]+(' S: N/A' if j==0 else ' E: N/A'));undefined.append({'Procedure':p,'Construct':r['Construct'],'Population':POPS[j],'Reason':reason})
                    else:observed_ticks.add(v);ties[j][v]+=1
                if len(x)==2:
                    line=ax.plot(x,y,color=COLORS[k],linestyle=DASHES[k],linewidth=.9,marker=MARKERS[k],markersize=3.8,markerfacecolor='white',markeredgewidth=.8,zorder=3)[0];xy=line.get_xydata();need([float(v) for v in xy[:,1]]==y,'Rendered ranks differ from saved endpoint values')
                elif len(x)==1:
                    line=ax.plot(x,y,color=COLORS[k],linestyle='none',marker=MARKERS[k],markersize=3.8,markerfacecolor='white',markeredgewidth=.8)[0];need([float(v) for v in line.get_ydata()]==y,'Single defined endpoint differs from saved rank')
                for j in [0,1]:endpoints.append({'Procedure':p,'Construct':r['Construct'],'Population':POPS[j],'Saved_Rank_String':r['Source_Held_Out_Rank'] if j==0 else r['External_Rank'],'Rendered_Rank':str(vals[j]) if vals[j] is not None else '','Status':'EXACT_SAVED_VALUE' if vals[j] is not None else 'EXPLICIT_UNDEFINED_FIGURE_NOTE'})
            ax.set_xlim(-.35,1.35);ax.set_ylim(d+.35,.65);ax.set_xticks([0,1],['Source\nheld-out','External']);ax.set_yticks(sorted(observed_ticks));ax.tick_params(axis='both',labelsize=6.8,length=2,width=.5);ax.grid(axis='y',linewidth=.35,color='#DDDDDD');ax.set_title(display_model(meta['Procedures'][p]),fontsize=7.2,pad=6,linespacing=1.25)
            for s in ['top','right','bottom']:ax.spines[s].set_visible(False)
            for j in [0,1]:
                for rank,n in ties[j].items():
                    if n>1:ax.annotate(str(n)+' tied',xy=(j,rank),xytext=(-5 if j==0 else 5,0),textcoords='offset points',ha='right' if j==0 else 'left',va='center',fontsize=5.8,color='#444444')
    from matplotlib.lines import Line2D
    handles=[Line2D([0],[0],color=COLORS[i],linestyle=DASHES[i],marker=MARKERS[i],markersize=4,markerfacecolor='white',linewidth=.9,label=label) for i,label in enumerate(CONSTRUCTS.values())]
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.52,yfig(.024)),ncol=4,frameon=False,columnspacing=1.35,handlelength=2.0,fontsize=7.4)
    need(len(endpoints)==104,'Rendered endpoint count differs from104');table(out/'reports/Figure_2_Rendered_Endpoint_Readback.csv',endpoints);table(out/'reports/Figure_2_Undefined_Rank_Notes.csv',undefined,fields=['Procedure','Construct','Population','Reason']);result=export(fig,out,'Figure_2_Feature_Rank_Stability');result['Undefined_Endpoints']=len(undefined);plt.close(fig);return result

def draw(out):
    out=Path(out);b=read(out/'reports/Input_Binding.json');results={}
    for ref in b['Input_Pins']:checked(ref)
    import matplotlib
    put(out/'reports/Figure_Environment.json',{'Python':sys.version,'Matplotlib':matplotlib.__version__,'Platform':platform.platform(),'Inference_Environment_Modified':False,'Dependencies_Installed_By_Code':False})
    for number,fn in [('Figure_1',figure1),('Figure_2',figure2)]:
        if b[number]!='PASS':results[number]={'Status':'NOT RUN','Reason':b['Errors'].get(number,'Input binding failed')};continue
        try:results[number]=fn(out)
        except Exception as e:results[number]={'Status':'FAIL','Reason':type(e).__name__+': '+str(e)}
    caption1='Figure 1. Reliability tiers for source-held-out and external assessments of nine transfer procedures. Each bar counts 15 overlapping outer refits, not employees or independent studies. Tier 1 indicates stronger retrospective descriptive support, not deployment readiness; Tier 2 is diagnostic only, and Tier 3 is unreliable for employee-level interpretation. Unassigned denotes insufficient evidence for a frozen criterion and is not Tier 3.'
    caption2='Figure 2. Saved overall source-held-out and external construct ranks, separated into Strict (four constructs) and Expanded (eight constructs) panels. Lines connect the same construct’s ranks in two populations, not individual employees; rank 1 is most important. Stored ties and fractional ranks are retained. Similar rankings describe model reliance and do not establish accurate external prediction, causality or suitability for employee-level decisions.'
    if results.get('Figure_2',{}).get('Undefined_Endpoints'):caption2+=' Undefined endpoints are identified in figure notes and are not placed at an invented rank.'
    (out/'Step6_Figure_Captions.md').write_text(caption1+'\n\n'+caption2+'\n',encoding='utf-8');put(out/'reports/Render_Verification.json',results);print('RENDER CHECKS:',{k:v['Status'] for k,v in results.items()});return results

def finish(out):
    out=Path(out);b=read(out/'reports/Input_Binding.json');render=read(out/'reports/Render_Verification.json');checks=[]
    def check(k,ok,why):checks.append({'Check_ID':k,'Status':'PASS' if ok else 'FAIL','Reason':why})
    for ref in b['Input_Pins']:checked(ref)
    for n in ['Figure_1','Figure_2']:check(n+'_BOUND_AND_RENDERED',b[n]=='PASS' and render[n]['Status']=='PASS',b['Errors'].get(n,render[n].get('Reason','Exact input binding and rendered export checks')))
    if render['Figure_1']['Status']=='PASS':
        data=rows(out/'Figure_1_Reliability_After_Transfer_Plot_Data.csv');marks=rows(out/'reports/Figure_1_Rendered_Bar_Readback.csv');expected={(r['Procedure'],r['Population'],r['Tier']):int(r['Count']) for r in data};actual={(r['Procedure'],r['Population'],r['Tier']):float(r['Rendered_Width']) for r in marks};check('BAR_PLOT_DATA_READBACK',expected==actual and len(expected)==72,'Every exported plot-data count equals its rendered segment width')
        original=rows(out/'private/Figure_1_Selected_Tier_Records.csv');counts=Counter((r['Procedure'],r['Population'],CLASS[r['Classification']]) for r in original);check('BAR_COUNTS_MATCH_SELECTED_RECORDS',all(counts[k]==v for k,v in expected.items()),'Counts derived from saved labels; validation targets never used to draw bars')
    if render['Figure_2']['Status']=='PASS':
        data=rows(out/'Figure_2_Feature_Rank_Stability_Plot_Data.csv');marks=rows(out/'reports/Figure_2_Rendered_Endpoint_Readback.csv');index={(r['Procedure'],r['Construct'],p):r[k] for r in data for p,k in [('SOURCE_HELD_OUT','Source_Held_Out_Rank'),('EXTERNAL','External_Rank')]};original=rows(out/'private/Figure_2_Selected_Overall_Rows.csv');saved={(r['Procedure'],r['Construct'],r['Population']):r['Rank'] for r in original};check('RANK_CSV_MATCHES_STORED_STRINGS',index==saved,'No reranking, rounding, tie breaking or missing-value imputation')
        check('RANK_ENDPOINTS_READBACK',len(marks)==104 and all(index[(r['Procedure'],r['Construct'],r['Population'])]==r['Saved_Rank_String'] and (not r['Saved_Rank_String'] or float(r['Saved_Rank_String'])==float(r['Rendered_Rank'])) for r in marks),'Every plotted endpoint matches its stored rank exactly')
    complete=all(r['Status']=='PASS' for r in checks);table(out/'reports/Step6_Figure_Verification_Report.csv',checks)
    inv=[{'Relative_Path':str(p.relative_to(out)).replace('\\','/'),'SHA256':sha(p),'Bytes':p.stat().st_size} for p in sorted(out.rglob('*')) if p.is_file()];table(out/'reports/Step6_Figure_Output_Inventory.csv',inv)
    result={'Run_ID':out.name,'Figure_Production_Complete':complete,'Step6_Overall':'OPEN','Status':'FIGURE_PRODUCTION_COMPLETE' if complete else 'FIGURE_PRODUCTION_INCOMPLETE','Input_Pins':b['Input_Pins'],'Input_Binding_Errors':b['Errors'],'Figure_Statuses':render,'Verification_Report':pin(out/'reports/Step6_Figure_Verification_Report.csv'),'Output_Inventory':pin(out/'reports/Step6_Figure_Output_Inventory.csv'),'Exact_Output_Folder':str(out),'Models_Fitted':0,'SHAP_Generated':False,'Tiers_Recalculated':False,'Ranks_Recalculated':False,'Frozen_Results_Modified':False,'Local_Cases_Selected':False,'Domain_Classifier_Trained':False,'Limitations':['Overlapping refits are descriptive, not independent studies or employee counts.','Similar construct ranks do not demonstrate predictive reliability or causality.','Figures retain existing tier/rank definitions and unavailable evidence; no scientific reassessment.','Layout acceptance uses rendered text-bounds, mark readback and vector/raster export checks; final journal placement should retain readable size.'],'Failures':[r for r in checks if r['Status']!='PASS']}
    p=out/'reports/Step6_Figure_Production_Receipt.json';result['Receipt_Path']=str(p);put(p,result)
    print('FIGURE PRODUCTION COMPLETE:',complete,'; STEP6 OVERALL: OPEN');print('EXACT OUTPUT FOLDER:',out);print('RECEIPT:',p,'\nRECEIPT SHA256:',sha(p))
    if (out/'private/Tier_Population_Totals.json').is_file():print('SOURCE/EXTERNAL TIER TOTALS:',read(out/'private/Tier_Population_Totals.json'))
    if (out/'reports/Figure_2_Row_Selection.json').is_file():print('RANK COVERAGE/FILTER:',read(out/'reports/Figure_2_Row_Selection.json'))
    print('LIMITATIONS:',result['Limitations'])
    if b['Errors']:print('EXACT INPUT ISSUES:',b['Errors'])
    return result
