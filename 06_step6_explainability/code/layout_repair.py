"""Layout-only successor; immutable134-case lock,83 byte-reused cases,51 repairs."""
from pathlib import Path
from collections import Counter
import csv,json,hashlib,math,types,uuid,shutil,sys,platform,io,re,textwrap
PARENT='S6_LOCAL_CASES_20261206T192910530189Z_8fb25de2'
PARENT_SHA='cb33870a3f32e4c06456c24e4c99b5c88bc0775e9589808291ab5c35fe07a240'
FREEZE='a51f2f7dbbc991ffec127460312d847bf480c4b71581756c37fe52b3929e6ac7'

def need(ok,why):
    if not ok:raise ValueError(why)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def check(ref):
    p=Path(ref['Path']);need(p.is_file() and sha(p)==ref['SHA256'],'Required exact file missing or SHA256 differs: '+str(p));return p
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def report_cases(verification,selected):
    case_reports={}
    for r in verification:
        match=re.fullmatch(r'(LC\d+)_EXPLANATION_AND_FIGURE',r['Check_ID'])
        if match:need(match[1] not in case_reports,'Duplicate case verification row');case_reports[match[1]]=r
    need(set(case_reports)=={a['Case_Code'] for a in selected},'Saved case verification rows differ from lock')
    failed=sorted([code for code,r in case_reports.items() if r['Status']=='FAIL'],key=lambda s:int(s[2:]));passed=sorted([code for code,r in case_reports.items() if r['Status']=='PASS'],key=lambda s:int(s[2:]));need(len(failed)==51 and len(passed)==83,'Saved verification report not51 failed/83 passing')
    need(all(any(word in case_reports[code]['Reason'].lower() for word in ['canvas','clipping','layout']) for code in failed),'A failed case is not documented as a layout failure; stop layout-only repair')
    return case_reports,failed,passed

