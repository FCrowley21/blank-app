import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from zoneinfo import ZoneInfo
import json
from datetime import date, timedelta, datetime, timezone
from supabase import create_client

st.set_page_config(page_title='Running Performance Lab', page_icon='🏃', layout='wide')
SEASON_START=date(2026,11,23)
RUN_TYPES=['running','treadmill_running','trail_running','track_running','indoor_running','virtual_running']
TYPES=['Easy','Recovery','Threshold','Intervals','Long run','Hill sprints','Strides','Race','Strength','Cycling','Swimming','Rest']
BASE_COLS=['Date','Session','Planned km','Actual km','Notes']
EXTRA_COLS=['Duration min','Avg HR','RPE']
COLS=BASE_COLS+EXTRA_COLS
RACE_COLS=['Date','Race','Distance km','Target','Status']
STATUSES=['Target / unverified','Provisional','Confirmed','Completed','Cancelled']

def starter():
    start=date(2026,11,30)
    rows=[]
    for i,total in enumerate([45,48,50,55,42,55,58,60,63,48,63,66,68,70,53]):
        long=round(total*.28); a=round(total*.18); b=round(total*.20)
        distances=[a,b,0,a,0,long,total-2*a-b-long]
        for j,(kind,km) in enumerate(zip(['Easy','Threshold','Rest','Easy','Rest','Long run','Recovery'],distances)):
            rows.append([start+timedelta(days=i*7+j),kind,float(km),None,''])
    return clean_plan(pd.DataFrame(rows,columns=BASE_COLS))

def clean_plan(df):
    df=df.copy()
    for c in EXTRA_COLS:
        if c not in df: df[c]=None
    df=df[COLS].copy()
    for c,lo,hi in [('Duration min',0.01,1440),('Avg HR',20,250),('RPE',1,10)]:
        df[c]=pd.to_numeric(df[c],errors='raise').astype(float)
        if not df[c].dropna().between(lo,hi).all(): raise ValueError(f'Invalid {c}')
    df['Date']=pd.to_datetime(df['Date'],errors='raise').dt.date
    if df['Date'].isna().any(): raise ValueError('Every session needs a date.')
    if not df['Session'].isin(TYPES).all(): raise ValueError('Invalid session type.')
    for c in ['Planned km','Actual km']:
        df[c]=pd.to_numeric(df[c],errors='raise').astype(float)
        if (df[c].dropna()<0).any() or (df[c].dropna()==float('inf')).any(): raise ValueError('Mileage must be finite and non-negative.')
    df['Notes']=df['Notes'].fillna('').astype(str)
    return df

def clean_races(df):
    df=df[RACE_COLS].copy()
    df['Date']=pd.to_datetime(df['Date'],errors='raise').dt.date
    if df['Date'].isna().any(): raise ValueError('Every race needs a date.')
    df['Distance km']=pd.to_numeric(df['Distance km'],errors='raise').astype(float)
    if not ((df['Distance km']>0)&(df['Distance km']<1000)).all(): raise ValueError('Enter valid race distances.')
    for c in ['Race','Target','Status']: df[c]=df[c].fillna('').astype(str)
    return df

def get_database():
    return create_client(st.secrets['supabase']['url'],st.secrets['supabase']['key'])

def snapshot(plan,races,goals):
    return {'plan':json.loads(plan.to_json(orient='records',date_format='iso')),'races':json.loads(races.to_json(orient='records',date_format='iso')),'goals':dict(goals)}

def load_dashboard():
    rows=get_database().table('dashboard_data').select('data,updated_at').eq('id','main').execute().data
    if rows is None: raise RuntimeError('No database response')
    if rows:
        data=rows[0]['data']
        for key,cols in [('plan',BASE_COLS),('races',RACE_COLS)]:
            if not isinstance(data[key],list) or any(not isinstance(r,dict) or not set(cols).issubset(r) for r in data[key]): raise ValueError('Invalid saved records')
        plan=clean_plan(pd.DataFrame(data['plan'],columns=COLS))
        races=clean_races(pd.DataFrame(data['races'],columns=RACE_COLS))
        goals=data['goals']
        if not isinstance(goals['threshold'],str) or not isinstance(goals['pb'],str) or not 0<=int(goals['peak'])<=250: raise ValueError('Invalid saved goals')
        stamp=rows[0]['updated_at']
    else:
        plan=starter()
        races=clean_races(pd.DataFrame([[date(2027,2,21),'6 km Road Race',6.,'22:00','Target / unverified']],columns=RACE_COLS))
        goals={'threshold':'4:23','pb':'17:02','peak':80}; stamp=None
    races=races.loc[~((races['Date']==date(2027,5,3)) & (races['Race'].str.lower().str.contains('6 mile')))].reset_index(drop=True)
    st.session_state.update(plan=plan,races=races,goals=goals,db_stamp=stamp,rev=0,cloud_loaded=True)

def save_dashboard(plan,races,goals):
    if not st.session_state.get('cloud_loaded'): raise RuntimeError('Database not loaded')
    data=snapshot(plan,races,goals)
    stamp=datetime.now(timezone.utc).isoformat()
    db=get_database().table('dashboard_data')
    old=st.session_state.db_stamp
    if old is None:
        result=db.insert({'id':'main','data':data,'updated_at':stamp}).execute()
    else:
        result=db.update({'data':data,'updated_at':stamp}).eq('id','main').eq('updated_at',old).execute()
    if not result.data: raise RuntimeError('Record changed in another session or save not confirmed')
    st.session_state.update(plan=plan,races=races,goals=goals,db_stamp=result.data[0]['updated_at'],rev=st.session_state.rev+1,flash='Saved to Supabase')

if not st.session_state.get('cloud_loaded') or st.session_state.get('schema_version')!=32:
    try:
        load_dashboard()
        st.session_state.schema_version=32
    except Exception:
        st.error('Could not load the database. Saving is disabled to protect existing records.')
        if st.button('Retry connection'): st.rerun()
        st.stop()

st.markdown('''<style>div[data-testid="stMetric"] {background:#F3F2EE;padding:16px;border:1px solid #D5D5D5;border-radius:12px;} div[data-testid="stMetricValue"] {font-weight:650;} .block-container {padding-top:1.5rem;padding-bottom:1.5rem;} h1,h2,h3 {color:#123C58 !important;} [data-testid="stAppViewContainer"] {background:#FFFFFF;} [data-testid="stSidebar"] {background:#123C58;} [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p, [data-testid="stSidebar"] h1, [data-testid="stSidebar"] label, [data-testid="stSidebar"] label p, [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color:#FFFFFF !important;} [data-testid="stSidebar"] [role="radiogroup"] label {padding:3px 6px;} [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:#31566F;border-left:3px solid #E87524;border-radius:6px;}</style>''',unsafe_allow_html=True)
st.sidebar.title('🏃 Performance Lab')
page=st.sidebar.radio('Navigation',['Overview','Training Planner','Race Calendar','Race Predictions','Settings & Backup','Performance','Garmin Connect','Personal Bests','Calculators','Recovery','Shoe Tracker','Advanced Analytics'])
st.sidebar.caption('Version 3.7 · Compact overview')
st.sidebar.success('Database loaded')
if st.session_state.db_stamp: st.sidebar.caption('Last saved: '+str(st.session_state.db_stamp))
else: st.sidebar.info('Starter plan — not yet saved')
if st.sidebar.button('Reload from database'):
    st.session_state.cloud_loaded=False
    st.rerun()
if page!='Overview':
    st.title('Running Performance Lab')
    st.caption('2027 Training & Racing Season')
if st.session_state.get('flash'): st.success(st.session_state.pop('flash'))
plan=st.session_state.plan; races=st.session_state.races; goals=st.session_state.goals

def format_pace(v):
    if pd.isna(v): return '—'
    seconds=round(v*60)
    return f'{seconds//60}:{seconds%60:02d}/km'

def seconds(text):
    parts=str(text).strip().split(':')
    if len(parts) not in (2,3) or any(not x.isdigit() for x in parts): raise ValueError('Use MM:SS or HH:MM:SS')
    vals=list(map(int,parts))
    if vals[-1]>=60 or (len(vals)==3 and vals[-2]>=60): raise ValueError('Invalid time')
    value=sum(v*60**i for i,v in enumerate(reversed(vals)))
    if value<=0: raise ValueError('Time must be positive')
    return value
def clock(v):
    n=round(v); h,r=divmod(n,3600); m,sec=divmod(r,60)
    return f'{h}:{m:02d}:{sec:02d}' if h else f'{m}:{sec:02d}'

def weekly():
    d=plan.copy(); d['Week']=pd.to_datetime(d['Date']).dt.to_period('W-SUN').dt.start_time
    return d.groupby('Week')[['Planned km','Actual km']].sum(min_count=1).reset_index()

def countdowns():
    upcoming=races[races['Date']>=datetime.now(ZoneInfo("Europe/Dublin")).date()].sort_values('Date').head(4)
    if upcoming.empty: st.info('No upcoming races entered.')
    for _,r in upcoming.iterrows():
        with st.container(border=True):
            a,b,c=st.columns([2,1,1]); a.subheader(str(r['Race'])); a.caption(f"{r['Date']:%d/%m/%Y} · {r['Status']}")
            b.metric('Days to go',(r['Date']-datetime.now(ZoneInfo("Europe/Dublin")).date()).days); c.metric('Target',str(r['Target']))

def fill_garmin_fields(subset, records):
    updated=subset.copy(); changed=0; skipped=0
    for day in sorted(set(r['activity_date'] for r in records)):
        group=[r for r in records if r['activity_date']==day and r.get('activity_type') in RUN_TYPES]
        if not group: continue
        idx=updated.index[updated['Date']==date.fromisoformat(day)].tolist()
        if len(idx)!=1: skipped+=1; continue
        i=idx[0]
        if updated.at[i,'Session'] not in ['Easy','Recovery','Threshold','Intervals','Long run','Hill sprints','Strides','Race']: skipped+=1; continue
        if any(r.get('distance_km') is None or r.get('duration_seconds') is None for r in group): skipped+=1; continue
        km=sum(r['distance_km'] for r in group); sec=sum(r['duration_seconds'] for r in group)
        if km<=0 or sec<=0: skipped+=1; continue
        existing=updated.at[i,'Actual km']
        existing_duration=updated.at[i,'Duration min']
        if pd.notna(existing) and (existing<=0 or abs(existing-km)>0.1): skipped+=1; continue
        if pd.notna(existing_duration) and abs(existing_duration-sec/60)>1: skipped+=1; continue
        filled=False
        if pd.isna(existing):
            updated.at[i,'Actual km']=km; filled=True
        if pd.isna(existing_duration):
            updated.at[i,'Duration min']=sec/60; filled=True
        if pd.isna(updated.at[i,'Avg HR']) and all(r.get('average_hr') is not None for r in group):
            hr=sum(r['average_hr']*r['duration_seconds'] for r in group)/sec
            if 20<=hr<=250:
                updated.at[i,'Avg HR']=hr; filled=True
        if filled: changed+=1
    return updated, changed, skipped

# Automatically fill missing fields on app reruns; never replace manual values.
try:
    records=get_database().table('garmin_activities').select('*').gte('activity_date',SEASON_START.isoformat()).lte('activity_date',datetime.now(ZoneInfo("Europe/Dublin")).date().isoformat()).limit(1000).execute().data or []
    updated, changed, skipped=fill_garmin_fields(plan.reset_index(drop=True),records)
    if changed:
        save_dashboard(clean_plan(updated),races,goals)
        plan=st.session_state.plan
        st.session_state.pop('flash',None)
        st.sidebar.success(f'Garmin filled {changed} training days')
except Exception as e:
    st.sidebar.warning(f'Automatic planner fill unavailable: {type(e).__name__}. Manual fill remains available.')

