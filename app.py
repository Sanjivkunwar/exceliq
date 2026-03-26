import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import io, requests, json, re, numpy as np
from datetime import datetime

st.set_page_config(page_title="AI Board Dashboard", page_icon="⚡", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700&family=DM+Sans:wght@400;500;600;700&display=swap');
html,body,[class*="css"]{font-family:'DM Sans',sans-serif!important}
.stApp{background:#F8FAFC}
.block-container{padding:0!important;max-width:100%!important}
[data-testid="stSidebar"]{background:#0D1B2A!important;min-width:260px!important}
[data-testid="stSidebar"] *{color:#94a3b8!important}
[data-testid="stSidebar"] .stMarkdown h3{color:#F0B429!important;font-size:11px!important;letter-spacing:1px;text-transform:uppercase;font-family:'DM Sans',sans-serif!important}
[data-testid="stFileUploadDropzone"]{background:rgba(15,123,139,.05)!important;border:2px dashed #0F7B8B!important;border-radius:10px!important}
.stButton>button{background:rgba(15,123,139,.1)!important;border:1px solid rgba(15,123,139,.5)!important;color:#0F7B8B!important;border-radius:7px!important;font-weight:600!important;font-size:12px!important}
.stTabs [data-baseweb="tab-list"]{background:#1A2E45!important;border-radius:0;padding:0 16px;gap:0;border-bottom:2px solid #C9930A}
.stTabs [data-baseweb="tab"]{color:#94a3b8!important;font-size:11px!important;font-weight:600!important;padding:10px 16px!important;border-radius:0!important;text-transform:uppercase;letter-spacing:.5px}
.stTabs [aria-selected="true"]{background:rgba(201,147,10,.15)!important;color:#F0B429!important;border-bottom:2px solid #F0B429!important}
.stTabs [data-baseweb="tab-panel"]{padding:24px 28px!important}
[data-testid="stDataFrame"]{border:1px solid #e2e8f0!important;border-radius:10px!important;overflow:hidden!important}
[data-testid="metric-container"]{background:white!important;border:1px solid #e2e8f0!important;border-radius:12px!important;border-top:3px solid #0F7B8B!important;padding:16px!important}
[data-testid="stMetricLabel"]{font-size:10px!important;font-weight:700!important;color:#94a3b8!important;text-transform:uppercase!important;letter-spacing:.8px!important}
[data-testid="stMetricValue"]{font-family:'Playfair Display',serif!important;font-size:24px!important;font-weight:700!important;color:#0D1B2A!important}
[data-testid="stMetricDelta"]{font-size:11px!important}
::-webkit-scrollbar{width:4px;height:4px}
::-webkit-scrollbar-thumb{background:#cbd5e1;border-radius:99px}
.stAlert{border-radius:10px!important}
</style>
""", unsafe_allow_html=True)

PAL = ['#0F7B8B','#0D1B2A','#12B981','#C9930A','#C0392B','#7C3AED','#13A3B8','#F97316','#EC4899','#059669']

for k,v in {'df':None,'fname':'','chat':[],'api_key':'','aif':{},'fhash':None}.items():
    if k not in st.session_state: st.session_state[k]=v

# ── helpers ──
def nc(df): return df.select_dtypes(include='number').columns.tolist()
def cc(df): return df.select_dtypes(include=['object','category']).columns.tolist()
def dc(df): return df.select_dtypes(include=['datetime','datetimetz']).columns.tolist()

def fmt(v):
    try:
        n=float(v)
        if abs(n)>=1e7: return f"₹{n/1e7:.2f} Cr"
        if abs(n)>=1e5: return f"₹{n/1e5:.2f} L"
        if abs(n)>=1e3: return f"{n/1e3:.1f}K"
        return f"{n:,.1f}"
    except: return str(v)

def plotly_style(title=""):
    return dict(
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family='DM Sans', color='#374151', size=11),
        title=dict(text=title, font=dict(size=13,color='#0D1B2A',family='DM Sans'), x=0, pad=dict(b=8)),
        margin=dict(l=8,r=8,t=44,b=8),
        xaxis=dict(gridcolor='#F1F5F9', linecolor='#E2E8F0', tickfont=dict(size=10), zeroline=False),
        yaxis=dict(gridcolor='#F1F5F9', linecolor='#E2E8F0', tickfont=dict(size=10), zeroline=False),
        legend=dict(bgcolor='rgba(0,0,0,0)', font=dict(size=10), orientation='h', yanchor='bottom', y=1.02),
        colorway=PAL,
        hoverlabel=dict(bgcolor='#0D1B2A', font=dict(color='white', size=11))
    )

def section_header(title, sub=""):
    st.markdown(f"""
    <div style='margin-bottom:20px;padding-bottom:10px;border-bottom:2px solid #E2E8F0'>
      <div style='font-family:Playfair Display,serif;font-size:20px;font-weight:700;color:#0D1B2A'>{title}</div>
      {f"<div style='font-size:12px;color:#94a3b8;margin-top:3px'>{sub}</div>" if sub else ""}
    </div>""", unsafe_allow_html=True)

def highlight_box(items):
    cells = ""
    for label,val,sub in items:
        cells += f"""<div style='text-align:center;padding:0 20px;border-right:1px solid rgba(255,255,255,.1)'>
        <div style='font-size:10px;color:#94a3b8;letter-spacing:.8px;text-transform:uppercase;margin-bottom:6px'>{label}</div>
        <div style='font-family:Playfair Display,serif;font-size:20px;font-weight:700;color:white'>{val}</div>
        <div style='font-size:10px;color:#94a3b8;margin-top:3px'>{sub}</div></div>"""
    st.markdown(f"""<div style='background:linear-gradient(135deg,#0D1B2A,#1A2E45);border-radius:12px;
    padding:20px 10px;border:1px solid rgba(201,147,10,.3);border-top:3px solid #C9930A;
    display:flex;align-items:center;justify-content:space-around;margin-bottom:24px;flex-wrap:wrap;gap:12px'>
    {cells}</div>""", unsafe_allow_html=True)

# ── SIDEBAR ──
with st.sidebar:
    st.markdown("""<div style='padding:16px 4px 8px'>
    <div style='font-family:Playfair Display,serif;font-size:20px;font-weight:700;color:white'>⚡ Board Dashboard</div>
    <div style='font-size:10px;color:#475569;letter-spacing:1px;text-transform:uppercase;margin-top:3px'>AI-Powered Analytics</div>
    </div>""", unsafe_allow_html=True)
    st.markdown("---")

    st.markdown("### Upload Data")
    uploaded = st.file_uploader("", type=['xlsx','xls','csv'], label_visibility='collapsed',
                                 help="Upload any Excel or CSV file")

    st.markdown("### AI Key")
    st.caption("Free at console.anthropic.com")
    api_v = st.text_input("", type="password", placeholder="sk-ant-...",
                           value=st.session_state.api_key, label_visibility='collapsed')
    if api_v != st.session_state.api_key:
        st.session_state.api_key = api_v
        if api_v: st.success("✅ Saved")

    sf = {}
    df0 = st.session_state.df
    if df0 is not None:
        st.markdown("### Filters")
        for col in cc(df0)[:5]:
            opts = sorted(df0[col].dropna().astype(str).unique().tolist())
            if 2<=len(opts)<=40:
                sel = st.multiselect(col, opts, default=[], key=f'sf_{col}')
                if sel: sf[col]=('cat',sel)
        for col in nc(df0)[:2]:
            lo,hi = float(df0[col].min()),float(df0[col].max())
            if lo<hi:
                rng = st.slider(col,lo,hi,(lo,hi),key=f'sf_{col}')
                if rng!=(lo,hi): sf[col]=('num',rng)
        st.markdown("---")
        st.markdown("### Quick Stats")
        st.markdown(f"<div style='font-size:12px;color:#94a3b8'>Rows: <b style='color:white'>{len(df0):,}</b></div>", unsafe_allow_html=True)
        st.markdown(f"<div style='font-size:12px;color:#94a3b8'>Columns: <b style='color:white'>{df0.shape[1]}</b></div>", unsafe_allow_html=True)
        for col in nc(df0)[:3]:
            st.markdown(f"<div style='font-size:12px;color:#94a3b8'>{col}: <b style='color:#13A3B8'>{fmt(df0[col].sum())}</b></div>", unsafe_allow_html=True)
        if st.button("🔄 Reset Filters", use_container_width=True):
            st.session_state.aif={}; st.rerun()
    else:
        sf={}

# ── LOAD FILE ──
if uploaded:
    raw=uploaded.read(); fh=hash(raw)
    if st.session_state.fhash!=fh:
        st.session_state.fhash=fh
        st.session_state.chat=[]; st.session_state.aif={}
        name=uploaded.name.lower()
        try:
            buf=io.BytesIO(raw)
            if name.endswith('.csv'):
                df_new=None
                for enc in ['utf-8','latin-1','cp1252']:
                    try: df_new=pd.read_csv(io.BytesIO(raw),encoding=enc); break
                    except: continue
            elif name.endswith('.xls'):
                df_new=pd.read_excel(buf,engine='xlrd')
            else:
                df_new=pd.read_excel(buf,engine='openpyxl')
            if df_new is not None and len(df_new)>0:
                df_new=df_new.dropna(how='all').dropna(axis=1,how='all').reset_index(drop=True)
                for col in df_new.select_dtypes(include='object').columns:
                    df_new[col]=df_new[col].astype(str).str.strip().replace('nan',pd.NA)
                for col in df_new.select_dtypes(include='object').columns:
                    s=df_new[col].dropna().head(5).astype(str).tolist()
                    if sum(1 for v in s if re.search(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',v))>=3:
                        try: df_new[col]=pd.to_datetime(df_new[col],errors='coerce')
                        except: pass
                st.session_state.df=df_new
                st.session_state.fname=uploaded.name.rsplit('.',1)[0]
        except Exception as e:
            st.error(f"❌ Cannot read file: {e}"); st.stop()

# ── FILTER ──
def get_dff():
    df=st.session_state.df
    if df is None: return None
    r=df.copy()
    for col,(ft,val) in sf.items():
        if col not in r.columns: continue
        if ft=='cat': r=r[r[col].astype(str).isin(val)]
        elif ft=='num': r=r[(r[col]>=val[0])&(r[col]<=val[1])]
    for col,(ft,val) in st.session_state.aif.items():
        if col not in r.columns: continue
        if ft=='exact': r=r[r[col].astype(str)==str(val)]
        elif ft=='contains': r=r[r[col].astype(str).str.contains(str(val),case=False,na=False)]
        elif ft=='min': r=r[pd.to_numeric(r[col],errors='coerce')>=float(val)]
        elif ft=='max': r=r[pd.to_numeric(r[col],errors='coerce')<=float(val)]
    return r.reset_index(drop=True)

# ── HEADER (always shown) ──
fname=st.session_state.fname or "AI Board Dashboard"
dff=get_dff()
filt_on=bool(sf or st.session_state.aif)

st.markdown(f"""
<div style='background:#0D1B2A;padding:0;position:sticky;top:0;z-index:100;box-shadow:0 2px 20px rgba(0,0,0,.3)'>
  <div style='display:flex;align-items:center;justify-content:space-between;padding:13px 28px;border-bottom:3px solid #C9930A'>
    <div style='display:flex;align-items:center;gap:12px'>
      <div style='width:38px;height:38px;background:linear-gradient(135deg,#0F7B8B,#13A3B8);border-radius:8px;
      display:flex;align-items:center;justify-content:center;font-family:Playfair Display,serif;font-size:15px;font-weight:700;color:white'>
      {fname[:2].upper()}</div>
      <div>
        <div style='font-family:Playfair Display,serif;font-size:17px;font-weight:700;color:white'>{fname}</div>
        <div style='font-size:10px;color:#94a3b8;letter-spacing:1px;text-transform:uppercase'>
        Board Analytics Dashboard · {datetime.now().strftime("%d %b %Y")}</div>
      </div>
    </div>
    <div style='display:flex;align-items:center;gap:14px'>
      {"<span style='background:rgba(192,57,43,.2);border:1px solid rgba(192,57,43,.4);color:#F87171;padding:4px 12px;border-radius:20px;font-size:10px;font-weight:700'>🔍 FILTERED</span>" if filt_on else ""}
      <span style='background:rgba(15,123,139,.22);border:1px solid #0F7B8B;color:#13A3B8;padding:4px 12px;border-radius:20px;font-size:10px;letter-spacing:.8px;text-transform:uppercase'>
      {"● Live · "+str(len(dff))+" rows" if dff is not None else "Awaiting Data"}</span>
      <span style='color:#94a3b8;font-size:11px'>{datetime.now().strftime("%H:%M")}</span>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

# ── LANDING ──
if st.session_state.df is None:
    st.markdown("""<div style='padding:80px 60px;text-align:center'>
    <div style='font-size:3rem;margin-bottom:16px'>⚡</div>
    <div style='font-family:Playfair Display,serif;font-size:2.6rem;font-weight:700;color:#0D1B2A;margin-bottom:12px'>
    Upload your data.<br><span style='color:#0F7B8B'>Get a board-ready dashboard.</span></div>
    <div style='color:#64748b;font-size:15px;max-width:500px;margin:0 auto 40px;line-height:1.7'>
    Drop any Excel or CSV file in the sidebar. Instantly get KPI cards, charts, detailed tables, 
    and an AI analyst that reads your real data and answers questions in plain English.</div>
    </div>""", unsafe_allow_html=True)
    c1,c2,c3,c4=st.columns(4)
    for col,icon,title,desc in [(c1,'📊','KPI Cards','Auto-detected metrics with totals, averages, trends'),
                                 (c2,'📈','Smart Charts','Bar, line, donut, scatter from your columns'),
                                 (c3,'📋','Data Tables','Searchable, sortable, exportable'),
                                 (c4,'🤖','AI Analyst','Ask anything — get real answers from your data')]:
        with col:
            st.markdown(f"""<div style='background:white;border:1px solid #e2e8f0;border-top:3px solid #0F7B8B;
            border-radius:12px;padding:22px;text-align:center;box-shadow:0 4px 16px rgba(0,0,0,.06)'>
            <div style='font-size:2rem;margin-bottom:8px'>{icon}</div>
            <div style='font-weight:700;color:#0D1B2A;font-size:14px;margin-bottom:5px'>{title}</div>
            <div style='font-size:12px;color:#64748b;line-height:1.5'>{desc}</div></div>""", unsafe_allow_html=True)
    st.stop()

# ── MAIN DASHBOARD TABS ──
nc_=nc(dff); cc_=cc(dff); dc_=dc(dff)

t1,t2,t3,t4,t5=st.tabs(["📊  Overview","📈  Charts","📋  Data Table","🤖  AI Analyst","⚙️  Settings"])

# ═══════════════════════════ TAB 1: OVERVIEW ═══════════════════════════
with t1:
    # Highlight banner
    hi_items=[]
    for col in nc_[:3]:
        s=dff[col].dropna()
        hi_items.append((f"Total {col}", fmt(s.sum()), f"avg {fmt(s.mean())}"))
    if cc_:
        hi_items.append((f"Unique {cc_[0]}", str(dff[cc_[0]].nunique()), "distinct values"))
    hi_items.append(("Records", f"{len(dff):,}", f"{dff.shape[1]} columns"))
    hi_items.append(("Data Quality", f"{int((1-dff.isnull().mean().mean())*100)}%", "completeness"))
    highlight_box(hi_items[:6])

    section_header("Key Performance Indicators", f"{len(dff):,} records · {datetime.now().strftime('%d %b %Y')}")

    # KPI metrics row
    kpi_cols=st.columns(min(len(nc_[:4])+2, 6))
    colors=['#0F7B8B','#C9930A','#12B981','#0D1B2A','#C0392B','#7C3AED']
    st.markdown("<style>" + "".join([f"div[data-testid='metric-container']:nth-of-type({i+1}){{border-top-color:{colors[i%6]}!important}}" for i in range(12)]) + "</style>", unsafe_allow_html=True)

    with kpi_cols[0]:
        st.metric("🗂️ Total Records", f"{len(dff):,}", f"{dff.shape[1]} columns")
    for i,col in enumerate(nc_[:4]):
        with kpi_cols[i+1]:
            s=dff[col].dropna()
            delta=f"avg {fmt(s.mean())}"
            st.metric(f"Σ {col}", fmt(s.sum()), delta)
    if cc_ and len(kpi_cols)>len(nc_[:4])+1:
        with kpi_cols[-1]:
            st.metric(f"# {cc_[0]}", str(dff[cc_[0]].nunique()), "unique values")

    st.markdown("<br>", unsafe_allow_html=True)
    section_header("Visualizations")

    # Chart row 1
    if nc_ and cc_:
        ch1,ch2=st.columns(2)
        with ch1:
            g=dff.groupby(cc_[0])[nc_[0]].sum().nlargest(12).reset_index()
            fig=px.bar(g,x=cc_[0],y=nc_[0],title=f"{nc_[0]} by {cc_[0]}",
                      color=nc_[0],color_continuous_scale=["#E0F2FE","#0F7B8B","#0D1B2A"])
            fig.update_traces(marker_line_width=0)
            fig.update_coloraxes(showscale=False)
            fig.update_layout(**plotly_style())
            st.plotly_chart(fig,use_container_width=True)
        with ch2:
            vc=dff[cc_[0]].value_counts().head(8)
            fig=px.pie(values=vc.values,names=vc.index.astype(str),hole=0.58,
                      title=f"Share of {cc_[0]}",color_discrete_sequence=PAL)
            fig.update_traces(textfont_size=11)
            fig.update_layout(**plotly_style())
            st.plotly_chart(fig,use_container_width=True)

    # Chart row 2
    if dc_:
        ts=dff.groupby(dc_[0])[nc_[0]].sum().reset_index().sort_values(dc_[0])
        fig=px.area(ts,x=dc_[0],y=nc_[0],title=f"{nc_[0]} over Time",
                   color_discrete_sequence=['#0F7B8B'])
        fig.update_traces(line_width=2.5,fillcolor='rgba(15,123,139,0.1)')
        fig.update_layout(**plotly_style())
        st.plotly_chart(fig,use_container_width=True)
    elif len(nc_)>=2:
        ch3,ch4=st.columns(2)
        with ch3:
            fig=px.scatter(dff.head(500),x=nc_[0],y=nc_[1],color=cc_[0] if cc_ else None,
                          title=f"{nc_[0]} vs {nc_[1]}",color_discrete_sequence=PAL,opacity=0.7)
            fig.update_layout(**plotly_style())
            st.plotly_chart(fig,use_container_width=True)
        with ch4:
            if len(nc_)>=2:
                g2=dff.groupby(cc_[0])[nc_[1]].sum().nlargest(10).reset_index() if cc_ else dff[[nc_[0],nc_[1]]].head(20)
                x_=cc_[0] if cc_ else nc_[0]; y_=nc_[1]
                fig=px.bar(g2,x=x_,y=y_,title=f"{y_} by {x_}",color_discrete_sequence=['#C9930A'])
                fig.update_traces(marker_line_width=0)
                fig.update_layout(**plotly_style())
                st.plotly_chart(fig,use_container_width=True)

    # Summary table
    section_header("Data Summary")
    if nc_:
        summary=dff[nc_].describe().T.round(2)
        summary.columns=[c.title() for c in summary.columns]
        st.dataframe(summary,use_container_width=True)

# ═══════════════════════════ TAB 2: CHARTS ═══════════════════════════
with t2:
    section_header("Build Any Chart", "Choose your columns and chart type")
    if not nc_:
        st.info("No numeric columns found in your data.")
    else:
        r1,r2,r3,r4=st.columns(4)
        with r1: ctype=st.selectbox("Chart Type",["Bar Chart","Line Chart","Donut/Pie","Scatter Plot","Histogram","Box Plot","Area Chart"])
        with r2: xcol=st.selectbox("X Axis / Category",cc_+dc_+nc_)
        with r3: ycol=st.selectbox("Y Axis / Value",nc_)
        with r4:
            copts=["None"]+cc_
            ccol=st.selectbox("Color by (optional)",copts)
            ccol=None if ccol=="None" else ccol

        top_n=st.slider("Max categories to show",5,50,15) if xcol in cc_ else None

        try:
            if ctype=="Bar Chart":
                if xcol in cc_:
                    g=dff.groupby(xcol)[ycol].sum().nlargest(top_n or 15).reset_index()
                    fig=px.bar(g,x=xcol,y=ycol,color=ycol,
                              color_continuous_scale=["#E0F2FE","#0F7B8B","#0D1B2A"],
                              title=f"{ycol} by {xcol} (Top {top_n or 15})")
                    fig.update_coloraxes(showscale=False)
                else:
                    fig=px.bar(dff.sort_values(xcol).head(50),x=xcol,y=ycol,color=ccol,
                              color_discrete_sequence=PAL,title=f"{ycol} by {xcol}")
                fig.update_traces(marker_line_width=0)
            elif ctype=="Line Chart":
                d2=dff.groupby(xcol)[ycol].sum().reset_index() if xcol in cc_ else dff.sort_values(xcol)
                fig=px.line(d2,x=xcol,y=ycol,color=ccol,color_discrete_sequence=PAL,
                           title=f"{ycol} trend over {xcol}")
                fig.update_traces(line_width=2.5)
            elif ctype=="Area Chart":
                d2=dff.groupby(xcol)[ycol].sum().reset_index() if xcol in cc_ else dff.sort_values(xcol)
                fig=px.area(d2,x=xcol,y=ycol,color=ccol,color_discrete_sequence=PAL,
                           title=f"{ycol} area over {xcol}")
            elif ctype=="Donut/Pie":
                if xcol in cc_:
                    g=dff.groupby(xcol)[ycol].sum().nlargest(top_n or 10)
                    fig=px.pie(values=g.values,names=g.index.astype(str),hole=0.55,
                              title=f"{ycol} distribution by {xcol}",color_discrete_sequence=PAL)
                else:
                    fig=px.histogram(dff,x=ycol,color_discrete_sequence=PAL,nbins=20)
            elif ctype=="Scatter Plot":
                fig=px.scatter(dff.head(500),x=xcol,y=ycol,color=ccol,
                              color_discrete_sequence=PAL,opacity=0.7,
                              title=f"{xcol} vs {ycol}",trendline="ols" if xcol in nc_ else None)
            elif ctype=="Histogram":
                fig=px.histogram(dff,x=ycol,color=ccol,nbins=30,
                                color_discrete_sequence=PAL,title=f"Distribution of {ycol}")
            elif ctype=="Box Plot":
                fig=px.box(dff,x=xcol if xcol in cc_ else None,y=ycol,color=ccol,
                          color_discrete_sequence=PAL,title=f"{ycol} distribution")
            fig.update_layout(**plotly_style())
            st.plotly_chart(fig,use_container_width=True)
        except Exception as e:
            st.error(f"Chart error: {e}. Try different column combinations.")

        # Auto grid
        if cc_ and nc_:
            st.markdown("---")
            section_header("Full Chart Grid","All numeric columns visualised")
            gc=st.columns(2)
            for i,col in enumerate(nc_[:8]):
                with gc[i%2]:
                    g=dff.groupby(cc_[0])[col].sum().nlargest(10).reset_index()
                    fig=px.bar(g,x=cc_[0],y=col,title=f"{col} by {cc_[0]}",
                              color_discrete_sequence=[PAL[i%len(PAL)]])
                    fig.update_traces(marker_line_width=0)
                    fig.update_layout(**plotly_style())
                    st.plotly_chart(fig,use_container_width=True)

# ═══════════════════════════ TAB 3: DATA TABLE ═══════════════════════════
with t3:
    section_header("Data Explorer",f"{len(dff):,} records · all columns")
    tc1,tc2,tc3=st.columns([3,1,1])
    with tc1: srch=st.text_input("🔍 Search",placeholder="Type to search all columns...",label_visibility='collapsed')
    with tc2: pg=st.selectbox("Show",[25,50,100,250,500],label_visibility='collapsed')
    with tc3: sb=st.selectbox("Sort by",["—"]+list(dff.columns),label_visibility='collapsed')

    disp=dff.copy()
    if srch:
        mask=disp.apply(lambda c:c.astype(str).str.contains(srch,case=False,na=False))
        disp=disp[mask.any(axis=1)]
    if sb!="—":
        asc=st.checkbox("Ascending",True,key='tbl_asc')
        disp=disp.sort_values(sb,ascending=asc)

    st.caption(f"Showing **{min(pg,len(disp)):,}** of **{len(disp):,}** matching rows")
    st.dataframe(disp.head(pg),use_container_width=True,height=460)

    e1,e2=st.columns(2)
    with e1:
        st.download_button("⬇ Export as CSV",disp.to_csv(index=False).encode(),
                          f"{fname}_export.csv","text/csv",use_container_width=True)
    with e2:
        buf=io.BytesIO()
        with pd.ExcelWriter(buf,engine='openpyxl') as w: disp.to_excel(w,index=False)
        st.download_button("⬇ Export as Excel",buf.getvalue(),f"{fname}_export.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                          use_container_width=True)

# ═══════════════════════════ TAB 4: AI ANALYST ═══════════════════════════
with t4:
    al,ar=st.columns([3,2])

    with ar:
        st.markdown("""<div style='background:white;border:1px solid #e2e8f0;border-radius:12px;
        border-top:3px solid #C9930A;padding:18px'>
        <div style='font-weight:700;color:#0D1B2A;font-size:13px;margin-bottom:12px'>💡 Ask me anything</div>
        </div>""", unsafe_allow_html=True)

        sugg=[f"Give me a complete summary of {fname}",
              f"Which {cc_[0] if cc_ else 'category'} has the highest {nc_[0] if nc_ else 'value'}?",
              f"What are the top 10 {cc_[0] if cc_ else 'items'}?",
              f"Find any outliers or anomalies in {nc_[0] if nc_ else 'the data'}",
              f"Is there a correlation between {nc_[0] if nc_ else 'columns'}?" if len(nc_)>=2 else "Analyse the trends",
              "What trends do you see over time?" if dc_ else "Compare all categories",
              "Give me a board-level executive summary",
              "What should management focus on?",
              "Identify the best and worst performers"]

        for s in sugg[:8]:
            if st.button(s, key=f"s_{s[:20]}", use_container_width=True):
                st.session_state['_pq']=s; st.rerun()

        if st.session_state.aif:
            st.markdown("---")
            st.markdown("**🔍 Active AI Filters**")
            for col,(ft,fv) in st.session_state.aif.items():
                st.caption(f"• {col}: {ft} = {fv}")
            if st.button("✕ Clear AI Filters",use_container_width=True):
                st.session_state.aif={}; st.rerun()

    with al:
        st.markdown("""<div style='background:linear-gradient(135deg,#0D1B2A,#1A2E45);
        border-radius:12px 12px 0 0;padding:14px 18px;border-bottom:3px solid #C9930A;
        display:flex;align-items:center;gap:10px'>
        <span style='font-size:22px'>🤖</span>
        <div><div style='font-size:14px;font-weight:700;color:white'>AI Data Analyst</div>
        <div style='font-size:10px;color:#94a3b8'>Powered by Claude · Reads your actual data</div>
        </div></div>""", unsafe_allow_html=True)

        msgs_html='<div style="background:white;border:1px solid #e2e8f0;border-top:none;padding:16px;height:400px;overflow-y:auto;">'
        if not st.session_state.chat:
            preview=', '.join(dff.columns[:6].tolist())+('...' if len(dff.columns)>6 else '')
            msgs_html+=f"""<div style='background:#F1F5F9;border-radius:12px 12px 12px 2px;
            padding:12px 14px;font-size:13px;line-height:1.7;max-width:92%;font-family:Calibri,sans-serif'>
            👋 Hello! I have loaded <b>{fname}</b> — <b>{len(dff):,} rows</b> with <b>{dff.shape[1]} columns</b>.<br>
            Columns: <b>{preview}</b><br><br>
            Ask me anything in plain English. I will give you specific numbers and insights.</div>"""
        for m in st.session_state.chat:
            if m['role']=='user':
                msgs_html+=f"""<div style='background:linear-gradient(135deg,#0F7B8B,#0D1B2A);color:white;
                border-radius:12px 12px 2px 12px;padding:10px 14px;margin:8px 0 2px auto;
                max-width:86%;font-size:13px;font-family:Calibri,sans-serif'>{m['content']}</div>
                <div style='text-align:right;font-size:9px;color:#94a3b8;margin-bottom:6px'>{m.get('time','')}</div>"""
            elif m.get('is_cmd'):
                msgs_html+=f"""<div style='background:rgba(18,185,129,.08);border:1px solid rgba(18,185,129,.25);
                color:#065f46;border-radius:8px;padding:7px 12px;margin:4px 0;font-size:11px'>⚡ {m['content']}</div>"""
            else:
                msgs_html+=f"""<div style='background:#F1F5F9;border-radius:12px 12px 12px 2px;
                padding:10px 14px;margin:8px 0 2px 0;max-width:92%;font-size:13px;
                line-height:1.7;font-family:Calibri,sans-serif'>{m['content']}</div>
                <div style='font-size:9px;color:#94a3b8;margin-bottom:6px'>{m.get('time','')}</div>"""
        msgs_html+='</div>'
        st.markdown(msgs_html,unsafe_allow_html=True)

        with st.form("cf",clear_on_submit=True):
            ic1,ic2=st.columns([5,1])
            with ic1: uq=st.text_input("",placeholder="Ask anything about your data...",label_visibility='collapsed')
            with ic2: go=st.form_submit_button("Send ➤",use_container_width=True)

        if st.session_state.get('_pq'):
            uq=st.session_state.pop('_pq'); go=True

        if go and uq and uq.strip():
            if not st.session_state.api_key:
                st.error("⚠️ Add your Anthropic API key in the sidebar. Free from console.anthropic.com")
                st.stop()

            st.session_state.chat.append({'role':'user','content':uq,'time':datetime.now().strftime('%H:%M')})

            # Build rich context
            ctx=f"FILE: '{fname}' | {len(dff):,} rows | {dff.shape[1]} columns\n"
            ctx+=f"NUMERIC COLUMNS: {nc_}\nCATEGORY COLUMNS: {cc_}\nDATE COLUMNS: {dc_}\n\n"
            ctx+="STATISTICS:\n"
            for col in nc_[:6]:
                s=dff[col].dropna()
                if len(s): ctx+=f"  {col}: total={fmt(s.sum())}, avg={fmt(s.mean())}, min={fmt(s.min())}, max={fmt(s.max())}, median={fmt(s.median())}\n"
            ctx+="\nCATEGORY TOP VALUES:\n"
            for col in cc_[:4]:
                top=dff[col].value_counts().head(10)
                ctx+=f"  {col}: {dict(zip(top.index.astype(str),top.values))}\n"
            if nc_ and cc_:
                ctx+="\nGROUP AGGREGATES:\n"
                for ncol in nc_[:3]:
                    grp=dff.groupby(cc_[0])[ncol].sum().nlargest(10)
                    ctx+=f"  {ncol} by {cc_[0]}: {dict(zip(grp.index.astype(str),[fmt(v) for v in grp.values]))}\n"
            ctx+=f"\nSAMPLE DATA (first 5 rows):\n{dff.head(5).to_string(index=False)}"

            sys_p=f"""You are a senior data analyst and board advisor AI embedded in an executive analytics dashboard.

The user uploaded an Excel file. Here is ALL the data you need to answer:

{ctx}

YOUR RULES:
1. ALWAYS answer with SPECIFIC numbers from the data above. Never say "I cannot access the data" — it is all shown above.
2. Lead with the most important number or finding.
3. Use **bold** for key figures.
4. 3-5 sentences normally. More detail if asked.
5. End with one clear business recommendation.

After your answer output this JSON (required every time):
```json
{{"filter_col":null,"filter_val":null,"filter_type":"none"}}
```
Set filter_col/filter_val/filter_type only if user wants to filter. Types: exact, contains, min, max, none.
Use null when no filter needed. ALWAYS include the json block."""

            msgs=[]
            for m in st.session_state.chat[-10:]:
                if not m.get('is_cmd') and m['role'] in ('user','assistant'):
                    msgs.append({'role':m['role'],'content':re.sub(r'<[^>]+>','',m['content'])})

            with st.spinner("🤖 Analysing your data..."):
                try:
                    r=requests.post('https://api.anthropic.com/v1/messages',
                        headers={'Content-Type':'application/json','x-api-key':st.session_state.api_key,'anthropic-version':'2023-06-01'},
                        json={'model':'claude-sonnet-4-20250514','max_tokens':1000,'system':sys_p,'messages':msgs},
                        timeout=45)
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
                                lbl={'exact':f"= {fv}",'contains':f"contains '{fv}'",'min':f"≥ {fv}",'max':f"≤ {fv}"}
                                st.session_state.chat.append({'role':'assistant','content':f"Filter applied: {fc} {lbl.get(ft,fv)}",'is_cmd':True})
                        except: pass
                    st.rerun()
                except Exception as e:
                    em=str(e)
                    if '401' in em or 'auth' in em.lower(): em="Invalid API key. Re-enter in sidebar."
                    elif 'timeout' in em.lower(): em="Timed out. Please try again."
                    st.session_state.chat.append({'role':'assistant','content':f"❌ {em}",'time':datetime.now().strftime('%H:%M')})
                    st.rerun()

        if st.session_state.chat:
            if st.button("🗑️ Clear Chat"):
                st.session_state.chat=[]; st.session_state.aif={}; st.rerun()

# ═══════════════════════════ TAB 5: SETTINGS ═══════════════════════════
with t5:
    section_header("Settings & Info")
    st.markdown("**Current File**")
    if dff is not None:
        c1,c2,c3=st.columns(3)
        with c1: st.metric("File Name", fname)
        with c2: st.metric("Total Rows", f"{len(st.session_state.df):,}")
        with c3: st.metric("Columns", st.session_state.df.shape[1])
        st.markdown("**Column Types Detected**")
        type_df=pd.DataFrame({'Column':list(st.session_state.df.columns),
                              'Type':[str(t) for t in st.session_state.df.dtypes],
                              'Non-Null':st.session_state.df.notna().sum().values,
                              'Null':st.session_state.df.isna().sum().values})
        st.dataframe(type_df,use_container_width=True,hide_index=True)
    st.markdown("**To upload a new file**, use the sidebar upload button.")
    st.markdown("**About**: Built with Streamlit + Plotly + Claude AI.")