def start(project,code,resume=None):
    root=Path(project);parent=root/'10_reports'/PARENT;rp=check({'Path':str(parent/'reports/Targeted_Recovery_Completion_Receipt.json'),'SHA256':PARENT_SHA});rec=read(rp);mainpath=check(rec['Successor_Reporting_Receipt']);main=read(mainpath);ip=check(main['Inventory']);inv=rows(ip);index={r['Relative_Path']:r for r in inv}
    if resume:
        resumed=Path(resume);need(resumed.resolve()!=parent.resolve(),'Never resume into the original parent run')
        marker=resumed/'reports/Layout_Only_Binding.json';repair_code=resumed/'code/layout_repair.py';need(marker.is_file() and repair_code.is_file(),'Resume must name an already bound v4 layout-only successor, not an earlier run')
        need(read(marker)['Parent_Receipt']['SHA256']==PARENT_SHA and repair_code.read_text(encoding='utf-8')==code,'Resume parent or layout-only code differs')
    def saved(rel):
        need(rel in index,'Exact parent inventory row absent: '+rel);return check({'Path':str(parent/rel),'SHA256':index[rel]['SHA256']})
    sourcepath=saved('code/local_case_runtime.py');source=sourcepath.read_text(encoding='utf-8');lockpath=check(main['Selection_Lock']);lock=read(lockpath);need(lock['Freeze_SHA256']==FREEZE and lock['Code_SHA256']==sha(sourcepath),'Parent lock/frozen/code identity differs');need(rec['Successor_Selection_Lock']['SHA256']==sha(lockpath),'Targeted receipt/selection lock differs')
    S=types.ModuleType('verified_local_case_parent_helpers');exec(compile(source,str(sourcepath),'exec'),S.__dict__)
    # No selection or model-execution function is called. The original helper
    # bind rechecks frozen and saved-evidence identities only.
    c=S.begin(project,source,resume);c=S.bind(c)
    need(c['Ready'],'Frozen/saved evidence binding failed: '+c.get('Binding_Error','unknown'))
    for p in [rp,mainpath,ip,sourcepath,lockpath]:S.checked(c,S.pin(p))
    for i,row in enumerate(inv,1):
        p=(parent/row['Relative_Path']).resolve();need(p.is_relative_to(parent.resolve()),'Parent inventory path escapes run');S.checked(c,{'Path':str(p),'SHA256':row['SHA256']})
        if i%200==0:print('PARENT PRESERVATION HASH CHECK:',i,'/',len(inv),flush=True)
    for ref in lock['Input_Pins']+list(lock['Outputs'].values()):S.checked(c,ref)
    selected=S.read(check(lock['Outputs']['Selections']));coverage=S.rows(check(lock['Outputs']['Slots']));verification=S.rows(check(main['Verification_Report']));finalcov=S.rows(check(main['Slot_Coverage']));frozen={r['Case_Slot_ID']:r for r in c['Slots']}
    need(len(selected)==134 and len({a['Case_Code'] for a in selected})==134,'Parent selections not134 unique codes');need(len(coverage)==len(finalcov)==len(frozen)==176,'Slot universe not176');need(sum(r['Status']=='UNAVAILABLE_NO_ELIGIBLE_CASE' for r in coverage)==42,'Parent legitimate empty count not42');need(sum(r['Status']=='SELECTED_LOCKED' for r in coverage)==134,'Parent selected coverage not134');need(not any(r['Status'].startswith('BLOCKED') for r in coverage),'Parent has a non-layout selection blocker')
    for a in selected:need(a['Slot']==frozen[a['Slot']['Case_Slot_ID']],'Locked slot differs from frozen v6')
    case_reports,failed,passed=report_cases(verification,selected)
    checkpoints={}
    for a in selected:
        code0=a['Case_Code'];p=saved('private/CASE_CHECKPOINT_'+code0+'.json');q=S.read(p);need(q['Lock_SHA256']==sha(lockpath),'Case checkpoint uses a different selection lock');need(q['Check']['Status']==case_reports[code0]['Status'],'Checkpoint/report case status differs');checkpoints[code0]={'Path':p,'Data':q}
    for name,value in [('code/layout_repair.py',code)]:
        p=c['Out']/name
        if p.exists():need(p.read_text(encoding='utf-8')==value,'Resume layout-repair code differs')
        else:p.write_text(value,encoding='utf-8')
    # Copy the existing lock bytes, not a replacement selection or new allocation.
    snapshot=c['Out']/'private/Selection_Lock_SNAPSHOT.json'
    if not snapshot.exists():shutil.copyfile(lockpath,snapshot)
    need(sha(snapshot)==sha(lockpath),'Selection snapshot changed')
    c.update(Lock=lock,Lock_Pin=S.pin(lockpath),Selected=selected,Slots_Coverage=coverage)
    ctx={'S':S,'C':c,'Parent':parent,'Parent_Receipt':S.pin(rp),'Parent_Main':main,'Parent_Inventory':S.pin(ip),'Parent_Files':[{'Path':str(parent/r['Relative_Path']),'SHA256':r['SHA256']} for r in inv],'Parent_Selections':selected,'Parent_Coverage':coverage,'Case_Reports':case_reports,'Failed':failed,'Passed':passed,'Checkpoints':checkpoints,'Input_Pins_Parent':list(c['Pins'].values())}
    p=c['Out']/'reports/Layout_Only_Binding.json'
    if not p.exists():S.put(p,{'Parent_Receipt':S.pin(rp),'Parent_Report':main['Verification_Report'],'Exact_Selection_Lock':S.pin(lockpath),'Selected_Slots':134,'Unavailable_Slots':42,'Failed_Case_Codes_Derived_From_Report':failed,'Verified_Case_Codes_To_Reuse':passed,'Selection_Performed':False,'Parent_Inventory':S.pin(ip),'Scope':'LAYOUT_ONLY_51_CASES','Scientific_Tolerances':c['Settings']['SHAP_Residual_Tolerance']})
    print('LAYOUT-ONLY SUCCESSOR:',c['Out']);print('Bound134 locked selections,42 legitimate empty slots,83 passing outputs and51 layout failures.');return ctx