if page=='Overview':
    import html
    today=datetime.now(ZoneInfo('Europe/Dublin')).date()
    monday=pd.Timestamp(today-timedelta(days=today.weekday()))
    runs=sorted([r for r in globals().get('records',[]) if r.get('activity_type') in RUN_TYPES],key=lambda r:(r['activity_date'],r['activity_id']),reverse=True)
    overview_plan=plan.copy()
    daily={}
    for r in runs:
        if r.get('distance_km') is not None:
            day=date.fromisoformat(r['activity_date']); daily[day]=daily.get(day,0)+float(r['distance_km'])
    overview_plan.loc[overview_plan['Date'].isin(daily),'Actual km']=float('nan')
    if daily:
        overview_plan=pd.concat([overview_plan,pd.DataFrame([{'Date':day,'Actual km':km,'Planned km':float('nan')} for day,km in daily.items()])],ignore_index=True)
    overview_plan=overview_plan[overview_plan['Date']>=SEASON_START].copy()
    overview_plan.loc[overview_plan['Date']>today,'Actual km']=float('nan')
    overview_plan['Week']=pd.to_datetime(overview_plan['Date']).dt.to_period('W-SUN').dt.start_time
    w=overview_plan.groupby('Week')[['Planned km','Actual km']].sum(min_count=1).reset_index()
    current=w[w['Week']==monday]
    planned=current['Planned km'].iloc[0] if not current.empty else None
    actual=current['Actual km'].iloc[0] if not current.empty else None
    def esc(v): return html.escape(str(v))
    def fmt(v,suffix='',digits=1): return f'{v:.{digits}f}{suffix}' if pd.notna(v) else '—'
    def tile(label,value,detail):
        st.markdown(f'<div style="background:#F3F2EE;border:1px solid #E5E5E0;border-radius:14px;padding:12px;min-height:86px"><div style="color:#627181;font-size:13px;font-weight:600">{esc(label)}</div><div style="color:#123C58;font-size:26px;font-weight:750;margin:3px 0">{esc(value)}</div><div style="color:#627181;font-size:12px">{esc(detail)}</div></div>',unsafe_allow_html=True)
    st.markdown('<div style="color:#E87524;font-weight:700;letter-spacing:2px;font-size:12px">SEASON COMMAND CENTRE</div>',unsafe_allow_html=True)
    st.header('Training overview')
    st.caption(f'{today:%A, %d %B %Y} · Week beginning {monday:%d %B}')
    vo=next((r for r in runs if r.get('vo2_max') is not None),None)
    cols=st.columns(4)
    for col,items in zip(cols,[('Weekly mileage',fmt(actual,' km'),f'{fmt(planned," km")} planned'),('VO₂ max',fmt(vo['vo2_max'],digits=0) if vo else '—',f"Garmin · {vo['activity_date']}" if vo else 'No measurement'),('Threshold pace',goals['threshold']+'/km','Manual estimate'),('Lifetime 5K PB',goals['pb'],'Historical personal best')]):
        with col: tile(*items)
    with st.container(border=True):
        st.markdown('**Weekly mileage target**')
        if pd.notna(actual) and pd.notna(planned) and planned>0:
            st.progress(min(1.,max(0.,actual/planned)),text=f'{100*actual/planned:.0f}% complete · {max(0,planned-actual):.1f} km remaining')
        else: st.caption('Awaiting logged mileage or a weekly target.')
    left,right=st.columns([2,1])
    with left:
        with st.container(border=True):
            st.subheader('Mileage progression')
            period=st.radio('Mileage period',['Weekly','Monthly'],horizontal=True,label_visibility='collapsed')
            chart=w.rename(columns={'Week':'Period'}).sort_values('Period')
            cutoff=monday
            if period=='Monthly':
                monthly=overview_plan.copy(); monthly['Period']=pd.to_datetime(monthly['Date']).dt.to_period('M').dt.start_time
                chart=monthly.groupby('Period')[['Planned km','Actual km']].sum(min_count=1).reset_index(); cutoff=pd.Timestamp(today).to_period('M').start_time
            past=chart[chart['Period']<=cutoff]; future=chart[chart['Period']>cutoff]
            fig=go.Figure()
            for frame,col,name,color in [(past,'Actual km','Actual','#22A66D'),(future,'Planned km','Planned','#123C58')]:
                fig.add_scatter(x=frame['Period'],y=frame[col],mode='lines+markers',name=name,line=dict(color=color,width=3),marker=dict(size=7),fill='tozeroy',fillcolor='rgba(34,166,109,0.18)' if name=='Actual' else 'rgba(18,60,88,0.13)',connectgaps=False,hovertemplate='%{x|%d %b}<br>%{y:.2f} km<extra></extra>')
            a=past.dropna(subset=['Actual km']); b=future.dropna(subset=['Planned km'])
            if not a.empty and not b.empty:
                fig.add_scatter(x=[a.iloc[-1]['Period'],b.iloc[0]['Period']],y=[a.iloc[-1]['Actual km'],b.iloc[0]['Planned km']],mode='lines',line=dict(color='#123C58',dash='dot'),showlegend=False,hoverinfo='skip')
            fig.update_layout(template='plotly_white',height=260,margin=dict(l=12,r=12,t=20,b=12),legend=dict(orientation='h',y=1.12),yaxis_title='Distance (km)',hovermode='x unified')
            fig.update_xaxes(tickformat='%d %b' if period=='Weekly' else '%b %Y',showgrid=False); fig.update_yaxes(rangemode='tozero',gridcolor='#E8E8E5')
            st.plotly_chart(fig,use_container_width=True)
            st.caption('Garmin totals override manual mileage on imported days. Future values are saved plans; current period is partial.')
    with right:
        with st.container(border=True):
            st.subheader('Latest run')
            if runs:
                r=runs[0]; km=r.get('distance_km'); sec=r.get('duration_seconds')
                st.markdown(f'<div style="color:#B65B16;font-size:12px;font-weight:700">{esc(r["activity_date"])}</div><div style="font-size:19px;font-weight:700;color:#123C58">{esc(r.get("activity_name") or "Run")}</div><div style="font-size:34px;font-weight:750;color:#123C58">{esc(fmt(km," km",2))}</div>',unsafe_allow_html=True)
                x,y=st.columns(2); x.caption('Average pace'); x.markdown('**'+(format_pace(sec/60/km) if sec and km and km>0 else '—')+'**'); y.caption('Average HR'); y.markdown('**'+fmt(r.get('average_hr'),' bpm',0)+'**')
                st.caption('Duration: '+(clock(sec) if sec else '—'))
            else: st.info('No imported running activities.')
    st.subheader('This week’s training')
    session_colors={
        'Easy':('#EAF5EE','#27864A'), 'Recovery':('#E5F5F2','#0D9488'),
        'Threshold':('#FFF0DF','#B96505'), 'Intervals':('#FDEBEC','#C62828'),
        'Long run':('#E8F0FC','#2563EB'), 'Hill sprints':('#F3E9FC','#9333EA'),
        'Strides':('#F3E9FC','#9333EA'), 'Race':('#FFF5D6','#946900'),
        'Rest':('#F1F2F4','#737B87'), 'Strength':('#EDEAF8','#6554A4'),
        'Cycling':('#E5F3FA','#16749B'), 'Swimming':('#E5F3FA','#16749B'),
    }
    days=st.columns(7)
    for i,col in enumerate(days):
        day=monday.date()+timedelta(days=i); rows=plan[plan['Date']==day]
        logged=overview_plan[overview_plan['Date']==day]['Actual km'].sum(min_count=1)
        target=rows['Planned km'].sum(min_count=1)
        session=' / '.join(rows['Session'].tolist()) or 'Unplanned'
        kinds=rows['Session'].unique().tolist()
        bg,accent=session_colors.get(kinds[0],('#F1F2F4','#737B87')) if len(kinds)==1 else ('#F1F2F4','#737B87')
        border=accent if day==today else '#E1E5E8'
        status='Today' if day==today else ('Mileage logged' if pd.notna(logged) and logged>0 else '')
        with col:
            st.markdown(f'<div style="background:{bg};border:1px solid {border};border-top:5px solid {accent};border-radius:12px;padding:12px;min-height:105px;overflow-wrap:anywhere"><div style="color:{accent};font-size:12px;font-weight:700">{day:%a %d}</div><div style="color:#123C58;font-weight:700;margin:3px 0">{esc(session)}</div><div style="color:{accent};font-size:21px;font-weight:750">{esc(fmt(target," km"))}</div><div style="color:#526171;font-size:12px;margin-top:6px">Logged: {esc(fmt(logged," km"))}</div><div style="color:{accent};font-size:11px;font-weight:600;margin-top:5px">{esc(status)}</div></div>',unsafe_allow_html=True)
    left,right=st.columns([2,1])
    with left:
        with st.container(border=True):
            st.subheader('Recent activities')
            if not runs: st.info('No imported running activities.')
            recent=[]
            for r in runs[:5]:
                km=r.get('distance_km'); sec=r.get('duration_seconds')
                recent.append({'Activity':r.get('activity_name') or 'Run','Date':r['activity_date'],'Distance':fmt(km,' km',2),'Pace':format_pace(sec/60/km) if sec and km and km>0 else '—','Time':clock(sec) if sec else '—','HR':fmt(r.get('average_hr'),' bpm',0)})
            if recent: st.dataframe(pd.DataFrame(recent),hide_index=True,use_container_width=True,height=35*(len(recent)+1)+3)
    with right:
        upcoming=races[(races['Date']>=today)&(~races['Status'].isin(['Cancelled','Completed']))].sort_values('Date')
        if not upcoming.empty:
            r=upcoming.iloc[0]; pace='—'
            try: pace=format_pace(seconds(r['Target'])/60/float(r['Distance km']))
            except (ValueError,TypeError,ZeroDivisionError): pass
            st.markdown(f'<div style="background:#123C58;color:white;border-radius:16px;padding:14px"><div style="color:#FFAC72;font-size:12px;letter-spacing:2px;font-weight:700">NEXT RACE</div><div style="font-size:23px;font-weight:700;margin:14px 0 4px">{esc(r["Race"])}</div><div style="color:#D6E2EA">{r["Date"]:%d %B %Y} · {esc(r["Status"])}</div><div style="font-size:38px;font-weight:750;line-height:1.2;margin-top:6px">{(r["Date"]-today).days}</div><div style="color:#D6E2EA">DAYS TO GO</div><hr style="border:0;border-top:1px solid #547084;margin:8px 0"><div style="display:flex;justify-content:space-between;gap:12px"><div>Target time<br><b style="font-size:24px">{esc(r["Target"])}</b></div><div>Target pace<br><b style="font-size:20px">{esc(pace)}</b></div></div></div>',unsafe_allow_html=True)
        else: st.info('No upcoming races entered.')
        month=overview_plan[overview_plan['Date'].map(lambda d:d.year==today.year and d.month==today.month)]
        tile('Monthly mileage',fmt(month['Actual km'].sum(min_count=1),' km'),f'{today:%B} · {fmt(month["Planned km"].sum(min_count=1)," km")} planned')
    with st.expander("Recovery and shoe rotation",expanded=False):
        with st.container(border=True):
            st.subheader('Recovery snapshot')
            try:
                health=get_database().table('garmin_health_daily').select('calendar_date,resting_hr,min_hr,max_hr,hrv_ms,sleep_seconds,body_battery_max').lt('calendar_date',today.isoformat()).order('calendar_date',desc=True).limit(1).execute().data or []
                if health:
                    h=health[0]; st.caption(h['calendar_date']+' · latest stored day'); r=h.get('resting_hr'); lo=h.get('min_hr'); hi=h.get('max_hr')
                    if r is not None and (not 20<=r<=100 or (lo is not None and r<lo) or (hi is not None and r>hi) or (lo is not None and hi is not None and lo>hi)): r=None
                    a,b=st.columns(2); a.metric('Resting HR',fmt(r,' bpm',0)); b.metric('HRV',fmt(h.get('hrv_ms'),' ms',0)); a.metric('Sleep',fmt(h['sleep_seconds']/3600,' h') if h.get('sleep_seconds') else '—'); b.metric('Body Battery max',fmt(h.get('body_battery_max'),digits=0)); st.caption('Limited watch wear may affect readings.')
                else: st.caption('No wellness records available.')
            except Exception: st.caption('Wellness data unavailable.')
        with st.container(border=True):
            st.subheader('Shoe rotation')
            defaults=[dict(id='vomero',name='Nike Vomero Plus',baseline=94.6,target=800.,retired=False),dict(id='vaporfly',name='Nike Vaporfly 4',baseline=10.,target=300.,retired=False),dict(id='evosl',name='Adidas Adizero EVO SL',baseline=8.,target=600.,retired=False)]
            shoes=[s for s in goals.get('shoes',defaults) if not s.get('retired')]; assignments=goals.get('shoe_assignments',{})
            if not shoes: st.caption('No active shoes.')
            for s in shoes:
                km=float(s['baseline'])+sum(r.get('distance_km') or 0 for r in runs if r['activity_date']>'2026-12-09' and assignments.get(str(r['activity_id']))==s['id']); target=float(s['target'])
                st.markdown('**'+esc(s['name'])+'**'); st.progress(min(1.,max(0.,km/target)),text=f'{km:.1f} / {target:g} km · {max(0,target-km):.1f} km remaining')
            st.caption('Confirmed assignments only. See Shoe Tracker for full history and management. Overview uses the loaded season activity history.')
