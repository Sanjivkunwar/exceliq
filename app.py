import streamlit as st
import pandas as pd
import plotly.express as px
import io, requests, json, re
from datetime import datetime

st.set_page_config(page_title="ExcelIQ · AI Dashboard", page_icon="⚡", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@700&display=swap');
html,body,[class*="css"]{font-family:'DM Sans',sans-serif!important}
.stApp{background:#F8FAFC}
.block-container{padding:1.5rem 2rem!important;max-width:100%!important}
[data-testid="stSidebar"]{background:#0D1B2A!important}
[data-testid="stSidebar"] *{color:#94a3b8!important}
[data-testid="stSidebar"] h3{color:#fff!important;font-size:13px!important}
[data-testid="stFileUploadDropzone"]{background:rgba(15,123,139,.05)!important;border:2px dashed #0F7B8B!important;border-radius:12px!important}
.stButton>button{background:rgba(15,123,139,.08)!important;border:1px solid rgba(15,123,139,.4)!important;color:#0F7B8B!important;border-radius:8px!important;font-weight:600!important}
.stTabs [data-baseweb="tab-list"]{background:#0D1B2A!important;border-radius:8px 8px 0 0;padding:4px 8px 0}
.stTabs [data-baseweb="tab"]{color:#94a3b8!important;font-size:12px!important;font-weight:600!important;border-radius:6px 6px 0 0!important}
.stTabs [aria-selected="true"]{background:rgba(201,147,10,.2)!important;color:#F0B429!important}
[data-testid="stDataFrame"]{border:1px solid #e2e8f0!important;border-radius:10px!important;overflow:hidden!important}
[data-testid="metric-container"]{background:white!important;border:1px solid #e2e8f0!important;border-radius:12px!important}
::-webkit-scrollbar{width:4px;height:4px}
::-webkit-scrollbar-thumb{background:#cbd5e1;border-radius:99px}
</style>
""", unsafe_allow_html=True)

COLORS = ['#0F7B8B','#0D1B2A','#12B981','#C9930A','#C0392B','#7C3AED','#13A3B8','#F97316']

for k,v in {'df':None,'fname':'','chat':[],'api_key':'','aif':{},'_fhash':None}.items():
    if k not in st.session_state:
        st.session_state[k] = v

def ncols(df): return df.select_dtypes(include='number').columns.tolist()
def ccols(df): return df.select_dtypes(include=['object','category']).columns.tolist()
def dcols(df): return df.select_dtypes(include=['datetime','datetimetz']).columns.tolist()

def sfmt(v):
    try:
        n=float(v)
        if abs(n)>=1e7: return f"{n/1e7:.2f} Cr"
        if abs(n)>=1e5: return f"{n/1e5:.2f} L"
        if abs(n)>=1e3: return f"{n/1e3:.1f}K"
        return f"{n:,.1f}"
    except: return str(v)

def base_layout():
    return dict(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                font=dict(family='DM Sans',color='#374151',size=12),
                margin=dict(l=10,r=10,t=40,b=10),
                xaxis=dict(gridcolor='#f1f5f9',linecolor='#e2e8f0',tickfont=dict(size=11)),
                yaxis=dict(gridcolor='#f1f5f9',linecolor='#e2e8f0',tickfont=dict(size=11)),
                legend=dict(bgcolor='rgba(0,0,0,0)',font=dict(size=11)),
                colorway=COLORS,
                hoverlabel=dict(bgcolor='#0D1B2A',font=dict(color='white',size=11)))

# ── SIDEBAR ──
with st.sidebar:
    st.markdown("<div style='padding:8px 0 4px'><span style='font-size:22px;font-weight:700;color:white!important'>⚡ ExcelIQ</span></div>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:10px;color:#475569!important;letter-spacing:1px;text-transform:uppercase;margin-bottom:20px'>AI Analytics Platform</div>", unsafe_allow_html=True)

    st.markdown("### Upload File")
    uploaded = st.file_uploader("", type=['xlsx','xls','csv'], label_visibility='collapsed')

    st.markdown("### API Key")
    st.caption("Get free at console.anthropic.com")
    api_val = st.text_input("", type="password", placeholder="sk-ant-...",
                             value=st.session_state.api_key, label_visibility='collapsed')
    if api_val != st.session_state.api_key:
        st.session_state.api_key = api_val
        if api_val:
            st.success("✅ Saved!")

    sf = {}
    if st.session_state.df is not None:
        df0 = st.session_state.df
        st.markdown("### Filters")
        for col in ccols(df0)[:4]:
            opts = sorted(df0[col].dropna().astype(str).unique().tolist())
            if 2 <= len(opts) <= 40:
                sel = st.multiselect(col, opts, default=[], key=f'sf_{col}')
                if sel: sf[col] = ('cat', sel)
        for col in ncols(df0)[:3]:
            lo,hi = float(df0[col].min()),float(df0[col].max())
            if lo < hi:
                rng = st.slider(col, lo, hi, (lo,hi), key=f'sf_{col}')
                if rng != (lo,hi): sf[col] = ('num', rng)
        if st.button("🔄 Reset Filters", use_container_width=True):
            st.session_state.aif = {}
            st.rerun()
        st.markdown("### Stats")
        st.markdown(f"<div style='color:#94a3b8!important;font-size:12px'>Rows: <b style='color:white!important'>{len(df0):,}</b></div>", unsafe_allow_html=True)
        st.markdown(f"<div style='color:#94a3b8!important;font-size:12px'>Cols: <b style='color:white!important'>{df0.shape[1]}</b></div>", unsafe_allow_html=True)
    else:
        sf = {}

# ── LOAD FILE ──
if uploaded is not None:
    raw = uploaded.read()
    fh = hash(raw)
    if st.session_state._fhash != fh:
        st.session_state._fhash = fh
        st.session_state.chat = []
        st.session_state.aif = {}
        name = uploaded.name.lower()
        df_new = None
        err = None
        try:
            buf = io.BytesIO(raw)
            if name.endswith('.csv'):
                for enc in ['utf-8','latin-1','cp1252']:
                    try:
                        df_new = pd.read_csv(io.BytesIO(raw), encoding=enc)
                        break
                    except: continue
            elif name.endswith('.xls'):
                df_new = pd.read_excel(buf, engine='xlrd')
            else:
                df_new = pd.read_excel(buf, engine='openpyxl')

            if df_new is not None and len(df_new) > 0:
                df_new = df_new.dropna(how='all').dropna(axis=1,how='all').reset_index(drop=True)
                for col in df_new.select_dtypes(include='object').columns:
                    df_new[col] = df_new[col].astype(str).str.strip()
                    df_new[col] = df_new[col].replace('nan', pd.NA)
                # parse dates
                for col in df_new.select_dtypes(include='object').columns:
                    sample = df_new[col].dropna().head(5).astype(str).tolist()
                    if sum(1 for v in sample if re.search(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',v)) >= 3:
                        try:
                            df_new[col] = pd.to_datetime(df_new[col], errors='coerce')
                        except: pass
                st.session_state.df = df_new
                st.session_state.fname = uploaded.name.rsplit('.',1)[0]
            else:
                err = "File appears empty after loading."
        except Exception as e:
            err = str(e)
        if err:
            st.error(f"❌ Could not read file: {err}")
            st.stop()

# ── FILTER ──
def get_dff():
    df = st.session_state.df
    if df is None: return None
    r = df.copy()
    for col,(ft,val) in sf.items():
        if col not in r.columns: continue
        if ft=='cat': r = r[r[col].astype(str).isin(val)]
        elif ft=='num': r = r[(r[col]>=val[0])&(r[col]<=val[1])]
    for col,(ft,val) in st.session_state.aif.items():
        if col not in r.columns: continue
        if ft=='exact': r = r[r[col].astype(str)==str(val)]
        elif ft=='contains': r = r[r[col].astype(str).str.contains(str(val),case=False,na=False)]
        elif ft=='min':
            r = r[pd.to_numeric(r[col],errors='coerce')>=float(val)]
        elif ft=='max':
            r = r[pd.to_numeric(r[col],errors='coerce')<=float(val)]
    return r.reset_index(drop=True)

# ── LANDING ──
if st.session_state.df is None:
    st.markdown("""
    <div style='text-align:center;padding:80px 20px 40px'>
      <div style='font-size:3.5rem;margin-bottom:16px'>⚡</div>
      <div style='font-family:Playfair Display,serif;font-size:2.8rem;font-weight:700;color:#0D1B2A;line-height:1.2;margin-bottom:14px'>
        Upload Excel.<br><span style='color:#0F7B8B'>Get Instant Insights.</span>
      </div>
      <div style='color:#64748b;font-size:16px;max-width:480px;margin:0 auto;line-height:1.7'>
        Drop any Excel or CSV — get automatic KPIs, charts, and an AI analyst that answers questions about your data in plain English.
      </div>
    </div>""", unsafe_allow_html=True)
    c1,c2,c3 = st.columns(3)
    for col,icon,title,desc in [(c1,'📊','Auto KPIs & Charts','Instant totals, averages, trends'),
                                 (c2,'🤖','AI Analyst','Ask anything in plain English'),
                                 (c3,'🔍','Smart Filters','Filter, search, export your data')]:
        with col:
            st.markdown(f"""<div style='background:white;border:1px solid #e2e8f0;border-radius:14px;
            padding:28px;text-align:center;box-shadow:0 4px 16px rgba(0,0,0,.06);margin-top:20px'>
            <div style='font-size:2.2rem;margin-bottom:10px'>{icon}</div>
            <div style='font-weight:700;color:#0D1B2A;font-size:15px;margin-bottom:6px'>{title}</div>
            <div style='font-size:13px;color:#64748b;line-height:1.5'>{desc}</div></div>""", unsafe_allow_html=True)
    st.stop()

# ── MAIN ──
dff = get_dff()
fname = st.session_state.fname
nc = ncols(dff); cc = ccols(dff); dc = dcols(dff)

# Header
h1,h2 = st.columns([5,2])
with h1:
    filt_note = f' · <span style="color:#C0392B">🔍 filters active</span>' if (sf or st.session_state.aif) else ''
    st.markdown(f"""<div style='padding:4px 0 12px'>
    <div style='font-family:Playfair Display,serif;font-size:24px;font-weight:700;color:#0D1B2A'>⚡ {fname}</div>
    <div style='font-size:12px;color:#94a3b8;margin-top:3px'>
    <b style='color:#0D1B2A'>{len(dff):,}</b> of {len(st.session_state.df):,} rows · {dff.shape[1]} columns · {datetime.now().strftime('%d %b %Y %H:%M')}{filt_note}
    </div></div>""", unsafe_allow_html=True)
with h2:
    bc1,bc2 = st.columns(2)
    with bc1:
        if st.button("🔄 Refresh"): st.session_state._fhash=None; st.rerun()
    with bc2:
        st.download_button("⬇ CSV", dff.to_csv(index=False).encode(), f"{fname}.csv","text/csv")

st.markdown("---")

tab1,tab2,tab3,tab4 = st.tabs(["📊  Overview","📈  Charts","📋  Data Table","🤖  AI Analyst"])

# ═══════ TAB 1 ═══════
with tab1:
    if nc:
        top=nc[0]; s=dff[top].dropna()
        completeness=int((1-dff.isnull().mean().mean())*100)
        st.info(f"📌 **{fname}** — {len(dff):,} records · **{top}** totals **{sfmt(s.sum())}**, avg **{sfmt(s.mean())}**, peak **{sfmt(s.max())}** · Data quality **{completeness}%**")

    st.markdown("#### Key Metrics")
    kpis=[("🗂️ Records",f"{len(dff):,}",f"{dff.shape[1]} columns")]
    for col in nc[:3]:
        s=dff[col].dropna()
        kpis.append((f"Σ {col}",sfmt(s.sum()),f"avg {sfmt(s.mean())}"))
    if cc: kpis.append((f"Unique {cc[0]}",f"{dff[cc[0]].nunique()}","distinct values"))
    kpis.append(("✅ Quality",f"{int((1-dff.isnull().mean().mean())*100)}%","completeness"))

    kcols=st.columns(min(len(kpis),5))
    for i,(lbl,val,sub) in enumerate(kpis[:5]):
        with kcols[i]: st.metric(lbl,val,sub)

    if nc and cc:
        st.markdown("#### Charts")
        ch1,ch2=st.columns(2)
        with ch1:
            g=dff.groupby(cc[0])[nc[0]].sum().nlargest(12).reset_index()
            fig=px.bar(g,x=cc[0],y=nc[0],title=f"{nc[0]} by {cc[0]}",
                      color=nc[0],color_continuous_scale=["#E0F2FE","#0F7B8B","#0D1B2A"])
            fig.update_layout(**base_layout()); fig.update_traces(marker_line_width=0)
            fig.update_coloraxes(showscale=False)
            st.plotly_chart(fig,use_container_width=True)
        with ch2:
            vc=dff[cc[0]].value_counts().head(8)
            fig=px.pie(values=vc.values,names=vc.index.astype(str),hole=0.55,
                      title=f"Share of {cc[0]}",color_discrete_sequence=COLORS)
            fig.update_layout(**base_layout())
            st.plotly_chart(fig,use_container_width=True)
        if dc:
            ts=dff.groupby(dc[0])[nc[0]].sum().reset_index().sort_values(dc[0])
            fig=px.line(ts,x=dc[0],y=nc[0],title=f"{nc[0]} over Time",color_discrete_sequence=['#0F7B8B'])
            fig.update_traces(line_width=2.5,fill='tozeroy',fillcolor='rgba(15,123,139,0.08)')
            fig.update_layout(**base_layout())
            st.plotly_chart(fig,use_container_width=True)
        elif len(nc)>=2:
            ch3,ch4=st.columns(2)
            with ch3:
                fig=px.scatter(dff.head(500),x=nc[0],y=nc[1],color=cc[0] if cc else None,
                              title=f"{nc[0]} vs {nc[1]}",color_discrete_sequence=COLORS,opacity=0.7)
                fig.update_layout(**base_layout()); st.plotly_chart(fig,use_container_width=True)
            with ch4:
                if len(cc)>1:
                    g2=dff.groupby(cc[1])[nc[0]].sum().nlargest(10).reset_index()
                    fig=px.bar(g2,x=cc[1],y=nc[0],title=f"{nc[0]} by {cc[1]}",color_discrete_sequence=['#C9930A'])
                    fig.update_layout(**base_layout()); fig.update_traces(marker_line_width=0)
                    st.plotly_chart(fig,use_container_width=True)
    elif nc:
        fig=px.histogram(dff,x=nc[0],nbins=30,title=f"Distribution of {nc[0]}",color_discrete_sequence=['#0F7B8B'])
        fig.update_layout(**base_layout()); st.plotly_chart(fig,use_container_width=True)

# ═══════ TAB 2 ═══════
with tab2:
    st.markdown("#### Build Any Chart")
    if not nc:
        st.info("No numeric columns found.")
    else:
        r1,r2,r3,r4=st.columns(4)
        with r1: ctype=st.selectbox("Chart Type",["Bar","Line","Donut","Scatter","Histogram","Box Plot"])
        with r2: xcol=st.selectbox("X / Category",cc+dc+nc)
        with r3: ycol=st.selectbox("Y / Value",nc)
        with r4:
            ccol_opt=st.selectbox("Color by",["None"]+cc)
            ccol=None if ccol_opt=="None" else ccol_opt
        try:
            if ctype=="Bar":
                if xcol in cc:
                    g=dff.groupby(xcol)[ycol].sum().nlargest(20).reset_index()
                    fig=px.bar(g,x=xcol,y=ycol,color=ycol,color_continuous_scale=["#E0F2FE","#0F7B8B","#0D1B2A"],title=f"{ycol} by {xcol}")
                    fig.update_coloraxes(showscale=False)
                else:
                    fig=px.bar(dff.sort_values(xcol).head(50),x=xcol,y=ycol,color=ccol,color_discrete_sequence=COLORS)
                fig.update_traces(marker_line_width=0)
            elif ctype=="Line":
                d2=dff.groupby(xcol)[ycol].sum().reset_index() if xcol in cc else dff.sort_values(xcol)
                fig=px.line(d2,x=xcol,y=ycol,color=ccol,color_discrete_sequence=COLORS)
                fig.update_traces(line_width=2.5)
            elif ctype=="Scatter":
                fig=px.scatter(dff.head(500),x=xcol,y=ycol,color=ccol,color_discrete_sequence=COLORS,opacity=0.7)
            elif ctype=="Histogram":
                fig=px.histogram(dff,x=ycol,color=ccol,nbins=30,color_discrete_sequence=COLORS)
            elif ctype=="Box Plot":
                fig=px.box(dff,x=xcol if xcol in cc else None,y=ycol,color=ccol,color_discrete_sequence=COLORS)
            elif ctype=="Donut":
                if xcol in cc:
                    g=dff.groupby(xcol)[ycol].sum().nlargest(10)
                    fig=px.pie(values=g.values,names=g.index.astype(str),hole=0.55,color_discrete_sequence=COLORS)
                else:
                    fig=px.histogram(dff,x=ycol,color_discrete_sequence=COLORS)
            fig.update_layout(**base_layout())
            st.plotly_chart(fig,use_container_width=True)
        except Exception as e:
            st.error(f"Chart error: {e}")

        if nc and cc:
            st.markdown("---")
            st.markdown("**Auto Chart Grid**")
            gc=st.columns(2)
            for i,col in enumerate(nc[:6]):
                with gc[i%2]:
                    g=dff.groupby(cc[0])[col].sum().nlargest(10).reset_index()
                    fig=px.bar(g,x=cc[0],y=col,title=f"{col} by {cc[0]}",color_discrete_sequence=[COLORS[i%len(COLORS)]])
                    fig.update_layout(**base_layout()); fig.update_traces(marker_line_width=0)
                    st.plotly_chart(fig,use_container_width=True)

# ═══════ TAB 3 ═══════
with tab3:
    st.markdown("#### Data Explorer")
    tc1,tc2,tc3=st.columns([3,1,1])
    with tc1: search=st.text_input("🔍",placeholder="Search all columns...",label_visibility='collapsed')
    with tc2: page=st.selectbox("Rows",[25,50,100,500],label_visibility='collapsed')
    with tc3: sortby=st.selectbox("Sort",["—"]+dff.columns.tolist(),label_visibility='collapsed')
    disp=dff.copy()
    if search:
        mask=disp.apply(lambda c: c.astype(str).str.contains(search,case=False,na=False))
        disp=disp[mask.any(axis=1)]
    if sortby!="—":
        disp=disp.sort_values(sortby,ascending=st.checkbox("Ascending",True))
    st.caption(f"Showing **{min(page,len(disp)):,}** of **{len(disp):,}** rows")
    st.dataframe(disp.head(page),use_container_width=True,height=440)
    e1,e2=st.columns(2)
    with e1:
        st.download_button("⬇ Export CSV",disp.to_csv(index=False).encode(),f"{fname}.csv","text/csv",use_container_width=True)
    with e2:
        buf=io.BytesIO()
        with pd.ExcelWriter(buf,engine='openpyxl') as w: disp.to_excel(w,index=False)
        st.download_button("⬇ Export Excel",buf.getvalue(),f"{fname}.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",use_container_width=True)

# ═══════ TAB 4 ═══════
with tab4:
    al,ar=st.columns([3,2])

    with ar:
        st.markdown("**💡 Try asking:**")
        sugg=[f"Summarise the {fname} dataset",
              f"Which {cc[0] if cc else 'category'} has highest {nc[0] if nc else 'value'}?",
              f"Top 10 {cc[0] if cc else 'items'} by {nc[0] if nc else 'count'}",
              f"Find outliers in {nc[0] if nc else 'data'}",
              "What trends do you see?",
              "Give me a board-level summary",
              "What should I focus on?"]
        for s in sugg[:7]:
            if st.button(s,key=f"sug_{s}",use_container_width=True):
                st.session_state['_pq']=s; st.rerun()
        if st.session_state.aif:
            st.markdown("---")
            st.markdown("**Active AI Filters:**")
            for col,(ft,fv) in st.session_state.aif.items():
                st.caption(f"• {col}: {ft} = {fv}")
            if st.button("✕ Clear AI Filters",use_container_width=True):
                st.session_state.aif={}; st.rerun()

    with al:
        st.markdown("""<div style='background:linear-gradient(135deg,#0D1B2A,#1A2E45);border-radius:12px 12px 0 0;
        padding:14px 18px;border-bottom:3px solid #C9930A;display:flex;align-items:center;gap:10px'>
        <span style='font-size:22px'>🤖</span>
        <div><div style='font-size:14px;font-weight:700;color:white'>AI Data Analyst</div>
        <div style='font-size:10px;color:#94a3b8'>Powered by Claude · Reads your actual data</div>
        </div></div>""", unsafe_allow_html=True)

        # Chat messages
        ch_html='<div style="background:white;border:1px solid #e2e8f0;border-top:none;padding:16px;height:380px;overflow-y:auto;">'
        if not st.session_state.chat:
            preview=', '.join(dff.columns[:5].tolist())+('...' if len(dff.columns)>5 else '')
            ch_html+=f"""<div style='background:#f1f5f9;border-radius:12px 12px 12px 2px;padding:12px 14px;font-size:13px;line-height:1.7;max-width:90%'>
            👋 Hello! I have loaded <b>{fname}</b> — <b>{len(dff):,} rows</b>.<br>
            Columns: <b>{preview}</b><br><br>Ask me anything in plain English!</div>"""
        for m in st.session_state.chat:
            if m['role']=='user':
                ch_html+=f'<div style="background:linear-gradient(135deg,#0F7B8B,#0D1B2A);color:white;border-radius:12px 12px 2px 12px;padding:10px 14px;margin:8px 0 2px auto;max-width:85%;font-size:13px">{m["content"]}</div>'
                ch_html+=f'<div style="text-align:right;font-size:9px;color:#94a3b8;margin-bottom:6px">{m.get("time","")}</div>'
            elif m.get('is_cmd'):
                ch_html+=f'<div style="background:rgba(18,185,129,.08);border:1px solid rgba(18,185,129,.25);color:#065f46;border-radius:8px;padding:7px 12px;margin:4px 0;font-size:11px">⚡ {m["content"]}</div>'
            else:
                ch_html+=f'<div style="background:#f1f5f9;border-radius:12px 12px 12px 2px;padding:10px 14px;margin:8px 0 2px 0;max-width:92%;font-size:13px;line-height:1.7">{m["content"]}</div>'
                ch_html+=f'<div style="font-size:9px;color:#94a3b8;margin-bottom:6px">{m.get("time","")}</div>'
        ch_html+='</div>'
        st.markdown(ch_html,unsafe_allow_html=True)

        with st.form("cf",clear_on_submit=True):
            ic1,ic2=st.columns([5,1])
            with ic1: uq=st.text_input("",placeholder="Ask anything about your data...",label_visibility='collapsed')
            with ic2: go=st.form_submit_button("Send ➤",use_container_width=True)

        if st.session_state.get('_pq'):
            uq=st.session_state.pop('_pq'); go=True

        if go and uq and uq.strip():
            if not st.session_state.api_key:
                st.error("⚠️ Add your API key in the sidebar. Free from console.anthropic.com")
                st.stop()

            st.session_state.chat.append({'role':'user','content':uq,'time':datetime.now().strftime('%H:%M')})

            # Build rich context
            nc2,cc2,dc2=ncols(dff),ccols(dff),dcols(dff)
            ctx=f"FILE: '{fname}' | {len(dff):,} rows | {dff.shape[1]} columns\n"
            ctx+=f"NUMERIC: {nc2}\nCATEGORY: {cc2}\nDATE: {dc2}\n\nSTATISTICS:\n"
            for col in nc2[:5]:
                s=dff[col].dropna()
                if len(s): ctx+=f"  {col}: total={sfmt(s.sum())}, avg={sfmt(s.mean())}, min={sfmt(s.min())}, max={sfmt(s.max())}, median={sfmt(s.median())}\n"
            ctx+="\nTOP VALUES:\n"
            for col in cc2[:3]:
                top=dff[col].value_counts().head(8)
                ctx+=f"  {col}: {dict(zip(top.index.astype(str),top.values))}\n"
            if nc2 and cc2:
                ctx+="\nGROUP TOTALS:\n"
                for nc_col in nc2[:2]:
                    grp=dff.groupby(cc2[0])[nc_col].sum().nlargest(8)
                    ctx+=f"  {nc_col} by {cc2[0]}: {dict(zip(grp.index.astype(str),[sfmt(v) for v in grp.values]))}\n"
            ctx+=f"\nSAMPLE (5 rows):\n{dff.head(5).to_string(index=False)}"

            system=f"""You are an expert data analyst. A user uploaded an Excel file and you must answer questions using the REAL data below.

{ctx}

RULES:
1. Use SPECIFIC numbers from the data. Never say you cannot access data.
2. Be direct and concise (3-5 sentences). Lead with the key number.
3. Use **bold** for important figures.
4. End with one clear insight or recommendation.

After your answer, you MUST output this exact JSON block:
```json
{{"filter_col":null,"filter_val":null,"filter_type":"none"}}
```
If filtering is appropriate, set filter_col to exact column name, filter_val to value, filter_type to one of: exact, contains, min, max.
If no filter needed, use null values with filter_type "none".
ALWAYS include the ```json block."""

            msgs=[]
            for m in st.session_state.chat[-10:]:
                if not m.get('is_cmd') and m['role'] in ('user','assistant'):
                    msgs.append({'role':m['role'],'content':re.sub(r'<[^>]+>','',m['content'])})

            with st.spinner("🤖 Analysing..."):
                try:
                    r=requests.post('https://api.anthropic.com/v1/messages',
                        headers={'Content-Type':'application/json','x-api-key':st.session_state.api_key,'anthropic-version':'2023-06-01'},
                        json={'model':'claude-sonnet-4-20250514','max_tokens':900,'system':system,'messages':msgs},
                        timeout=40)
                    data=r.json()
                    if not r.ok: raise Exception(data.get('error',{}).get('message',f'HTTP {r.status_code}'))

                    raw=data['content'][0]['text']
                    jm=re.search(r'```json\s*([\s\S]*?)```',raw)
                    disp_txt=re.sub(r'```json[\s\S]*?```','',raw).strip()
                    disp_html=re.sub(r'\*\*(.*?)\*\*',r'<b>\1</b>',disp_txt).replace('\n','<br>')

                    st.session_state.chat.append({'role':'assistant','content':disp_html,'time':datetime.now().strftime('%H:%M')})

                    if jm:
                        try:
                            cmd=json.loads(jm.group(1).strip())
                            fc=cmd.get('filter_col'); fv=cmd.get('filter_val'); ft=cmd.get('filter_type','none')
                            if fc and fv and ft!='none' and fc in dff.columns:
                                st.session_state.aif[fc]=(ft,fv)
                                labels={'exact':f"= {fv}",'contains':f"contains '{fv}'",'min':f"≥ {fv}",'max':f"≤ {fv}"}
                                st.session_state.chat.append({'role':'assistant','content':f"Filter applied: {fc} {labels.get(ft,fv)}",'is_cmd':True})
                        except: pass

                    st.rerun()

                except Exception as e:
                    em=str(e)
                    if '401' in em or 'auth' in em.lower(): em="Invalid API key — please re-enter in sidebar."
                    elif 'timeout' in em.lower(): em="Timed out. Please try again."
                    st.session_state.chat.append({'role':'assistant','content':f"❌ {em}",'time':datetime.now().strftime('%H:%M')})
                    st.rerun()

        if st.session_state.chat:
            if st.button("🗑️ Clear Chat"):
                st.session_state.chat=[]; st.session_state.aif={}; st.rerun()