def artist_audit(fig,redraw=True,drawn_ids=None):
    """Identify all visible text AND which artists actually received draw()."""
    from matplotlib.text import Text,Annotation
    seen=set() if drawn_ids is None else drawn_ids;original=Text.draw
    def tracked(self,renderer,*args,**kwargs):
        if self.get_visible() and self.get_text().strip():seen.add(id(self))
        return original(self,renderer,*args,**kwargs)
    if redraw:
        Text.draw=tracked
        try:fig.canvas.draw()
        finally:Text.draw=original
    renderer=fig.canvas.get_renderer();w,h=fig.canvas.get_width_height();owners={}
    for i,ax in enumerate(fig.axes):
        for axisname,axis in [('X',ax.xaxis),('Y',ax.yaxis)]:
            for which in ['major','minor']:
                for j,tick in enumerate(getattr(axis,which+'Ticks')):
                    for labelname in ['label1','label2']:
                        label=getattr(tick,labelname);owners[id(label)]={'Artist_Type':axisname+'_'+which.upper()+'_TICK_LABEL','Artist_ID':f'axes[{i}].{axisname.lower()}axis.{which}[{j}].{labelname}','Tick_Position':float(tick.get_loc()),'Axis_Limits':list(ax.get_xlim() if axisname=='X' else ax.get_ylim())}
            for name,text in [('axis_label',axis.label),('offset_text',axis.get_offset_text())]:owners[id(text)]={'Artist_Type':axisname+'_'+name.upper(),'Artist_ID':f'axes[{i}].{axisname.lower()}axis.{name}'}
        for j,text in enumerate(ax.texts):owners[id(text)]={'Artist_Type':'ANNOTATION' if isinstance(text,Annotation) else 'DATA_OR_AXES_ANNOTATION','Artist_ID':f'axes[{i}].texts[{j}]'}
        owners[id(ax.title)]={'Artist_Type':'AXES_TITLE','Artist_ID':f'axes[{i}].title'}
    for i,text in enumerate(fig.texts):owners[id(text)]={'Artist_Type':'FIGURE_ANNOTATION_OR_TITLE','Artist_ID':f'figure.texts[{i}]'}
    result=[]
    for text in fig.findobj(match=Text):
        if not text.get_visible() or not text.get_text().strip():continue
        box=text.get_window_extent(renderer);outside=bool(box.width>0 and (box.x0<-.8 or box.y0<-.8 or box.x1>w+.8 or box.y1>h+.8))
        result.append({**owners.get(id(text),{'Artist_Type':'OTHER_TEXT','Artist_ID':'other_text'}),'Text':text.get_text(),'Visible_Flag':True,'Actually_Drawn_This_Canvas':id(text) in seen,'Outside_Canvas':outside,'Bounds_Pixels':[float(box.x0),float(box.y0),float(box.x1),float(box.y1)],'Canvas_Pixels':[w,h],'Canvas_Inches':fig.get_size_inches().tolist(),'DPI':fig.dpi})
    return result

def loaded_case(ctx,code):
    S=ctx['S'];c=ctx['C'];a=next(a for a in c['Selected'] if a['Case_Code']==code);case,cc,ref=S.get_explanation(c,a);parent=ctx['Checkpoints'][code]['Data'];need(parent['Private_Trace']['Explanation_Reference'] is not None,'Parent failed before saving its original explanation identity; not a layout-only case');need(ref['Path']==parent['Private_Trace']['Explanation_Reference']['Path'] and ref['SHA256']==parent['Private_Trace']['Explanation_Reference']['SHA256'],'Original case/explanation identity differs');need(case['Saved_Calibrated_Probability']==a['Candidate']['Probability'] and case['Source_Selected_Threshold']==a['Candidate']['Threshold'],'Locked scientific values changed');return a,case,cc,ref