elif page=='Training Planner':
    st.header('Training planner')
    chosen=st.date_input('Select any date in the week',datetime.now(ZoneInfo("Europe/Dublin")).date(),format='DD/MM/YYYY')
    start=chosen-timedelta(days=chosen.weekday()); end=start+timedelta(days=6)
    mask=(plan['Date']>=start)&(plan['Date']<=end)
    subset=plan.loc[mask].copy().reset_index(drop=True)
    if subset.empty: subset=clean_plan(pd.DataFrame([[start+timedelta(days=i),'Rest',0.,None,''] for i in range(7)],columns=BASE_COLS))
    st.caption(f'{start:%d/%m/%Y} – {end:%d/%m/%Y}')
    st.caption('Garmin integration: fill empty actual fields for unambiguous single-session dates. Existing entries are preserved.')
    if st.button('Fill empty fields from Garmin for this week'):
        try:
            records=get_database().table('garmin_activities').select('*').gte('activity_date',max(start,SEASON_START).isoformat()).lte('activity_date',end.isoformat()).limit(1000).execute().data or []
            updated, changed, skipped=fill_garmin_fields(subset, records)
            if changed:
                save_dashboard(pd.concat([plan.loc[~mask],clean_plan(updated)],ignore_index=True).sort_values('Date'),races,goals)
                st.session_state.flash=f'Filled {changed} days from Garmin; skipped {skipped} dates with conflicting entries or ambiguous sessions.'
                st.rerun()
            else: st.info(f'No empty matching sessions filled. Skipped {skipped} dates; review manually if needed.')
        except Exception as e: st.error(f'Garmin planner update failed: {type(e).__name__}')

    st.caption('Optional: enter total session minutes, average heart rate and whole-session RPE (1–10). Pace is calculated after saving.')
    with st.form('week_editor'):
        edited=st.data_editor(subset,num_rows='dynamic',hide_index=True,use_container_width=True,key=f'week_{start}_{st.session_state.rev}',column_config={'Date':st.column_config.DateColumn(format='DD/MM/YYYY',required=True),'Session':st.column_config.SelectboxColumn(options=TYPES,required=True),'Planned km':st.column_config.NumberColumn(min_value=0.,format='%.2f'),'Actual km':st.column_config.NumberColumn(min_value=0.,format='%.2f'),'Duration min':st.column_config.NumberColumn(min_value=0.01,max_value=1440.,format='%.2f'),'Avg HR':st.column_config.NumberColumn(min_value=20.,max_value=250.,format='%.0f'),'RPE':st.column_config.NumberColumn(min_value=1.,max_value=10.,format='%.1f')})
        save=st.form_submit_button('Save training week',type='primary')
    if save:
        try:
            edited=clean_plan(edited)
            if not edited['Date'].between(start,end).all(): raise ValueError('Dates must stay within the selected week.')
        except Exception: st.error('Invalid training data. Check dates, session types, mileage, duration, heart rate and RPE.')
        else:
            try: save_dashboard(pd.concat([plan.loc[~mask],edited],ignore_index=True).sort_values('Date'),races,goals)
            except Exception: st.error('Save not confirmed. Your edits have not been accepted into the local saved plan. Check connection or reload if another session changed the record.')
            else: st.rerun()
    a,b=st.columns(2); a.metric('Saved planned mileage',f"{subset['Planned km'].sum():.1f} km"); actual=subset['Actual km'].sum(min_count=1); b.metric('Saved actual mileage',f'{actual:.1f} km' if pd.notna(actual) else '—')
    pace=subset['Duration min']/subset['Actual km'].where(subset['Actual km']>0)
    st.dataframe(pd.DataFrame({'Date':subset['Date'],'Session':subset['Session'],'Average pace':pace.where(subset['Session'].isin(['Easy','Recovery','Threshold','Intervals','Long run','Hill sprints','Strides','Race'])).map(format_pace),'Session load':subset['Duration min']*subset['RPE']}),hide_index=True)
    st.subheader('All training weeks'); st.dataframe(weekly(),hide_index=True,use_container_width=True)
elif page=='Race Calendar':
    st.header('Race calendar'); countdowns()
    with st.form('race_editor'):
        edited=st.data_editor(races,num_rows='dynamic',hide_index=True,use_container_width=True,key=f'races_{st.session_state.rev}',column_config={'Date':st.column_config.DateColumn(format='DD/MM/YYYY',required=True),'Distance km':st.column_config.NumberColumn(min_value=0.01,format='%.3f'),'Status':st.column_config.SelectboxColumn(options=STATUSES)})
        save=st.form_submit_button('Save races',type='primary')
    if save:
        try: updated=clean_races(edited)
        except Exception: st.error('Invalid race data. Check dates and distances.')
        else:
            try: save_dashboard(plan,updated,goals)
            except Exception: st.error('Save not confirmed. Check connection or reload if another session changed the record.')
            else: st.rerun()