def probe_original(ctx,code,case,cc):
    """Reproduce the parent layout without exporting/overwriting its artwork."""
    S=ctx['S'];out=ctx['C']['Out'];folder=out/'private/first_case_diagnostic';folder.mkdir(exist_ok=True);snapshot={};old_export=S.export_figure;strict=S._strict_export
    class ProbeFinished(Exception):pass
    def capture(fig,unused,name):
        native_reason=''
        def diagnostic_strict(fig,unused_folder,name):
            # Run the actual original strict checker unchanged. Trace its exact
            # failing instant before raising, without a second diagnostic draw.
            from matplotlib.text import Text
            seen=set();old_draw=Text.draw;old_need=S.need
            def traced_draw(self,renderer,*args,**kwargs):
                if self.get_visible() and self.get_text().strip():seen.add(id(self))
                return old_draw(self,renderer,*args,**kwargs)
            def traced_need(ok,message):
                if not ok and 'clipping' in message.lower():
                    try:snapshot['At_Exact_Original_Strict_Failure']=artist_audit(fig,redraw=False,drawn_ids=seen)
                    except Exception as e:snapshot['Exact_Failure_Trace_Error']=str(e)
                return old_need(ok,message)
            native=folder/'Native_Export_Diagnostic';native.mkdir(exist_ok=True);Text.draw=traced_draw;S.need=traced_need
            try:return strict(fig,native,name)
            finally:Text.draw=old_draw;S.need=old_need
        S._strict_export=diagnostic_strict
        try:old_export(fig,folder,name)
        except Exception as e:native_reason=type(e).__name__+': '+str(e)
        finally:S._strict_export=strict
        audit=snapshot.get('At_Exact_Original_Strict_Failure') or artist_audit(fig);snapshot.update(Case_Code=code,Recorded_Parent_Failure=ctx['Case_Reports'][code]['Reason'],Reproduced_Original_Failure=native_reason,Original_Strict_Check_Disabled=False,Text_Artists=audit,Outside_Artists=[a for a in audit if a['Outside_Canvas']]);fig.savefig(folder/'Original_Layout_Diagnostic.png',dpi=300,facecolor='white');raise ProbeFinished()
    S.export_figure=capture
    try:
        try:S.plot_case(ctx['C'],case,cc,folder)
        except ProbeFinished:pass
    finally:S.export_figure=old_export;S._strict_export=strict
    need(snapshot,'Could not construct the original first-case layout')
    if not snapshot['Outside_Artists']:
        text=ctx['Case_Reports'][code]['Reason'];marker='Waterfall layout still exceeds canvas: '
        if marker in text:
            saved=json.loads(text.split(marker,1)[1]);matched=[]
            for r in saved:
                possibilities=[a for a in snapshot['Text_Artists'] if a['Text']==r['Text']]
                if len(possibilities)>1:possibilities=[a for a in possibilities if max(abs(x-y) for x,y in zip(a['Bounds_Pixels'],r['Bounds']))<=.8]
                need(len(possibilities)==1,'Saved outside-text identity is ambiguous in the current renderer; stop first-case gate')
                for a in possibilities:matched.append({**a,'Recorded_Outside_Bounds_Pixels':r['Bounds'],'Evidence_Basis':'SAVED_PARENT_FAILURE; current reproduction no longer outside'})
            snapshot['Recorded_Outside_Artists_Matched']=matched
            need(matched,'Recorded out-of-canvas artist could not be identified in current layout')
        else:raise ValueError('Original failure not reproduced and exact recorded artist is unavailable; stop first-case gate')
    S.put(folder/'Exact_Artist_Diagnosis.json',snapshot)
    print('FIRST FAILED FIGURE:',code)
    for a in snapshot['Outside_Artists'] or snapshot.get('Recorded_Outside_Artists_Matched',[]):print(json.dumps(a,ensure_ascii=False))
    return snapshot

def render_fixed(ctx,case,cc,folder):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import FixedLocator,MaxNLocator,NullLocator,ScalarFormatter
    S=ctx['S'];values=[float(r['Signed_Contribution']) for r in cc];baseline=float(case['Baseline_Raw_Margin']);raw=float(case['Final_Raw_Margin']);n=len(values);need(n in [4,8],'Unexpected registered construct count');audit=[];before=set(plt.get_fignums());folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
    try:
        with plt.rc_context({'font.family':'DejaVu Sans','font.size':8,'font.weight':'normal','xtick.labelsize':7,'ytick.labelsize':8,'figure.facecolor':'white','axes.facecolor':'white','text.color':'#111111','axes.labelcolor':'#111111','xtick.color':'#222222','ytick.color':'#222222','axes.edgecolor':'#333333','figure.autolayout':False,'figure.constrained_layout.use':False,'savefig.bbox':None,'pdf.fonttype':42,'svg.fonttype':'none','hatch.linewidth':.45}):
            fig,ax=plt.subplots(figsize=(7.16,5.4 if n==4 else 6.6),dpi=300);fig.subplots_adjust(left=.25,right=.83,bottom=.22,top=.71);labels=['Baseline']+[r['Construct_Label'] for r in cc]+['Final raw score'];running=baseline;ends=[0.,baseline,raw]
            for i,label in enumerate(labels):
                if i==0:start=0.;value=baseline
                elif i==n+1:start=0.;value=raw
                else:start=baseline+sum(values[:i-1]);value=values[i-1]
                end=start+value;ends.extend([start,end]);total=i in [0,n+1];patch=Rectangle((start,i-.30),value,.60,facecolor='#555555' if total else '#0072B2' if value>=0 else '#D55E00',edgecolor='#333333',linewidth=.4,hatch='' if total or value>=0 else '///');ax.add_patch(patch)
                need(float(patch.get_width())==value,'Rendered contribution width differs from saved scientific value');ax.text(1.035,i,format(value,'.4f') if total else format(value,'+.4f'),transform=ax.get_yaxis_transform(),ha='left',va='center',fontsize=7.3)
                if i<n+1:ax.plot([end,end],[i+.30,i+.70],color='#AAAAAA',linestyle='--',linewidth=.6)
                audit.append({'Case_Code':case['Case_Code'],'Component':label,'Signed_Value':value,'Rendered_Start':start,'Rendered_Width':float(patch.get_width()),'Units':'raw margin'})
            lo=min(ends);hi=max(ends);span=max(hi-lo,1.0);lo-=.07*span;hi+=.07*span;ax.set_xlim(lo,hi);ax.set_ylim(n+1.5,-.6);ax.set_yticks(range(n+2),labels)
            # Keep only real axis-view tick positions, then rebuild tick artists.
            # Required in-view labels are retained; stale/out-of-view cached tick
            # artists are not allowed to masquerade as drawn labels in the gate.
            ticks=[float(t) for t in MaxNLocator(nbins=5).tick_values(lo,hi) if lo<=t<=hi]
            if not ticks:ticks=[lo,hi]
            ax.xaxis.set_major_locator(FixedLocator(ticks));ax.xaxis.set_minor_locator(NullLocator());ax.yaxis.set_minor_locator(NullLocator());ax.xaxis.reset_ticks();ax.yaxis.reset_ticks();ax.tick_params(axis='x',labelsize=7);ax.tick_params(axis='y',labelsize=8)
            formatter=ScalarFormatter(useOffset=False);formatter.set_powerlimits((-3,4));ax.xaxis.set_major_formatter(formatter);ax.xaxis.get_offset_text().set_fontsize(7);ax.axvline(0,color='#BBBBBB',linewidth=.6);ax.grid(axis='x',color='#E5E5E5',linewidth=.35);ax.set_axisbelow(True)
            for side in ['top','right','left']:ax.spines[side].set_visible(False)
            ax.set_xlabel('Positive-class raw margin\n(signed contributions, not probability changes)',fontsize=8,labelpad=8);ax.text(1.035,1.025,'Raw units',transform=ax.transAxes,fontsize=7,ha='left')
            title=case['Case_Code']+' · '+case['Procedure']+' · '+case['Transfer_Direction'];tier='Tier '+case['Tier'] if case['Tier'] else 'No matching numerical tier';diagnostic=' · diagnostic only' if case['Tier'] in ['','2','3'] else '';subtitle=case['Population'].replace('_',' ').title()+' · '+case['Case_Category']+' · '+tier+diagnostic;probability='Saved calibrated probability = '+format(float(case['Saved_Calibrated_Probability']),'.4f')+'; source-selected threshold = '+format(float(case['Source_Selected_Threshold']),'.4f')+' (positive if ≥ threshold)'
            fig.suptitle(title,fontsize=10,y=.97);fig.text(.5,.895,textwrap.fill(subtitle,width=93),ha='center',va='center',fontsize=8.5);fig.text(.5,.815,textwrap.fill(probability,width=97),ha='center',va='center',fontsize=8);fig.text(.5,.065,'Illustration of model behavior; no causal or employee-action inference.',ha='center',fontsize=7.7)
            texts=artist_audit(fig);bad=[a for a in texts if a['Outside_Canvas']];need(not bad,'Fixed layout still has an out-of-canvas text artist: '+json.dumps(bad,ensure_ascii=False))
            # Same strict all-visible-text gate as the parent; no tolerance relaxed.
            exported=S._strict_export(fig,folder,case['Case_Code']+'_Local_Waterfall');S.table(folder/(case['Case_Code']+'_Plot_Data.csv'),audit)
            caption=case['Case_Code']+'. '+case['Procedure']+' '+case['Transfer_Direction']+', '+case['Population']+', '+case['Case_Category']+'. Saved baseline and final positive-class raw margin are linked by signed construct contributions. Numeric values are in raw-margin units, not probability percentage points. Calibrated probability and unchanged source-selected threshold are shown separately. '+case['Interpretation_Restriction']
            if case['TP_Unlabelled_Target_Covariates']:caption+=' Transductive percentile uses unlabelled target-domain covariates and is not a purely source-only transfer procedure.'
            (folder/(case['Case_Code']+'_Caption.md')).write_text(caption+'\n',encoding='utf-8');details={'Case_Code':case['Case_Code'],'Canvas_Inches':fig.get_size_inches().tolist(),'Rendered_DPI':300,'All_Text_Within_Canvas':True,'Strict_Parent_Clipping_Check':'PASS_UNCHANGED','Tick_Positions':ticks,'Full_Text_Audit':texts,'Scientific_Values_Changed':False,'Scientific_Tolerances_Changed':False,'Export_Pins':exported};return details
    finally:
        for number in set(plt.get_fignums())-before:plt.close(number)