elif page=='Race Predictions':
    import math, html
    def race_card(label,value,detail='',dark=False,accent='#B65B16'):
        bg='#123C58' if dark else '#F3F2EE'
        fg='#FFFFFF' if dark else '#123C58'
        sub='#FFB77D' if dark else accent
        esc=lambda x:html.escape(str(x))
        st.markdown(f'<div style="background:{bg};border:1px solid {bg};border-top:4px solid #E87524;border-radius:12px;padding:15px 18px;min-height:110px"><div style="font-size:13px;font-weight:600;color:{sub}">{esc(label)}</div><div style="font-size:30px;font-weight:750;color:{fg};line-height:1.35">{esc(value)}</div><div style="font-size:13px;color:{sub};font-weight:600">{esc(detail)}</div></div>',unsafe_allow_html=True)
    def target_gap(gap):
        minutes,secs=divmod(abs(gap),60)
        return f'{minutes}:{secs:02d} ' + ('behind target' if gap>0 else 'ahead of target' if gap<0 else 'on target')
    st.header('Race predictions & target tracking')
    st.caption('Race equivalents from confirmed maximal efforts · Riegel exponent 1.06')
    today=datetime.now(ZoneInfo('Europe/Dublin')).date()
    def predict(e,d): return e['seconds']*(d/e['km'])**1.06
    efforts=sorted(goals.get('race_efforts',[]),key=lambda e:e['date'])
    distances={'3 km':3,'5 km':5,'6 km':6,'10 km':10,'Half marathon':21.0975,'Marathon':42.195}
    latest=efforts[-1] if efforts else None
    st.subheader('Current race equivalents')
    for offset in range(0,len(distances),3):
        cols=st.columns(3)
        for col,(name,d) in zip(cols,list(distances.items())[offset:offset+3]):
            with col:
                t=predict(latest,d) if latest else None
                race_card(name,clock(t) if t is not None else '—',format_pace(t/60/d) if t is not None else 'No confirmed reference effort')
    a,b=st.columns(2)
    vdot=None
    if latest:
        v=latest['km']*1000/(latest['seconds']/60); t=latest['seconds']/60
        vdot=(-4.60+0.182258*v+0.000104*v*v)/(0.8+0.1894393*math.exp(-0.012778*t)+0.2989558*math.exp(-0.1932605*t))
    with a: race_card('Race-derived VDOT',f'{vdot:.1f}' if vdot is not None else '—','From confirmed maximal effort',dark=True)
    vo=[r for r in globals().get('records',[]) if r.get('activity_type') in RUN_TYPES and r.get('vo2_max') is not None]
    vo=sorted(vo,key=lambda r:r.get('start_time') or '',reverse=True)
    with b: race_card('Garmin VO₂ max',f"{vo[0]['vo2_max']:.1f}" if vo else '—','Latest estimate · '+vo[0]['activity_date'] if vo else 'No imported estimate',dark=True)
    if latest:
        st.caption(f"Reference: {latest['name']} · {latest['date']} · {latest['km']:.2f} km in {clock(latest['seconds'])}. Age: {(today-date.fromisoformat(latest['date'])).days} days.")
    else: st.info('Add a confirmed race or maximal effort using the form at the bottom of this page.')
    st.caption('Equivalents assume comparable maximal efforts and distance-specific endurance. VDOT is race-derived; Garmin VO₂ max is a separate estimate. These are not Garmin race predictions.')
    st.subheader('Prediction progression')
    selected=st.selectbox('Prediction progression distance',list(distances),index=1)
    if efforts:
        d=distances[selected]
        daily={}
        for e in efforts: daily[e['date']]=min(daily.get(e['date'],float('inf')),predict(e,d))
        fig=go.Figure(go.Scatter(x=list(daily),y=list(daily.values()),mode='lines+markers',name='Race equivalent',customdata=[clock(v) for v in daily.values()],hovertemplate='%{x}: %{customdata}<extra></extra>',line=dict(color='#E87524',width=3),marker=dict(size=8)))
        lo,hi=min(daily.values()),max(daily.values()); step=max(15,math.ceil((hi-lo)/6/15)*15)
        ticks=list(range(max(0,int(lo//step)*step-step),int(hi//step)*step+2*step,step))
        fig.update_layout(template='plotly_white',paper_bgcolor='#FFFFFF',plot_bgcolor='#FFFFFF',title=f'{selected} race-equivalent progression',yaxis=dict(tickvals=ticks,ticktext=[clock(v) for v in ticks],autorange='reversed',gridcolor='#E5E7EB'),xaxis=dict(type='date',gridcolor='#E5E7EB'))
        st.plotly_chart(fig,use_container_width=True)
        st.caption('Best equivalent per recorded day. Lower times are better. No values are invented between efforts.')
    else: st.info('Prediction history will appear here after you save a confirmed effort.')
    st.subheader('Upcoming race targets')
    upcoming=races[(races['Date']>=today)&(~races['Status'].isin(['Cancelled','Completed']))].sort_values('Date')
    for i,r in upcoming.iterrows():
        with st.container(border=True):
            st.markdown(f"**{r['Race']}** · {r['Date']:%d %b %Y} · {r['Status']}")
            a,b,c=st.columns(3)
            with a: race_card('Days to race',(r['Date']-today).days)
            try: target=seconds(r['Target'])
            except ValueError:
                with b: race_card('Target','—')
                continue
            d=float(r['Distance km'])
            with b: race_card('Target pace',format_pace(target/60/d),f'Finish target: {clock(target)}')
            if efforts:
                estimate=predict(latest,d); gap=round(estimate-target)
                with c: race_card('Race equivalent',clock(estimate),target_gap(gap),accent='#B65B16' if gap>0 else '#27864A')
            with st.expander('Even-pace race splits'):
                points=list(range(1,int(d)+1)); points += [d] if not points or d>points[-1]+1e-8 else []
                st.dataframe(pd.DataFrame([{'Distance km':round(k,3),'Elapsed target':clock(target*k/d)} for k in points]),hide_index=True)
    st.caption(f"Saved threshold estimate: {goals['threshold']}/km. This is a manual setting, not a race-derived measurement.")
    st.divider()
    st.subheader('Manage race results')
    with st.expander('Add verified race or maximal effort',expanded=False):
        candidates=[r for r in globals().get('records',[]) if r.get('activity_type') in RUN_TYPES and (r.get('distance_km') or 0)>0 and (r.get('duration_seconds') or 0)>0]
        candidates=sorted(candidates,key=lambda r:r['start_time'],reverse=True)
        choice=st.selectbox('Optional Garmin activity to use as reference',[None]+list(range(len(candidates))),format_func=lambda i:'Manual entry' if i is None else f"{candidates[i]['activity_date']} · {candidates[i]['activity_name']} · {candidates[i]['distance_km']:.2f} km")
        ref=candidates[choice] if choice is not None else None
        with st.form('race_effort',clear_on_submit=True):
            day=st.date_input('Effort date',date.fromisoformat(ref['activity_date']) if ref else today,max_value=today)
            km=st.number_input('Official distance (km)',min_value=0.1,max_value=100.,value=round(ref['distance_km'],3) if ref and .1<=ref['distance_km']<=100 else 5.,format='%.3f')
            time=st.text_input('Finish time (MM:SS or HH:MM:SS)',clock(ref['duration_seconds']) if ref else '')
            label=st.text_input('Race / effort name',str(ref.get('activity_name') or '') if ref else '')
            confirmed=st.checkbox('This was a maximal effort; distance and finish time are correct')
            submit=st.form_submit_button('Save effort')
        if submit:
            try:
                if not confirmed: raise ValueError('Confirm the effort first')
                entry={'date':day.isoformat(),'km':float(km),'seconds':seconds(time),'name':label.strip() or 'Maximal effort'}
                new=[e for e in efforts if (e['date'],e['km'],e['name'])!=(entry['date'],entry['km'],entry['name'])]+[entry]
                save_dashboard(plan,races,{**goals,'race_efforts':new})
            except Exception as exc: st.error(f'Could not save effort: {exc}')
            else: st.rerun()
    with st.expander('View or remove saved efforts',expanded=False):
        if not efforts: st.info('No saved efforts yet.')
        else:
            st.dataframe(pd.DataFrame([{'Date':e['date'],'Effort':e['name'],'Distance km':e['km'],'Time':clock(e['seconds'])} for e in efforts]),hide_index=True)
            remove=st.selectbox('Remove an incorrect effort',[-1]+list(range(len(efforts))),format_func=lambda i:'Select effort' if i==-1 else f"{efforts[i]['date']} · {efforts[i]['name']} · {clock(efforts[i]['seconds'])}")
            if st.button('Delete selected effort',disabled=remove==-1):
                try: save_dashboard(plan,races,{**goals,'race_efforts':[e for i,e in enumerate(efforts) if i!=remove]})
                except Exception: st.error('Save not confirmed; reload database.')
                else: st.rerun()
elif page=='Settings & Backup':
    st.header('Settings & Backup')
    with st.form('goals'):
        threshold=st.text_input('Estimated threshold pace (min/km)',goals['threshold']); pb=st.text_input('Historical 5K PB',goals['pb']); peak=st.number_input('Peak weekly mileage target',min_value=0,max_value=250,value=int(goals['peak']))
        save=st.form_submit_button('Save goals')
    if save:
        try: save_dashboard(plan,races,{**goals,'threshold':threshold,'pb':pb,'peak':int(peak)})
        except Exception: st.error('Save not confirmed. Check connection or reload if another session changed the record.')
        else: st.rerun()
    st.info('Saved changes are stored in Supabase. Keep periodic independent backups.')
    st.download_button('Download JSON backup',json.dumps(snapshot(plan,races,goals),indent=2),file_name=f'running_backup_{datetime.now(ZoneInfo("Europe/Dublin")).date()}.json',mime='application/json')
elif page=='Performance':
    st.header('Performance Analytics')
    today=datetime.now(ZoneInfo("Europe/Dublin")).date(); monday=pd.Timestamp(today-timedelta(days=today.weekday()))
    w=weekly().set_index('Week').sort_index()
    first=min(w.index.min(),monday-pd.Timedelta(weeks=4)) if not w.empty else monday-pd.Timedelta(weeks=4)
    last=max(w.index.max(),monday) if not w.empty else monday
    w=w.reindex(pd.date_range(first,last,freq='W-MON')).rename_axis('Week')
    # Exclude future-dated actual entries from performance metrics.
    logged=plan.loc[plan['Date']<=today].copy()
    logged['Week']=pd.to_datetime(logged['Date']).dt.to_period('W-SUN').dt.start_time
    w['Actual km']=logged.groupby('Week')['Actual km'].sum(min_count=1).reindex(w.index)
    current=w.loc[monday,'Actual km']; previous=w.loc[monday-pd.Timedelta(weeks=1),'Actual km']
    completed=w.loc[w.index<monday].copy()
    rolling=completed['Actual km'].rolling(4,min_periods=4).mean()
    avg=rolling.iloc[-1] if not rolling.empty else float('nan')
    planned=w.loc[monday,'Planned km']; peak=int(goals['peak'])
    def km(v): return f'{v:.1f} km' if pd.notna(v) else '—'
    a,b,c,d=st.columns(4)
    a.metric('This week · logged',km(current))
    b.metric('4-week average',km(avg))
    c.metric('Weekly plan completion',f'{100*current/planned:.0f}%' if pd.notna(current) and pd.notna(planned) and planned>0 else '—')
    d.metric('Peak target progress',f'{100*current/peak:.0f}%' if pd.notna(current) and peak>0 else '—')
    st.caption('Current week is in progress. Four-week average uses the four preceding completed calendar weeks and requires logged mileage in each.')
    st.caption(f'Previous week: {km(previous)}. Current versus previous week: {current-previous:+.1f} km (partial-week comparison).' if pd.notna(current) and pd.notna(previous) else f'Previous week: {km(previous)}.')
    st.subheader('Mileage progression')
    period=st.radio('Period',['Weekly','Monthly'],horizontal=True,key='performance_period')
    if period=='Weekly':
        chart=w.reset_index().rename(columns={'Week':'Period'})
    else:
        monthly=plan.copy(); monthly['Period']=pd.to_datetime(monthly['Date']).dt.to_period('M').dt.start_time
        monthly.loc[monthly['Date']>today,'Actual km']=float('nan')
        chart=monthly.groupby('Period')[['Planned km','Actual km']].sum(min_count=1).reset_index()
    for col in ['Planned km','Actual km']: chart[col]=chart[col].astype(float)
    fig=px.bar(chart,x='Period',y=['Planned km','Actual km'],barmode='group',template='plotly_white',color_discrete_sequence=['#3B82F6','#22C55E'],labels={'value':'Distance (km)','variable':'Mileage'})
    if period=='Weekly':
        fig.add_scatter(x=rolling.index,y=rolling,mode='lines+markers',name='4-week average',line=dict(color='#D97706'),connectgaps=False)
    fig.update_layout(paper_bgcolor='#FFFFFF',plot_bgcolor='#FFFFFF',legend_title_text='')
    st.plotly_chart(fig,use_container_width=True)
    st.subheader('Training distribution & consistency')
    window=st.radio('Analysis window',['Last 28 days','This week','All logged history'],horizontal=True)
    recent=logged.copy()
    if window=='Last 28 days': recent=recent[recent['Date']>=today-timedelta(days=27)]
    elif window=='This week': recent=recent[recent['Date']>=monday.date()]
    running=['Easy','Recovery','Threshold','Intervals','Long run','Hill sprints','Strides','Race']
    runs=recent[recent['Session'].isin(running)]
    recorded=runs[runs['Actual km'].notna()]
    positive=recorded[recorded['Actual km']>0]
    a,b,c=st.columns(3)
    a.metric('Running days logged',positive['Date'].nunique())
    b.metric('Running sessions logged',len(recorded))
    c.metric('Running log coverage',f'{100*len(recorded)/len(runs):.0f}%' if len(runs) else '—')
    dist=positive.groupby('Session')['Actual km'].sum().reset_index()
    if dist.empty: st.info('Log actual running mileage in Training Planner to populate this chart.')
    else:
        fig=px.pie(dist,names='Session',values='Actual km',hole=.5,template='plotly_white')
        fig.update_layout(paper_bgcolor='#FFFFFF')
        st.plotly_chart(fig,use_container_width=True)
    st.caption('Distribution is based on logged running distance, not measured physiological intensity. Cycling, swimming, strength and rest are excluded. Log coverage measures recorded running entries, not adherence.')
    st.subheader('Weekly mileage history')
    history=w.loc[w.index<=monday].copy(); history['4-week average']=rolling
    history['Completion %']=100*history['Actual km']/history['Planned km'].where(history['Planned km']>0)
    history=history.reset_index().sort_values('Week',ascending=False)
    st.dataframe(history,hide_index=True,use_container_width=True,column_config={'Week':st.column_config.DateColumn(format='DD/MM/YYYY'),'Planned km':st.column_config.NumberColumn(format='%.1f'),'Actual km':st.column_config.NumberColumn(format='%.1f'),'4-week average':st.column_config.NumberColumn(format='%.1f'),'Completion %':st.column_config.NumberColumn(format='%.0f%%')})
    st.caption('Mileage totals can be partial when sessions are missing. No fitness or injury-risk predictions are inferred from mileage alone.')
    st.divider()
    st.header('Fitness & training load')
    sessions=logged[logged['Session']!='Rest'].copy()
    sessions['Load']=sessions['Duration min']*sessions['RPE']
    sessions['Pace']=sessions['Duration min']/sessions['Actual km'].where(sessions['Actual km']>0)
    this=sessions[sessions['Week']==monday]
    duration=this['Duration min'].sum(min_count=1); load=this['Load'].sum(min_count=1)
    a,b,c=st.columns(3)
    a.metric('This week · duration',f'{duration:.0f} min' if pd.notna(duration) else '—')
    b.metric('This week · session load',f'{load:.0f} AU' if pd.notna(load) else '—')
    c.metric('Sessions with load recorded',int(this['Load'].notna().sum()))
    st.caption('Session load = total minutes × session RPE. AU = arbitrary units. Missing metrics are excluded, so totals may be incomplete.')
    totals=sessions.groupby('Week')[['Duration min','Load']].sum(min_count=1).reindex(w.index[w.index<=monday])
    totals['4-week load average']=totals['Load'].where(totals.index<monday).rolling(4,min_periods=4).mean()
    for col,title in [('Duration min','Weekly training duration'),('Load','Weekly training load')]:
        if totals[col].notna().any():
            fig=px.bar(totals.reset_index().rename(columns={'index':'Week'}),x='Week',y=col,title=title,template='plotly_white')
            if col=='Load': fig.add_scatter(x=totals.index,y=totals['4-week load average'],name='4-week average',mode='lines+markers',connectgaps=False)
            st.plotly_chart(fig,use_container_width=True)
        else: st.info(f'{title}: enter session metrics in Training Planner.')
    st.subheader('Running pace & heart rate')
    selected=st.multiselect('Running session types',running,default=['Easy','Threshold','Long run'],key='fitness_types')
    run=sessions[sessions['Session'].isin(selected)].sort_values('Date').copy()
    for col,title in [('Pace','Average session pace (min/km)'),('Avg HR','Average session heart rate (bpm)')]:
        data=run.dropna(subset=[col])
        if data.empty: st.info(f'{title}: no matching data yet.')
        else:
            data['Pace display']=data['Pace'].map(format_pace)
            fig=px.line(data.sort_values('Date'),x='Date',y=col,color='Session',markers=True,hover_data=['Pace display','Actual km','Duration min'],title=title,template='plotly_white')
            if col=='Pace': fig.update_yaxes(autorange='reversed')
            st.plotly_chart(fig,use_container_width=True)
    st.caption('Threshold points represent whole-session average pace, not threshold interval pace. Terrain, recovery intervals and weather can affect comparisons. These charts do not estimate physiological fitness or injury risk.')
    st.subheader('Garmin fitness trends')
    st.caption('Running activities from 23 November 2026. Garmin metrics are separate from manually recorded session RPE.')
    g=pd.DataFrame([r for r in globals().get('records',[]) if r.get('activity_type') in RUN_TYPES])
    if g.empty:
        st.info('No Garmin running activities available.')
    else:
        g['Day']=pd.to_datetime(g['activity_date']).dt.normalize()
        for c in ['distance_km','duration_seconds','average_hr','vo2_max','training_load']:
            g[c]=pd.to_numeric(g[c],errors='coerce')
        g=g.sort_values('Day')
        days=pd.date_range(pd.Timestamp(SEASON_START),pd.Timestamp(today),freq='D')
        daily=g.groupby('Day')['training_load'].sum(min_count=1).reindex(days)
        active=g.groupby('Day').size().reindex(days,fill_value=0)
        missing=g.groupby('Day')['training_load'].apply(lambda x:x.isna().any()).reindex(days,fill_value=False)
        daily=daily.mask(missing).where(active>0,0)
        loadframe=pd.DataFrame({'Date':days,'7-day load':daily.rolling(7,min_periods=7).sum().values,'28-day load':daily.rolling(28,min_periods=28).sum().values})
        a,b,c=st.columns(3)
        for box,label,col in [(a,'7-day Garmin load','7-day load'),(b,'28-day Garmin load','28-day load')]:
            v=loadframe[col].iloc[-1]; box.metric(label,f'{v:.0f}' if pd.notna(v) else '—')
        c.metric('Runs in last 7 days',int(active.tail(7).sum()))
        st.plotly_chart(px.line(loadframe,x='Date',y=['7-day load','28-day load'],markers=True,title='Rolling Garmin running load',template='plotly_white',labels={'value':'Garmin load','variable':'Window'}),use_container_width=True)
        st.caption('Calendar-day sums; days without imported runs count as zero. Missing load on a recorded run invalidates its window. Incomplete import history can underestimate load.')
        vo=g.dropna(subset=['vo2_max']).groupby('Day')['vo2_max'].mean().sort_index().to_frame('Daily VO₂ max')
        if not vo.empty:
            vo['28-day mean']=vo['Daily VO₂ max'].rolling('28D',min_periods=3).mean()
            st.plotly_chart(px.line(vo.reset_index(),x='Day',y=['Daily VO₂ max','28-day mean'],markers=True,title='VO₂ max progression',template='plotly_white',labels={'Day':'Date','value':'VO₂ max','variable':'Series'}),use_container_width=True)
        zonevals=[sum(float((r.get('metrics') or {}).get(f'hrTimeInZone_{i}') or 0) for r in g.to_dict('records')) for i in range(1,6)]
        if sum(zonevals)>0:
            z=pd.DataFrame({'Zone':[f'Zone {i}' for i in range(1,6)],'Percent':[100*v/sum(zonevals) for v in zonevals],'Minutes':[v/60 for v in zonevals]})
            st.plotly_chart(px.bar(z,x='Zone',y='Percent',hover_data={'Minutes':':.1f','Percent':':.1f'},title='Season HR intensity distribution',template='plotly_white').update_traces(marker_color=['#9CA3AF','#3B82F6','#22C55E','#F59E0B','#EF4444']),use_container_width=True)
            st.caption('Percent of recorded zone time, not total training time.')
        st.subheader('Aerobic efficiency & easy-run progression')
        valid=g[(g['distance_km']>0)&(g['duration_seconds']>0)&(g['average_hr']>0)].copy()
        valid['Pace']=valid['duration_seconds']/60/valid['distance_km']
        valid['Efficiency']=valid['distance_km']*1000/(valid['duration_seconds']/60)/valid['average_hr']
        easy_dates=set(plan.loc[plan['Session'].isin(['Easy','Recovery']),'Date'])
        unique_dates=set(plan.loc[~plan['Date'].duplicated(keep=False),'Date'])
        valid['Easy / recovery']=valid['Day'].dt.date.isin(easy_dates & unique_dates)
        scope=st.radio('Activity selection',['Easy / recovery plan days','All runs'],horizontal=True,key='eff_scope')
        selected_type=st.selectbox('Running environment',['All','Outdoor','Treadmill'],key='eff_environment')
        v=valid[valid['Easy / recovery']] if scope.startswith('Easy') else valid
        if selected_type=='Outdoor': v=v[v['activity_type'].isin(['running','trail_running','track_running'])]
        elif selected_type=='Treadmill': v=v[v['activity_type']=='treadmill_running']
        if v.empty: st.info('No matching runs with distance, duration and heart rate.')
        else:
            v=v.copy(); v['Pace display']=v['Pace'].map(format_pace)
            st.plotly_chart(px.line(v.sort_values('Day'),x='Day',y='Efficiency',color='activity_type',markers=True,hover_data=['Pace display','average_hr'],title='Aerobic efficiency (metres/min per bpm)',template='plotly_white'),use_container_width=True)
            st.plotly_chart(px.scatter(v,x='average_hr',y='Pace',color='activity_type',hover_data=['activity_date','Pace display'],title='Pace versus average heart rate',template='plotly_white').update_yaxes(autorange='reversed'),use_container_width=True)
        st.caption('Higher efficiency can indicate improvement under comparable conditions. Easy classification uses the planned session on an unambiguous date, not verified workout intensity. Terrain, heat, treadmill calibration and fatigue affect comparisons.')
elif page=='Garmin Connect':
    st.header('Garmin Connect')
    st.caption('Current season: 23 November 2026 onwards. Older stored activities are retained.')
    limit=st.selectbox('Recent activities to retrieve',[5,10,25,50,100],index=0)
    if st.button('Preview Garmin activities'):
        try:
            from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator
            with st.spinner('Retrieving activities...'):
                with PersonalApiAuthenticator() as auth:
                    token=auth.obtain_token(st.secrets['garmin']['api_key'])
                with GarminPersonalApiClient(token.access_token) as client:
                    activities=client.search_activities(start=0,limit=limit)
                if not isinstance(activities,list): raise ValueError('Unexpected response')
                rows={}
                mapping={'distance_km':'distance','duration_seconds':'duration','average_hr':'averageHR','max_hr':'maxHR','average_cadence':'averageRunningCadenceInStepsPerMinute','elevation_gain':'elevationGain','calories':'calories','vo2_max':'vO2MaxValue','aerobic_effect':'aerobicTrainingEffect','anaerobic_effect':'anaerobicTrainingEffect','training_load':'activityTrainingLoad','average_power':'avgPower'}
                extras=['movingDuration','elapsedDuration','averageSpeed','maxSpeed','avgGradeAdjustedSpeed','normPower','maxPower','avgVerticalOscillation','avgGroundContactTime','avgStrideLength','avgVerticalRatio','differenceBodyBattery','trainingEffectLabel']+[f'hrTimeInZone_{i}' for i in range(1,6)]+[f'powerTimeInZone_{i}' for i in range(1,6)]
                for a in activities:
                    row={'activity_id':int(a['activityId']),'activity_name':a.get('activityName'),'activity_type':a.get('activityType',{}).get('typeKey'),'start_time':datetime.fromisoformat(a['startTimeGMT']).replace(tzinfo=timezone.utc).isoformat(),'activity_date':date.fromisoformat(a['startTimeLocal'][:10]).isoformat(),'metrics':{k:a[k] for k in extras if k in a}}
                    for dest,src in mapping.items():
                        val=a.get(src)
                        row[dest]=float(val)/ (1000 if dest=='distance_km' else 1) if val is not None else None
                    if row['activity_date'] >= SEASON_START.isoformat(): rows[row['activity_id']]=row
                st.session_state.garmin_preview=list(rows.values())
                st.success(f'Retrieved {len(rows)} activities.')
        except Exception as e:
            st.session_state.pop('garmin_preview',None)
            st.error(f'Garmin retrieval failed: {type(e).__name__}')
    def activity_table(rows):
        df=pd.DataFrame(rows)
        if df.empty: return df
        df['duration_seconds']=pd.to_numeric(df['duration_seconds'],errors='coerce')
        df['Pace']= (pd.to_numeric(df['duration_seconds'],errors='coerce')/60/pd.to_numeric(df['distance_km'],errors='coerce').where(lambda x:x>0)).map(format_pace)
        df['duration_seconds']=df['duration_seconds'].map(lambda x: str(timedelta(seconds=round(x))) if pd.notna(x) else '—')
        for c,n in [('distance_km',2),('average_hr',0),('training_load',1)]: df[c]=pd.to_numeric(df[c],errors='coerce').round(n)
        return df[['activity_date','activity_name','activity_type','distance_km','duration_seconds','Pace','average_hr','training_load']].rename(columns={'activity_date':'Date','activity_name':'Activity','activity_type':'Type','distance_km':'Distance km','duration_seconds':'Duration','average_hr':'Avg HR','training_load':'Garmin load'})
    preview=st.session_state.get('garmin_preview',[])
    if preview:
        st.subheader('Import preview')
        st.dataframe(activity_table(preview),hide_index=True,use_container_width=True)
        if st.button('Save activities to Supabase'):
            try:
                get_database().table('garmin_activities').upsert(preview,on_conflict='activity_id').execute()
                st.session_state.pop('garmin_preview',None)
                st.success(f'Saved or updated {len(preview)} unique activities.')
            except Exception as e: st.error(f'Import failed: {type(e).__name__}')
    st.divider()
    st.subheader('Saved activity history')
    try:
        db=get_database().table('garmin_activities')
        result=db.select('*',count='exact').gte('activity_date',SEASON_START.isoformat()).order('activity_date',desc=True).limit(1000).execute()
        rows=result.data or []
        st.metric('Stored season activities',result.count if result.count is not None else len(rows))
        if rows:
            st.caption('Latest 1,000 season activities at most. Pace is calculated from recorded duration and distance; non-running pace is not a running fitness metric.')
            st.dataframe(activity_table(rows),hide_index=True,use_container_width=True)
            runs=pd.DataFrame([r for r in rows if r.get('activity_type') in ['running','treadmill_running','trail_running','track_running','indoor_running','virtual_running']])
            if not runs.empty:
                st.metric('Running distance in displayed history',f"{runs['distance_km'].sum():.2f} km")
                runs['Week']=pd.to_datetime(runs['activity_date']).dt.to_period('W-SUN').dt.start_time
                weekly_g=runs.groupby('Week',as_index=False).agg({'distance_km':'sum','training_load':lambda x:x.sum(min_count=1)})
                st.plotly_chart(px.bar(weekly_g,x='Week',y='distance_km',title='Season weekly running distance',template='plotly_white'),use_container_width=True)
                st.plotly_chart(px.bar(weekly_g,x='Week',y='training_load',title='Weekly Garmin load',template='plotly_white'),use_container_width=True)
                vo=runs.dropna(subset=['vo2_max']).groupby('activity_date',as_index=False)['vo2_max'].mean().sort_values('activity_date')
                vo['activity_date']=pd.to_datetime(vo['activity_date']).dt.strftime('%d %b %Y')
                if not vo.empty: st.plotly_chart(px.line(vo,x='activity_date',y='vo2_max',markers=True,title='Garmin VO₂ max (daily average)',template='plotly_white',labels={'activity_date':'Date','vo2_max':'VO₂ max'},category_orders={'activity_date':vo['activity_date'].tolist()}),use_container_width=True)
                zones=[sum(float((r.get('metrics') or {}).get(f'hrTimeInZone_{i}') or 0) for r in rows if r.get('activity_type') in RUN_TYPES)/60 for i in range(1,6)]
                st.plotly_chart(px.bar(x=[f'Zone {i}' for i in range(1,6)],y=zones,labels={'x':'Heart rate zone','y':'Minutes'},title='Recorded running HR zone time',template='plotly_white').update_traces(marker_color=['#9CA3AF','#3B82F6','#22C55E','#F59E0B','#EF4444']),use_container_width=True)
                if runs['training_load'].notna().any():
                    st.plotly_chart(px.bar(runs,x='activity_date',y='training_load',title='Garmin running activity load',template='plotly_white'),use_container_width=True)
        else: st.info('No saved Garmin activities yet.')
    except Exception as e: st.error(f'Could not load Garmin history: {type(e).__name__}')
elif page=='Personal Bests':
    st.header('Personal bests')
    today=datetime.now(ZoneInfo('Europe/Dublin')).date()
    distances={'800 m':0.8,'1500 m':1.5,'Mile':1.609344,'3 km':3.,'5 km':5.,'6 km':6.,'10 km':10.,'Half marathon':21.0975,'Marathon':42.195}
    efforts=list(goals.get('race_efforts',[]))
    historical=list(goals.get('historical_pbs',[]))
    with st.form('pb_entry'):
        name=st.selectbox('Distance',list(distances))
        day=st.date_input('Race date',today,max_value=today)
        time=st.text_input('Official finish time (MM:SS or HH:MM:SS)')
        label=st.text_input('Race name')
        submit=st.form_submit_button('Save confirmed result')
    if submit:
        try:
            entry={'date':day.isoformat(),'km':distances[name],'seconds':seconds(time),'name':label.strip() or name}
            new=[e for e in efforts if (e['date'],e['km'],e['name'])!=(entry['date'],entry['km'],entry['name'])]+[entry]
            save_dashboard(plan,races,{**goals,'race_efforts':new})
        except Exception as exc: st.error(f'Could not save result: {exc}')
        else: st.rerun()
    st.caption('Confirmed results entered here or in Race Predictions share the same record. To import a Garmin effort or remove an incorrect result, use Race Predictions.')
    rows=[]
    for name,d in distances.items():
        matches=[e for e in efforts+historical if abs(e['km']-d)<0.0005]
        season=[e for e in matches if e.get('date') and e['date']>=SEASON_START.isoformat()]
        lifetime=[e['seconds'] for e in matches]
        if name=='5 km':
            try: lifetime.append(seconds(goals['pb']))
            except ValueError: pass
        best=min(lifetime) if lifetime else None
        sb=min(season,key=lambda e:e['seconds']) if season else None
        rows.append({'Distance':name,'Lifetime PB':clock(best) if best else '—','Season PB':clock(sb['seconds']) if sb else '—','Season PB date':sb['date'] if sb else '—','Gap to lifetime PB':f"{(sb['seconds']/best-1)*100:.1f}%" if sb and best else '—'})
    st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    selected=st.selectbox('Result progression',list(distances),index=4)
    daily={}
    for e in sorted(efforts,key=lambda e:e['date']):
        if abs(e['km']-distances[selected])<0.0005: daily[e['date']]=min(daily.get(e['date'],float('inf')),e['seconds'])
    if daily:
        fig=go.Figure(go.Scatter(x=list(daily),y=list(daily.values()),mode='lines+markers',customdata=[clock(v) for v in daily.values()],hovertemplate='%{x}: %{customdata}<extra></extra>',line=dict(color='#123C58')))
        ticks=sorted(set(round(v) for v in daily.values()))
        fig.update_layout(template='plotly_white',title=f'{selected} confirmed results',xaxis=dict(type='date'),yaxis=dict(autorange='reversed',tickvals=ticks,ticktext=[clock(v) for v in ticks]))
        st.plotly_chart(fig,use_container_width=True)
    else: st.info('No dated results for this distance yet.')
elif page=='Calculators':
    st.header('Running calculators')
    tab=st.radio('Calculator',['Pace / distance / time','Training paces','Heart rate zones','Race splits','Treadmill speed','Weekly mileage'],horizontal=True)
    if tab=='Pace / distance / time':
        mode=st.radio('Calculate',['Pace','Distance','Finish time'],horizontal=True)
        d=st.number_input('Distance (km)',0.01,1000.,5.) if mode!='Distance' else None
        t=st.text_input('Finish time','20:00') if mode!='Finish time' else None
        p=st.text_input('Pace (min/km)','4:00') if mode!='Pace' else None
        try:
            if mode=='Pace': st.metric('Pace',format_pace(seconds(t)/60/d))
            elif mode=='Distance': st.metric('Distance',f'{seconds(t)/seconds(p):.2f} km')
            else: st.metric('Finish time',clock(d*seconds(p)))
        except ValueError as exc: st.warning(str(exc))
    elif tab=='Training paces':
        recent=[e for e in goals.get('race_efforts',[]) if e['date']>=SEASON_START.isoformat()]
        latest=max(recent,key=lambda e:e['date']) if recent else None
        default=clock(latest['seconds']*(5/latest['km'])**1.06) if latest else '20:00'
        st.caption('Approximate pace bands based on equivalent 5K speed, not measured physiological thresholds. Adjust for terrain, fatigue and effort.')
        try:
            base=seconds(st.text_input('Current equivalent 5K time',default))/5
            bands=[('Recovery',.60,.70),('Easy',.65,.78),('Marathon effort',.80,.88),('Threshold',.88,.94),('Intervals',.98,1.05),('Repetitions',1.05,1.15)]
            st.table(pd.DataFrame([{'Session':n,'Pace range':f'{format_pace(base/60/hi)} – {format_pace(base/60/lo)}'} for n,lo,hi in bands]))
        except ValueError as exc: st.warning(str(exc))
    elif tab=='Heart rate zones':
        method=st.radio('Method',['Maximum HR','Heart rate reserve','Lactate threshold HR'])
        maximum=st.number_input('Maximum HR',80,250,188)
        rest=st.number_input('Resting HR',30,100,55) if method=='Heart rate reserve' else 0
        threshold=st.number_input('Lactate threshold HR',80,250,170) if method=='Lactate threshold HR' else maximum
        if rest>=maximum or threshold>maximum: st.warning('Check heart rate inputs.')
        else:
            edges=[.5,.6,.7,.8,.9,1.] if method!='Lactate threshold HR' else [.65,.85,.90,.95,1.,maximum/threshold]
            colors=['#9CA3AF','#3B82F6','#22C55E','#F59E0B','#EF4444']
            st.caption('Illustrative five-zone boundaries; Garmin custom zones may differ.')
            for i in range(5):
                lo=round(rest+(threshold-rest)*edges[i]); hi=round(rest+(threshold-rest)*edges[i+1]); st.markdown(f':{["gray","blue","green","orange","red"][i]}[**Zone {i+1}**] · {lo}–{hi} bpm')
    elif tab=='Race splits':
        d=st.number_input('Race distance (km)',0.1,100.,5.)
        t=st.text_input('Target time','20:00')
        strategy=st.radio('Strategy',['Even','Negative','Positive'],horizontal=True)
        swing=st.slider('Second-half pace difference (%)',0,10,3) if strategy!='Even' else 0
        try:
            total=seconds(t); sign=1 if strategy=='Negative' else -1; delta=sign*swing/200
            points=list(range(1,int(d)+1)); points += [d] if not points or d>points[-1]+1e-8 else []
            def elapsed(k): return total/d*(min(k,d/2)*(1+delta)+max(0,k-d/2)*(1-delta))
            st.dataframe(pd.DataFrame([{'Distance km':round(k,2),'Split':clock(elapsed(k)-elapsed(prev)),'Elapsed':clock(elapsed(k))} for prev,k in zip([0]+points,points)]),hide_index=True)
        except ValueError as exc: st.warning(str(exc))
    elif tab=='Treadmill speed':
        mode=st.radio('Convert',['Speed to pace','Pace to speed'])
        if mode=='Speed to pace': st.metric('Pace',format_pace(60/st.number_input('Speed (km/h)',1.,30.,12.)))
        else:
            try: st.metric('Speed',f'{3600/seconds(st.text_input("Pace (min/km)","5:00")):.2f} km/h')
            except ValueError as exc: st.warning(str(exc))
    else:
        km=st.number_input('Current weekly km',0.,250.,50.)
        increase=st.slider('Weekly change (%)',-30,20,5)
        days=st.slider('Running days per week',1,7,5)
        target=km*(1+increase/100)
        st.metric('Next week',f'{target:.2f} km'); st.metric('Average per running day',f'{target/days:.2f} km')
        st.caption('Arithmetic planning aid, not a recommendation for a safe mileage increase.')
elif page=='Recovery':
    st.header('Recovery & wellness')
    st.caption('Garmin daily wellness summaries · completed calendar days · season from 23 November 2026')
    st.warning('Limited watch wear can make wellness measurements unrepresentative. Wear the watch consistently, including overnight, for meaningful recovery trends. No readiness score is calculated.')
    end=datetime.now(ZoneInfo('Europe/Dublin')).date()-timedelta(days=1)
    try:
        health=get_database().table('garmin_health_daily').select('*').gte('calendar_date',SEASON_START.isoformat()).lte('calendar_date',end.isoformat()).order('calendar_date').limit(1000).execute().data or []
    except Exception as e:
        st.error(f'Could not load health history: {type(e).__name__}')
        health=[]
    if not health:
        st.info('No daily health records available. Check the scheduled Garmin sync.')
    else:
        h=pd.DataFrame(health)
        h.index=pd.to_datetime(h['calendar_date']).dt.normalize()
        h=h.reindex(pd.date_range(SEASON_START,end,freq='D')).rename_axis('Date')
        fields=['resting_hr','min_hr','max_hr','hrv_ms','sleep_seconds','deep_sleep_seconds','light_sleep_seconds','rem_sleep_seconds','awake_seconds','sleep_need_minutes','body_battery_min','body_battery_max','body_battery_latest','body_battery_charged','body_battery_drained','average_stress','max_stress','fitness_age','steps','calories_total','respiration_rate']
        for c in fields:
            h[c]=pd.to_numeric(h[c] if c in h else pd.Series(index=h.index,dtype=float),errors='coerce').astype(float)
        # Conservative display-quality screening, not a medical assessment.
        r=h['resting_hr']; lo=h['min_hr']; hi=h['max_hr']
        flagged=r.notna() & (~r.between(20,250) | (r>100) | (hi.notna() & (r>hi)) | (lo.notna() & (r<lo)) | (lo.notna() & hi.notna() & (lo>hi)))
        h['Screened resting HR']=r.mask(flagged)
        h['HRV']=h['hrv_ms'].where(h['hrv_ms']>0)
        h['Sleep hours']=h['sleep_seconds'].where(h['sleep_seconds'].between(1,86400))/3600
        h['Sleep need hours']=h['sleep_need_minutes'].where(h['sleep_need_minutes'].between(1,1440))/60
        for c in ['body_battery_min','body_battery_max','body_battery_latest','average_stress','max_stress']:
            h[c]=h[c].where(h[c].between(0,100))
        h['RHR 7-day mean']=h['Screened resting HR'].rolling(7,min_periods=4).mean().where(h['Screened resting HR'].notna())
        h['HRV 28-day mean']=h['HRV'].rolling(28,min_periods=14).mean().where(h['HRV'].notna())
        h['Stress 7-day mean']=h['average_stress'].rolling(7,min_periods=4).mean().where(h['average_stress'].notna())
        window=st.radio('Recovery history',['Last 7 days','Last 28 days','Full season'],index=1,horizontal=True,key='recovery_window')
        view=h.tail(7 if window=='Last 7 days' else 28) if window!='Full season' else h
        st.caption(f"Latest imported day: {max(r['calendar_date'] for r in health)} · Latest completed day: {end.isoformat()}")
        cols=st.columns(4)
        for i,(label,c,unit) in enumerate([('Screened resting HR','Screened resting HR',' bpm'),('Overnight HRV','HRV',' ms'),('Sleep duration','Sleep hours',' h'),('Body Battery · maximum','body_battery_max','/100'),('Average stress','average_stress','/100'),('Fitness age','fitness_age',' years'),('Sleep requirement*','Sleep need hours',' h'),('Steps','steps','')]):
            v=view[c].dropna(); box=cols[i%4]
            box.metric(label,f'{v.iloc[-1]:,.{1 if c in ["fitness_age","Sleep hours","Sleep need hours"] else 0}f}{unit}' if not v.empty else '—')
            box.caption(f'{v.index[-1]:%d %b %Y}' if not v.empty else 'No measurement in window')
        st.caption('*Sleep requirement assumes Garmin sleepNeed.actual is in minutes; HRV mapping and sleep requirement units are not yet independently verified.')
        def recovery_chart(title,series,unit,key):
            st.subheader(title)
            if not any(view[c].notna().any() for c,_,_ in series):
                st.info('No measurements available in this period.')
                return
            fig=go.Figure()
            for c,label,color in series:
                fig.add_trace(go.Scatter(x=view.index,y=view[c],name=label,mode='lines+markers',connectgaps=False,line=dict(color=color,width=2),marker=dict(size=6)))
            fig.update_layout(template='plotly_white',paper_bgcolor='#F3F2EE',plot_bgcolor='#F3F2EE',yaxis_title=unit,legend=dict(orientation='h'),hovermode='x unified')
            fig.update_xaxes(tickformat='%d %b',gridcolor='#DADDE1'); fig.update_yaxes(gridcolor='#DADDE1')
            st.plotly_chart(fig,use_container_width=True,key=key)
        recovery_chart('Resting heart rate',[('Screened resting HR','Screened RHR','#123C58'),('RHR 7-day mean','7-day mean','#D97706')],'bpm','rec_rhr')
        st.caption('Screen excludes RHR above 100 bpm, outside 20–250 bpm, outside reported daily min/max, or paired with inverted min/max. These conservative heuristics may exclude genuine readings from different measurement windows. Rolling mean requires 4 of 7 days; remaining readings are not necessarily reliable.')
        recovery_chart('Heart rate variability',[('HRV','Overnight HRV','#22C55E'),('HRV 28-day mean','28-day mean','#D97706')],'ms','rec_hrv')
        st.caption('HRV baseline requires at least 14 measurements in 28 calendar days.')
        recovery_chart('Sleep duration & requirement',[('Sleep hours','Recorded sleep','#123C58'),('Sleep need hours','Sleep requirement (provisional units)','#D97706')],'Hours','rec_sleep')
        st.subheader('Sleep stages')
        stages=[('deep_sleep_seconds','Deep','#6366F1'),('light_sleep_seconds','Light','#123C58'),('rem_sleep_seconds','REM','#A78BFA'),('awake_seconds','Awake','#F59E0B')]
        if any(view[c].notna().any() for c,_,_ in stages):
            fig=go.Figure()
            for c,label,color in stages:
                fig.add_bar(x=view.index,y=view[c].where(view[c].between(0,86400))/3600,name=label,marker_color=color)
            fig.update_layout(barmode='stack',template='plotly_white',yaxis_title='Hours',paper_bgcolor='#F3F2EE',plot_bgcolor='#F3F2EE')
            st.plotly_chart(fig,use_container_width=True,key='rec_stages')
        else: st.info('No sleep stages recorded.')
        recovery_chart('Body Battery',[('body_battery_max','Daily maximum','#22C55E'),('body_battery_min','Daily minimum','#EF4444'),('body_battery_latest','Last reading','#123C58')],'Score / 100','rec_battery')
        recovery_chart('Body Battery recharge & drain',[('body_battery_charged','Charged','#22C55E'),('body_battery_drained','Drained','#EF4444')],'Garmin units','rec_charge')
        recovery_chart('Daily stress',[('average_stress','Average stress','#F59E0B'),('Stress 7-day mean','7-day mean','#123C58')],'Score / 100','rec_stress')
        recovery_chart('Fitness age',[('fitness_age','Garmin fitness age','#123C58')],'Years','rec_age')
        st.caption('Fitness age is imported for the most recent completed day only; historical values accumulate with future syncs.')
        activities=pd.DataFrame([r for r in globals().get('records',[]) if r.get('activity_type') in RUN_TYPES])
        h['Running load']=float('nan')
        if not activities.empty:
            activities['Day']=pd.to_datetime(activities['activity_date']).dt.normalize()
            activities['training_load']=pd.to_numeric(activities['training_load'],errors='coerce')
            h['Running load']=activities.groupby('Day')['training_load'].agg(lambda s:s.sum() if s.notna().all() else float('nan')).reindex(h.index)
        view=h.loc[view.index]
        recovery_chart('Daily Garmin running load',[('Running load','Recorded running load','#A78BFA')],'Garmin load','rec_load')
        st.caption('Days without imported running activities remain blank; charts share the selected date window. No causal relationship or readiness recommendation is inferred.')
        st.subheader('Data quality & availability')
        coverage=[('Resting HR (screened)','Screened resting HR'),('HRV','HRV'),('Sleep duration','Sleep hours'),('Body Battery maximum','body_battery_max'),('Average stress','average_stress'),('Fitness age','fitness_age'),('Steps','steps')]
        st.dataframe(pd.DataFrame([{'Metric':label,'Days with data':int(view[c].notna().sum()),'Calendar days':len(view),'Coverage':f'{100*view[c].notna().mean():.0f}%'} for label,c in coverage]),hide_index=True,use_container_width=True)
        bad=flagged.reindex(view.index,fill_value=False)
        if bad.any():
            st.warning(f'{int(bad.sum())} resting HR readings flagged in this window; excluded from the screened trend.')
            st.dataframe(view.loc[bad,['resting_hr','min_hr','max_hr']].reset_index(),hide_index=True,use_container_width=True)
        with st.expander('Daily health records (raw Garmin values)'):
            raw=pd.DataFrame(health).sort_values('calendar_date',ascending=False)
            st.dataframe(raw.drop(columns=['metrics'],errors='ignore'),hide_index=True,use_container_width=True)
elif page=='Shoe Tracker':
    import uuid
    import math
    st.header('Shoe tracker')
    baseline='2026-12-09'
    defaults=[
        dict(id='vomero',name='Nike Vomero Plus',role='Easy & recovery',baseline=94.6,price=145.,target=800.,retired=False),
        dict(id='vaporfly',name='Nike Vaporfly 4',role='Racing',baseline=10.,price=180.,target=300.,retired=False),
        dict(id='evosl',name='Adidas Adizero EVO SL',role='Threshold & easy',baseline=8.,price=100.,target=600.,retired=False)]
    shoes=goals.get('shoes',defaults)
    assignments=goals.get('shoe_assignments',{})
    by_id={s['id']:s for s in shoes}
    st.caption('Starting mileage includes all runs through 9 December 2026. Only confirmed Garmin assignments from 10 December onwards add mileage.')
    try:
        db=get_database(); runs=[]; offset=0
        while True:
            batch=db.table('garmin_activities').select('activity_id,activity_date,activity_name,activity_type,distance_km').gt('activity_date',baseline).lte('activity_date',datetime.now(ZoneInfo('Europe/Dublin')).date().isoformat()).order('activity_id').range(offset,offset+499).execute().data or []
            runs.extend(r for r in batch if r.get('activity_type') in RUN_TYPES and (r.get('distance_km') or 0)>0)
            if len(batch)<500: break
            offset+=500
    except Exception:
        st.error('Garmin history unavailable; mileage cannot be calculated reliably.'); st.stop()
    runs.sort(key=lambda r:(r['activity_date'],r['activity_id']))
    totals={s['id']:float(s['baseline']) for s in shoes}
    for r in runs:
        sid=assignments.get(str(r['activity_id']))
        if sid in totals: totals[sid]+=float(r['distance_km'])
    cols=st.columns(3)
    for i,s in enumerate(shoes):
        with cols[i%3]:
            with st.container(border=True):
                st.subheader(s['name']); st.caption(s['role']+(' · Retired' if s['retired'] else ''))
                km=totals[s['id']]; target=s['target']
                st.metric('Total mileage',f'{km:.1f} km')
                st.progress(min(1.,km/target),text=f'{100*km/target:.1f}% of {target:g} km target')
                st.metric('Remaining',f'{max(0,target-km):.1f} km')
                st.caption(f"Purchase €{s['price']:.2f} · Cost/km "+(f"€{s['price']/km:.2f}" if km else '—'))
                recent=sum(r['distance_km'] for r in runs if assignments.get(str(r['activity_id']))==s['id'] and date.fromisoformat(r['activity_date'])>=datetime.now(ZoneInfo('Europe/Dublin')).date()-timedelta(days=27))
                if recent>0 and (datetime.now(ZoneInfo('Europe/Dublin')).date()-date.fromisoformat(baseline)).days>=28 and not s['retired']:
                    days=max(0,target-km)*28/recent
                    st.caption(f'Estimated replacement in {days:.0f} days at last 28-day usage')
    st.subheader('Assign Garmin runs')
    active=[s['id'] for s in shoes if not s['retired']]
    options=['']+list(by_id)
    def suggestion(r):
        rows=plan[plan['Date']==date.fromisoformat(r['activity_date'])]
        if len(rows)!=1: return ''
        kind=rows.iloc[0]['Session']
        sid={'Easy':'vomero','Recovery':'vomero','Long run':'vomero','Threshold':'evosl','Intervals':'evosl','Hill sprints':'evosl','Strides':'evosl','Race':'vaporfly'}.get(kind,'')
        return sid if sid in active else ''
    pending=[r for r in runs if assignments.get(str(r['activity_id'])) not in by_id]
    st.caption(f'{len(pending)} unassigned runs · {sum(r["distance_km"] for r in pending):.2f} km. Suggestions are based on the planner, not verified shoe usage.')
    scope=st.radio('Show activities',['Unassigned','All'],horizontal=True,key='shoe_scope')
    visible=list(reversed(pending if scope=='Unassigned' else runs))
    if visible:
        page_num=st.number_input('Activity page',1,max(1,(len(visible)+29)//30),1,key='shoe_activity_page_'+scope)
        with st.form('shoe_assignments_'+str(st.session_state.rev)+'_'+scope+'_'+str(page_num)):
            edits={}
            for r in visible[(page_num-1)*30:page_num*30]:
                rid=str(r['activity_id']); saved=assignments.get(rid,''); suggested=suggestion(r)
                initial=saved if saved in by_id else suggested
                edits[rid]=st.selectbox(f"{r['activity_date']} · {r['activity_name']} · {r['distance_km']:.2f} km",options,index=options.index(initial),format_func=lambda x:by_id[x]['name']+(' (retired)' if by_id[x]['retired'] else '') if x else 'Unassigned',key='shoe_'+rid+'_'+str(st.session_state.rev))
                if not saved and suggested: st.caption('Suggested — not counted until saved')
            submit=st.form_submit_button('Confirm displayed assignments',type='primary')
        if submit:
            new={**assignments,**edits}
            try: save_dashboard(plan,races,{**goals,'shoes':shoes,'shoe_assignments':new})
            except Exception: st.error('Save not confirmed. Reload database and retry.')
            else: st.rerun()
    else: st.info('No matching activities.')
    st.subheader('Cumulative shoe mileage')
    fig=go.Figure()
    for s in shoes:
        sid=s['id']; daily={baseline:float(s['baseline'])}
        for r in runs:
            if assignments.get(str(r['activity_id']))==sid: daily[r['activity_date']]=daily.get(r['activity_date'],0)+r['distance_km']
        days=sorted(daily); cumulative=pd.Series([daily[d] for d in days]).cumsum()
        fig.add_scatter(x=days,y=cumulative,mode='lines+markers',name=s['name'])
    fig.update_layout(template='plotly_white',yaxis_title='Mileage (km)',xaxis_title='Date')
    st.plotly_chart(fig,use_container_width=True)
    st.plotly_chart(px.pie(names=[s['name'] for s in shoes],values=[totals[s['id']] for s in shoes],hole=.5,title='Lifetime shoe mileage distribution',template='plotly_white'),use_container_width=True)
    st.subheader('Manage shoes')
    selected=st.selectbox('Shoe profile',['new']+list(by_id),format_func=lambda x:'Add new shoe' if x=='new' else by_id[x]['name'])
    old=by_id.get(selected,dict(name='',role='',baseline=0.,price=0.,target=600.,retired=False))
    with st.form('shoe_profile_'+selected):
        name=st.text_input('Name',old['name']); role=st.text_input('Typical use',old['role'])
        start=st.number_input('Baseline mileage (through 9 Dec 2026)',min_value=0.,value=float(old['baseline']))
        price=st.number_input('Purchase price (€)',min_value=0.,value=float(old['price']))
        target=st.number_input('Replacement target (km)',min_value=1.,value=float(old['target']))
        retired=st.checkbox('Retired',value=old['retired'])
        submit=st.form_submit_button('Save shoe profile')
    if submit:
        if not name.strip() or not all(math.isfinite(v) for v in [start,price,target]): st.error('Enter a valid shoe name and values.')
        else:
            entry=dict(id=uuid.uuid4().hex if selected=='new' else selected,name=name.strip(),role=role,baseline=start,price=price,target=target,retired=retired)
            updated=[entry if s['id']==selected else s for s in shoes] if selected!='new' else shoes+[entry]
            try: save_dashboard(plan,races,{**goals,'shoes':updated,'shoe_assignments':assignments})
            except Exception: st.error('Save not confirmed. Reload database and retry.')
            else: st.rerun()
elif page=='Advanced Analytics':
    st.header('Advanced Running Analytics')
    st.caption('Detailed FIT analysis · season from 23 November 2026 · five-second stored summaries')
    def numeric(frame, fields):
        for field in fields:
            frame[field]=pd.to_numeric(frame.get(field,pd.Series(index=frame.index,dtype=float)),errors='coerce')
        return frame
    def line_chart(frame,x,y,title,reverse=False,color='#123C58'):
        if frame.empty or not frame[y].notna().any():
            st.caption(f'{title}: no measurements available.'); return
        fig=px.line(frame,x=x,y=y,markers=True,title=title,template='plotly_white',color_discrete_sequence=[color])
        fig.update_traces(marker_size=3,connectgaps=False)
        fig.update_layout(paper_bgcolor='#FFFFFF',plot_bgcolor='#FFFFFF')
        if reverse: fig.update_yaxes(autorange='reversed')
        st.plotly_chart(fig,use_container_width=True)
    def fmt(v,unit='',digits=1):
        return f'{v:.{digits}f}{unit}' if pd.notna(v) else '—'
    try:
        db=get_database()
        index=[]
        for offset in range(0,10000,500):
            batch=db.table('garmin_activity_details').select('activity_id,activity_date,activity_type,session_summary,recording_count,lap_count').gte('activity_date',SEASON_START.isoformat()).order('activity_id',desc=True).range(offset,offset+499).execute().data or []
            index.extend(batch)
            if len(batch)<500: break
    except Exception as e:
        st.error(f'Detailed history unavailable: {type(e).__name__}'); index=[]
    if not index:
        st.info('No detailed activities available. Check the daily Garmin sync.')
    else:
        activities={r['activity_id']:r for r in globals().get('records',[])}
        index=sorted(index,key=lambda r:(r['activity_date'],r['activity_id']),reverse=True)
        st.metric('Detailed runs available',len(index))
        environment=st.radio('Environment',['All','Outdoor','Treadmill'],horizontal=True,key='advanced_env')
        pool=[r for r in index if environment=='All' or (environment=='Treadmill' and r['activity_type']=='treadmill_running') or (environment=='Outdoor' and r['activity_type'] in ['running','trail_running','track_running'])]
        if not pool: st.info('No runs in this environment.')
        else:
            section=st.radio('Analysis',['Activity Explorer','Intervals & Laps','Aerobic Efficiency','Performance Progression'],horizontal=True)
            if section=='Performance Progression':
                rows=[]
                for r in pool:
                    s=r.get('session_summary') or {}; a=activities.get(r['activity_id'],{})
                    day=date.fromisoformat(r['activity_date']); planned=plan.loc[plan['Date']==day,'Session']
                    rows.append({'Date':day,'Environment':r['activity_type'],'Session':planned.iloc[0] if len(planned)==1 else 'Unclassified','Distance km':(s.get('total_distance') or 0)/1000,'Duration s':s.get('total_timer_time'),'HR (bpm)':s.get('avg_heart_rate'),'Power (W)':s.get('avg_power'),'Cadence (spm)':2*(s['avg_running_cadence']+(s.get('avg_fractional_cadence') or 0)) if s.get('avg_running_cadence') is not None else None,'Ground contact (ms)':s.get('avg_stance_time'),'Step length (mm)':s.get('avg_step_length'),'Vertical oscillation (mm)':s.get('avg_vertical_oscillation'),'Vertical ratio (%)':s.get('avg_vertical_ratio')})
                h=pd.DataFrame(rows).sort_values('Date'); h['Pace (min/km)']=h['Duration s']/60/h['Distance km'].where(h['Distance km']>0)
                scope=st.selectbox('Planned session filter',['All sessions','Threshold','Easy','Recovery','Long run','Intervals'])
                if scope!='All sessions': h=h[h['Session']==scope]
                st.caption('Session labels come from the planner on dates with one planned session; they are not verified workout classifications. Threshold pace is whole-run pace, including recoveries and warm-up.')
                if h.empty: st.info('No matching sessions.')
                else:
                    metric=st.selectbox('Progression metric',['Pace (min/km)','HR (bpm)','Power (W)','Cadence (spm)','Ground contact (ms)','Step length (mm)','Vertical oscillation (mm)','Vertical ratio (%)'])
                    fig=px.line(h,x='Date',y=metric,color='Environment',markers=True,template='plotly_white',hover_data=['Session','Distance km'])
                    if metric.startswith('Pace'): fig.update_yaxes(autorange='reversed')
                    st.plotly_chart(fig,use_container_width=True)
                    st.dataframe(h.round(2),hide_index=True,use_container_width=True)
                    st.caption('Compare similar speeds, terrain and workout types. FIT dynamics units are provisional until checked against Garmin Connect.')
            else:
                by_id={r['activity_id']:r for r in pool}
                selected=st.selectbox('Select activity',list(by_id),format_func=lambda i:f"{by_id[i]['activity_date']} · {activities.get(i,{}).get('activity_name') or by_id[i]['activity_type']} · {(by_id[i].get('session_summary',{}).get('total_distance') or 0)/1000:.2f} km")
                try:
                    detail=db.table('garmin_activity_details').select('*').eq('activity_id',selected).execute().data[0]
                except Exception as e:
                    st.error(f'Could not load selected activity: {type(e).__name__}'); detail=None
                if detail:
                    s=detail.get('session_summary') or {}; km=(s.get('total_distance') or 0)/1000; sec=s.get('total_timer_time') or 0
                    a,b,c,d=st.columns(4); a.metric('Distance',f'{km:.2f} km'); b.metric('Timer duration',clock(sec)); c.metric('Average pace',format_pace(sec/60/km) if km>0 and sec>0 else '—'); d.metric('Average HR',fmt(s.get('avg_heart_rate'),' bpm',0))
                    fields=['seconds','distance_m','speed_mps','hr','cadence_spm','power_w','gct_ms','step_length_mm','vertical_oscillation_mm','vertical_ratio','altitude_m']
                    t=numeric(pd.DataFrame(detail.get('time_series') or []),fields).sort_values('seconds')
                    t['Elapsed minutes']=t['seconds']/60; t['Distance (km)']=t['distance_m']/1000
                    t['Pace (min/km)']=1000/60/t['speed_mps'].where(t['speed_mps']>0)
                    if section=='Activity Explorer':
                        axis=st.radio('Horizontal axis',['Distance (km)','Elapsed minutes'],horizontal=True)
                        metrics={'Pace (min/km)':'Pace (min/km)','hr':'Heart rate (bpm)','cadence_spm':'Cadence (spm)','power_w':'Running power (W)','gct_ms':'Ground contact time (ms)','step_length_mm':'Step length (mm)','vertical_oscillation_mm':'Vertical oscillation (mm)','vertical_ratio':'Vertical ratio (%)'}
                        if detail['activity_type'] in ['running','trail_running','track_running']: metrics['altitude_m']='Elevation (m)'
                        chosen=st.multiselect('Graphs',list(metrics),default=['Pace (min/km)','hr','cadence_spm','power_w'],format_func=lambda k:metrics[k])
                        for k in chosen:
                            line_chart(t.rename(columns={k:metrics[k]}),axis,metrics[k],metrics[k],k=='Pace (min/km)', '#E87524' if k=='hr' else '#123C58')
                        st.caption('Five-second averages; pace is derived from mean speed. Missing values are not interpolated. Dynamics units remain provisional.')
                        st.subheader('Kilometre splits')
                        splits=numeric(pd.DataFrame(detail.get('kilometre_splits') or []),['distance_m','elapsed_seconds','pace_seconds_per_km','avg_hr','avg_power','cadence_spm'])
                        if not splits.empty:
                            splits['Distance km']=splits['distance_m']/1000; splits['Pace']=splits['pace_seconds_per_km'].map(lambda v:format_pace(v/60))
                            splits['Elapsed time']=splits['elapsed_seconds'].map(lambda v:clock(v) if pd.notna(v) else '—')
                            st.dataframe(splits[['split','Distance km','Elapsed time','Pace','avg_hr','avg_power','cadence_spm']].round(2),hide_index=True,use_container_width=True)
                            line_chart(splits.assign(**{'Pace (min/km)':splits['pace_seconds_per_km']/60}),'split','Pace (min/km)','Kilometre pacing',True)
                        else: st.info('No calculated splits available.')
                        st.caption('Calculated splits use elapsed time, including pauses; final partial split is included. Garmin recorded laps are available separately.')
                    elif section=='Intervals & Laps':
                        laps=numeric(pd.DataFrame(detail.get('laps') or []),['distance_m','timer_seconds','avg_hr','max_hr','avg_power','cadence_spm','gct_ms'])
                        if laps.empty: st.info('No recorded laps.')
                        else:
                            laps['Distance km']=laps['distance_m']/1000; laps['Pace (min/km)']=laps['timer_seconds']/60/laps['Distance km'].where(laps['Distance km']>0)
                            laps['Pace']=laps['Pace (min/km)'].map(format_pace)
                            st.dataframe(laps[['lap','intensity','lap_trigger','Distance km','timer_seconds','Pace','avg_hr','max_hr','avg_power','cadence_spm']].round(2),hide_index=True,use_container_width=True)
                            for k,title in [('Pace (min/km)','Lap pace'),('avg_hr','Lap average heart rate'),('avg_power','Lap average power')]: line_chart(laps,'lap',k,title,k.startswith('Pace'))
                            work=st.multiselect('Select work laps',laps['lap'].tolist(),key=f'work_{selected}')
                            recovery=st.multiselect('Select recovery laps',[i for i in laps['lap'] if i not in work],key=f'recovery_{selected}')
                            comparison=[]
                            for label,ids in [('Work',work),('Recovery',recovery)]:
                                g=laps[laps['lap'].isin(ids)]; distance=g['Distance km'].sum(); duration=g['timer_seconds'].sum()
                                if len(g):
                                    valid=g.dropna(subset=['avg_hr','timer_seconds']); weight=valid['timer_seconds'].sum()
                                    comparison.append({'Group':label,'Laps':len(g),'Distance km':distance,'Pace':format_pace(duration/60/distance) if distance>0 else '—','Weighted HR':(valid['avg_hr']*valid['timer_seconds']).sum()/weight if weight>0 else None})
                            if comparison: st.dataframe(pd.DataFrame(comparison).round(2),hide_index=True)
                            st.caption('Select actual work and recovery laps manually. Auto-laps do not necessarily correspond to intervals.')
                    else:
                        st.subheader('Steady-state aerobic efficiency')
                        st.caption('Exploratory estimate from five-second averages, not original one-second samples. Use only for continuous, steady efforts under comparable conditions.')
                        if t.empty or t['Elapsed minutes'].max()<20: st.info('At least 20 minutes of recorded data required.')
                        else:
                            end=float(t['Elapsed minutes'].max()); start,stop=st.slider('Analysis window (elapsed minutes)',0.,end,(min(10.,end/4),max(min(10.,end/4),end-5)),key=f'drift_{selected}')
                            confirmed=st.checkbox('Selected window is a continuous steady effort without intervals, major hills or pauses',key=f'steady_{selected}')
                            g=t[t['Elapsed minutes'].between(start,stop)].copy(); valid=g[g['hr'].between(30,250)&(g['speed_mps']>0)]
                            mid=(start+stop)/2; halves=[valid[valid['Elapsed minutes']<mid],valid[valid['Elapsed minutes']>=mid]]
                            coverage=len(valid)/max(1,(stop-start)*60/5)
                            gaps=g['seconds'].diff().dropna(); gap_ok=not gaps.empty and gaps.max()<=10
                            timer_stops=[e for e in detail.get('timer_events',[]) if e.get('seconds') is not None and start*60<e['seconds']<stop*60 and str(e.get('event_type','')).startswith('stop')]
                            if confirmed and stop-start>=20 and coverage>=.9 and gap_ok and not timer_stops and all(len(h)>=100 for h in halves):
                                ef=[h['speed_mps'].mean()*60/h['hr'].mean() for h in halves]; drift=100*(1-ef[1]/ef[0]); cv=100*valid['speed_mps'].std()/valid['speed_mps'].mean()
                                a,b,c=st.columns(3); a.metric('Aerobic decoupling',fmt(drift,' %')); b.metric('Speed variability (CV)',fmt(cv,' %')); c.metric('Valid sample coverage',fmt(min(coverage,1)*100,' %'))
                                st.dataframe(pd.DataFrame([{'Half':i+1,'Efficiency (m/min/bpm)':ef[i],'HR (bpm)':h['hr'].mean(),'Pace':format_pace(1000/60/h['speed_mps'].mean())} for i,h in enumerate(halves)]).round(2),hide_index=True)
                                st.caption('Positive decoupling indicates lower speed-to-HR efficiency in the second half. Heat, terrain, fatigue and sensor accuracy affect results.')
                            else: st.info('Select and confirm a steady window of at least 20 minutes with sufficient coverage and no detected timer stops or major recording gaps.')
                            line_chart(g,'Elapsed minutes','hr','Heart rate (bpm)',color='#E87524'); line_chart(g,'Elapsed minutes','Pace (min/km)','Pace (min/km)',True)
else:
    st.header(page); st.info('Coming in a future update.')