def reuse_83(ctx):
    S=ctx['S'];c=ctx['C'];report=[]
    for code in ctx['Passed']:
        old=ctx['Checkpoints'][code]['Data'];a,case,cc,ref=loaded_case(ctx,code);need(old['Case']==case and old['Contributions']==cc,'Passing case scientific values differ from exact saved source: '+code);dest=c['Out']/'publication/figures'/code;dest.mkdir(exist_ok=True);exported=[]
        for r in old['Output_Pins']:
            p=S.checked(c,r);need(p.resolve().is_relative_to((ctx['Parent']/'publication/figures'/code).resolve()),'Passing output outside exact case publication folder');to=dest/p.name
            if not to.exists():shutil.copyfile(p,to)
            need(sha(to)==r['SHA256'],'Passing copied output changed');exported.append(S.pin(to))
        need({p.suffix for p in dest.iterdir()}=={'.svg','.pdf','.png','.csv','.md'},'Passing case export set incomplete: '+code)
        cp={**old,'Output_Pins':exported,'Layout_Only_Reuse':{'Parent_Checkpoint':S.pin(ctx['Checkpoints'][code]['Path']),'Figures_Redrawn':False,'Scientific_Values_Changed':False}};path=c['Out']/'private'/('CASE_CHECKPOINT_'+code+'.json')
        if path.exists():need(S.read(path)==cp,'Existing reused checkpoint differs')
        else:S.put(path,cp)
        report.append({'Case_Code':code,'Parent_Checkpoint':S.pin(ctx['Checkpoints'][code]['Path']),'Copied_Exports':exported,'All_Export_Bytes_Identical':True,'Figures_Redrawn':False})
    p=c['Out']/'reports/Verified83_Byte_Preservation.json'
    if p.exists():need(S.read(p)==report,'Reuse preservation report differs')
    else:S.put(p,report)
    print('83 VERIFIED CASES REUSED; zero passing figures redrawn.');return report

def repaired_checkpoint(ctx,code):
    p=ctx['C']['Out']/'private'/('CASE_CHECKPOINT_'+code+'.json')
    if not p.exists():return None
    S=ctx['S'];r=S.read(p);need(r['Lock_SHA256']==ctx['C']['Lock_Pin']['SHA256'],'Checkpoint selection lock differs')
    for ref in r['Output_Pins']:S.checked(ctx['C'],ref)
    if r['Private_Trace']['Explanation_Reference'] is not None:S.checked(ctx['C'],r['Private_Trace']['Explanation_Reference'])
    if r['Check']['Status']=='PASS':
        a,original_case,original_cc,original_ref=loaded_case(ctx,code);need(r['Case']==original_case and r['Contributions']==original_cc,'Checkpoint scientific values differ from original locked saved evidence: '+code);need(r['Private_Trace']['Explanation_Reference']['SHA256']==original_ref['SHA256'],'Checkpoint original explanation identity differs')
    return r

def repair_one(ctx,code,values=None):
    S=ctx['S'];c=ctx['C'];existing=repaired_checkpoint(ctx,code)
    if existing is not None:return existing
    need(code in ctx['Failed'],'Attempt to redraw a previously passing case');old=ctx['Checkpoints'][code]['Data'];case=cc=ref=None;exports=[];status='FAIL';reason='';layout=None
    try:
        a,case,cc,ref=values or loaded_case(ctx,code);work=c['Out']/'private/render_work'/(code+'_'+uuid.uuid4().hex[:8]);layout=render_fixed(ctx,case,cc,work);dest=c['Out']/'publication/figures'/code;dest.mkdir(exist_ok=False)
        for p in sorted(work.iterdir()):
            to=dest/p.name;shutil.copyfile(p,to);need(sha(to)==sha(p),'Rendered publication export copy changed');exports.append(S.pin(to))
        layout['Export_Pins']=[r for r in exports if Path(r['Path']).suffix in ['.svg','.pdf','.png']];S.put(c['Out']/'reports/figure_layout'/(code+'.json'),layout);status='PASS'
    except Exception as e:reason=type(e).__name__+': '+str(e)
    if case is None:case=dict(old['Case']);cc=[];ref=old['Private_Trace'].get('Explanation_Reference')
    if status!='PASS':case['Explanation_Status']='BLOCKED_LAYOUT_ONLY' if cc else 'BLOCKED_MISSING_OR_UNVERIFIED_EVIDENCE'
    checkpoint={'Lock_SHA256':c['Lock_Pin']['SHA256'],'Case':case,'Contributions':cc,'Check':{'Case_Code':code,'Case_Slot_ID':old['Check']['Case_Slot_ID'],'Check':'EXACT_CASE_EXPLANATION_RECONSTRUCTION_AND_LAYOUT_EXPORT','Status':status,'Reason':reason,'Selected_Employee_Replaced':False},'Private_Trace':{**old['Private_Trace'],'Explanation_Reference':ref,'Status':status,'Reason':reason},'Note':S.case_notes(case,cc) if status=='PASS' else code+': Saved selection retained. Layout reporting remains blocked; no substitute employee.','Output_Pins':exports,'Parent_Failure':ctx['Case_Reports'][code]['Reason'],'Repair_Scope':'LAYOUT_ONLY_SAVED_VALUES_UNCHANGED'};S.put(c['Out']/'private'/('CASE_CHECKPOINT_'+code+'.json'),checkpoint);print('LAYOUT',code,status,reason);return checkpoint

def first_gate(ctx):
    S=ctx['S'];c=ctx['C'];p=c['Out']/'reports/First_Layout_Repair_Gate.json';commit=c['Out']/'reports/First_Layout_Gate_Commit.json';code=ctx['Failed'][0]
    if p.exists():
        need(commit.is_file(),'First-gate commit missing; preserve incomplete diagnostics');committed=S.read(commit);S.checked(c,committed['Gate']);need(committed['Parent_Receipt_SHA256']==PARENT_SHA,'First gate belongs to another parent receipt')
        gate=S.read(p);need(gate['Case_Code']==code,'First-gate identity differs');r=repaired_checkpoint(ctx,code)
        if gate.get('Original_Diagnosis') is not None:S.checked(c,gate['Original_Diagnosis'])
        if r is not None:need(r['Check']['Status']==gate['Status'],'First-gate/checkpoint differs')
        else:need(gate['Status']=='FAIL','Passing gate has no case checkpoint')
        print('REUSED FIRST-CASE GATE:',gate['Status']);return gate
    try:
        values=loaded_case(ctx,code);probe=probe_original(ctx,code,values[1],values[2]);result=repair_one(ctx,code,values);gate={'Case_Code':code,'Status':result['Check']['Status'],'Exact_Reason':result['Check']['Reason'],'Original_Diagnosis':S.pin(c['Out']/'private/first_case_diagnostic/Exact_Artist_Diagnosis.json'),'Original_Outside_Artists':probe['Outside_Artists'] or probe.get('Recorded_Outside_Artists_Matched',[]),'Repair_Method':'Readable fixed margins, separate numeric value column, in-view fixed ticks with rebuilt tick artists; unchanged strict clipping gate at300dpi','Scientific_Values_Changed':False,'Export_Pins':result['Output_Pins'],'Remaining50_Execution_Authorized_By_Gate':result['Check']['Status']=='PASS'}
    except Exception as e:gate={'Case_Code':code,'Status':'FAIL','Exact_Reason':type(e).__name__+': '+str(e),'Original_Diagnosis':None,'Original_Outside_Artists':[],'Scientific_Values_Changed':False,'Export_Pins':[],'Remaining50_Execution_Authorized_By_Gate':False}
    S.put(p,gate);S.put(commit,{'Gate':S.pin(p),'Parent_Receipt_SHA256':PARENT_SHA});print('FIRST-CASE LAYOUT GATE:',gate['Status'],gate['Exact_Reason']);return gate

def run_remaining(ctx):
    S=ctx['S'];c=ctx['C'];gate=first_gate(ctx);need(gate['Status']=='PASS','First failed figure did not pass; remaining50 not run');reuse_83(ctx)
    for code in ctx['Failed'][1:]:repair_one(ctx,code)
    print('51-case layout repair attempted; run the final readback cell.')

def finish(ctx):
    S=ctx['S'];c=ctx['C'];out=c['Out'];rp=out/'reports/Layout_Only_Repair_Completion_Receipt.json'
    if rp.exists():
        r=S.read(rp);S.final_readback(c)
        for ref in r['Parent_Preservation_Report'],r['Binding_Report']:S.checked(c,ref)
        print('REUSED FINAL RECEIPT:',rp);print('SHA256:',sha(rp));return r
    if not (out/'reports/Verified83_Byte_Preservation.json').exists():reuse_83(ctx)
    gatepath=out/'reports/First_Layout_Repair_Gate.json';gate=S.read(gatepath);cases=[];contributions=[];checks=[];trace=[];notes=[];missing=[]
    for a in c['Selected']:
        code=a['Case_Code'];r=repaired_checkpoint(ctx,code)
        if r is None:
            old=ctx['Checkpoints'][code]['Data'];reason=gate['Exact_Reason'] if code==gate['Case_Code'] else 'NOT RUN: first-case gate blocked remaining layout work; '+gate['Exact_Reason'];r={**old,'Check':{**old['Check'],'Status':'FAIL','Reason':reason}}
        cases.append(r['Case']);contributions.extend(r['Contributions']);checks.append(r['Check']);trace.append(r['Private_Trace']);notes.append(r['Note'])
        if r['Check']['Status']!='PASS':missing.append({'Case_Code':code,'Reason':r['Check']['Reason']})
    need(len(cases)==len({r['Case_Code'] for r in cases})==134,'Successor selected-case reporting coverage differs')
    # Global checks are completed before issuing any completion receipt.
    for ref in ctx['Parent_Files']+[ctx['Parent_Receipt'],ctx['Parent_Inventory']]:S.checked(c,ref)
    same_selection=S.read(S.checked(c,c['Lock']['Outputs']['Selections']));need(same_selection==c['Selected']==ctx['Parent_Selections'],'A locked selection changed');need(S.rows(S.checked(c,c['Lock']['Outputs']['Slots']))==c['Slots_Coverage']==ctx['Parent_Coverage'],'Selected or legitimately empty slots changed')
    passing=Counter(r['Case_Code'] for r in checks if r['Status']=='PASS');need(not any(n!=1 for n in passing.values()),'Duplicate case coverage');report={'Selected_Slots_Preserved':134,'Unavailable_Slots_Preserved':42,'All176_Slots_Preserved':True,'Selection_Lock':c['Lock_Pin'],'83_Figures_Redrawn':False,'Parent_Recorded_Files_Rehashed_Unchanged':len(ctx['Parent_Files']),'Parent_Receipt':ctx['Parent_Receipt'],'Scientific_Values_And_Thresholds_Changed':False};preserve=out/'reports/Layout_Only_Preservation_Report.json';S.put(preserve,report)
    c.update(Cases=cases,Contributions=contributions,Case_Checks=checks,Private_Trace=trace,Notes=notes);main=S.final_readback(c);complete=bool(main['Step6_8_Complete'] and main['Selected_Slots']==134 and main['Legitimately_Unavailable_Slots']==42 and main['Expected_Slots']==176 and main['Cases_With_Verified_Explanations']==134 and main['Technical_Blockers']==0 and not missing and gate['Status']=='PASS')
    result={'Status':'STEP6_8_COMPLETE_LAYOUT_ONLY_REPAIR' if complete else 'STEP6_8_LAYOUT_REPAIR_INCOMPLETE','Step6_8_Complete':complete,'Step6_Overall':'OPEN','Parent_Receipt':ctx['Parent_Receipt'],'Exact_Selection_Lock_Unchanged':c['Lock_Pin'],'Selected_Slots':134,'Verified_Selected_Slots':len(passing),'Legitimately_Unavailable_Slots':42,'All_Registered_Slots':176,'Technical_Blockers':len(missing),'Unresolved_Case_Codes_And_Reasons':missing,'Verified_Figures_Reused_Without_Redrawing':83 if (out/'reports/Verified83_Byte_Preservation.json').exists() else 0,'Layout_Repair_Codes_Derived_From_Saved_Report':ctx['Failed'],'First_Case_Gate':S.pin(gatepath),'Successor_Case_Reporting_Receipt':S.pin(Path(main['Receipt_Path'])),'Parent_Preservation_Report':S.pin(preserve),'Binding_Report':S.pin(out/'reports/Layout_Only_Binding.json'),'Inventory':main['Inventory'],'Report_Path':main['Slot_Coverage']['Path'],'Publication_Folder':str(out/'publication'),'Exact_Run_Folder':str(out),'Receipt_Path':str(rp),'No_New_Selections':True,'No_Models_Retrained':True,'No_SHAP_Regenerated':True,'No_Tiers_Or_Stability_Recomputed':True,'Clipping_Check_Relaxed':False};S.put(rp,result)
    print('STEP6.8 COMPLETE:',complete,'; STEP6 OVERALL: OPEN');print('SUCCESSOR RUN:',out);print('SUCCESSOR REPORT:',result['Report_Path']);print('SUCCESSOR RECEIPT:',rp);print('RECEIPT SHA256:',sha(rp))
    for r in missing:print(r['Case_Code'],r['Reason'])
    return result
