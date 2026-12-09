import streamlit as st
import pandas as pd
import plotly.express as px
import json
from datetime import date, timedelta
from supabase import create_client

st.set_page_config(page_title='Running Performance Lab', page_icon='🏃', layout='wide')
TYPES=['Easy','Recovery','Threshold','Intervals','Long run','Hill sprints','Strides','Race','Strength','Cycling','Swimming','Rest']
COLS=['Date','Session','Planned km','Actual km','Notes']
RACE_COLS=['Date','Race','Distance km','Target','Status']

def starter():
    start=date(2026,11,30)
    rows=[]
    for i,total in enumerate([45,48,50,55,42,55,58,60,63,48,63,66,68,70,53]):
        long=round(total*.28)
        a=round(total*.18)
        b=round(total*.20)
        distances=[a,b,0,a,0,long,total-2*a-b-long]
        for j,(kind,km) in enumerate(zip(['Easy','Threshold','Rest','Easy','Rest','Long run','Recovery'],distances)):
            rows.append([start+timedelta(days=i*7+j),kind,float(km),None,''])
    return pd.DataFrame(rows,columns=COLS)

def clean_plan(df):
    df=df[COLS].copy()
    df['Date']=pd.to_datetime(df['Date'],errors='raise').dt.date
    if df['Date'].isna().any(): raise ValueError('Every session needs a date.')
    if not df['Session'].isin(TYPES).all(): raise ValueError('Invalid session type.')
    for c in ['Planned km','Actual km']:
        df[c]=pd.to_numeric(df[c],errors='raise').astype(float)
        if (df[c].dropna()<0).any() or (df[c].dropna()==float('inf')).any(): raise ValueError('Mileage must be finite and non-negative.')
    return df

def clean_races(df):
    df=df[RACE_COLS].copy()
    df['Date']=pd.to_datetime(df['Date'],errors='raise').dt.date
    if df['Date'].isna().any(): raise ValueError('Every race needs a date.')
    df['Distance km']=pd.to_numeric(df['Distance km'],errors='raise')
    if not ((df['Distance km']>0)&(df['Distance km']<1000)).all(): raise ValueError('Enter valid race distances.')
    return df

def get_database():
    return create_client(
        st.secrets["supabase"]["url"],
        st.secrets["supabase"]["key"]
    )

def save_dashboard():
    data = {
        "plan": json.loads(
            st.session_state.plan.to_json(
                orient="records", date_format="iso"
            )
        ),
        "races": json.loads(
            st.session_state.races.to_json(
                orient="records", date_format="iso"
            )
        ),
        "goals": dict(st.session_state.goals)
    }

    get_database().table("dashboard_data").upsert({
        "id": "main",
        "data": data
    }).execute()

if 'plan' not in st.session_state:
    st.session_state.plan=starter()
    st.session_state.races=pd.DataFrame([[date(2027,2,21),'6 km Road Race',6.,'22:00','Target / unverified'],[date(2027,5,3),'6 Mile Road Race',9.656064,'35:30','Target / unverified']],columns=RACE_COLS)
    st.session_state.goals={'threshold':'4:23','pb':'17:02','peak':80}
    st.session_state.rev=0

st.markdown('''<style>div[data-testid="stMetric"] {background:#1B2230;padding:16px;border:1px solid #293548;border-radius:12px;} div[data-testid="stMetricValue"] {font-weight:650;} .block-container {padding-top:2rem;}</style>''',unsafe_allow_html=True)
st.sidebar.title('🏃 Performance Lab')
page=st.sidebar.radio('Navigation',['Overview','Training Planner','Race Calendar','Settings & Backup','Performance','Personal Bests','Calculators','Recovery','Shoe Tracker'])
st.sidebar.caption('Version 2.0 · Session storage')
st.title('Running Performance Lab')
st.caption('2027 Training & Racing Season')
plan=st.session_state.plan
races=st.session_state.races
goals=st.session_state.goals

def weekly():
    d=plan.copy()
    d['Week']=pd.to_datetime(d['Date']).dt.to_period('W-SUN').dt.start_time
    return d.groupby('Week')[['Planned km','Actual km']].sum(min_count=1).reset_index()

def countdowns():
    upcoming=races[races['Date']>=date.today()].sort_values('Date').head(4)
    if upcoming.empty: st.info('No upcoming races entered.')
    for _,r in upcoming.iterrows():
        with st.container(border=True):
            a,b,c=st.columns([2,1,1])
            a.subheader(str(r['Race']))
            a.caption(f"{r['Date']:%d/%m/%Y} · {r['Status']}")
            b.metric('Days to go',(r['Date']-date.today()).days)
            c.metric('Target',str(r['Target']))

if page=='Overview':
    w=weekly()
    monday=pd.Timestamp(date.today()-timedelta(days=date.today().weekday()))
    current=w[w['Week']==monday]
    planned=current['Planned km'].iloc[0] if not current.empty else 0
    actual=current['Actual km'].iloc[0] if not current.empty else None
    a,b,c,d=st.columns(4)
    a.metric('This week · planned',f'{planned:g} km' if pd.notna(planned) else '—')
    b.metric('This week · logged',f'{actual:g} km' if pd.notna(actual) else '—')
    c.metric('Threshold estimate',goals['threshold']+'/km')
    d.metric('Historical 5K PB',goals['pb'])
    period=st.radio('Chart period',['Weekly','Monthly'],horizontal=True)
    if period=='Monthly':
        chart=plan.copy(); chart['Period']=pd.to_datetime(chart['Date']).dt.to_period('M').dt.start_time
        chart=chart.groupby('Period')[['Planned km','Actual km']].sum(min_count=1).reset_index()
    else: chart=w.rename(columns={'Week':'Period'})
    chart['Planned km'] = pd.to_numeric(chart['Planned km'], errors='coerce').astype(float)
    chart['Actual km'] = pd.to_numeric(chart['Actual km'], errors='coerce').astype(float)
    fig=px.bar(chart,x='Period',y=['Planned km','Actual km'],barmode='group',template='plotly_dark',color_discrete_sequence=['#3B82F6','#22C55E'],labels={'value':'Distance (km)','variable':'Mileage'})
    fig.update_layout(paper_bgcolor='#0E1117',plot_bgcolor='#0E1117',legend_title_text='')
    st.plotly_chart(fig,use_container_width=True)
    st.caption('Actual mileage is blank until entered. Initial planned mileage is an editable example.')
    st.subheader('Upcoming races'); countdowns()
elif page=='Training Planner':
    st.header('Training planner')
    chosen=st.date_input('Select any date in the week',date.today(),format='DD/MM/YYYY')
    start=chosen-timedelta(days=chosen.weekday()); end=start+timedelta(days=6)
    mask=(plan['Date']>=start)&(plan['Date']<=end)
    subset=plan.loc[mask].copy().reset_index(drop=True)
    if subset.empty: subset=pd.DataFrame([[start+timedelta(days=i),'Rest',0.,None,''] for i in range(7)],columns=COLS)
    st.caption(f'{start:%d/%m/%Y} – {end:%d/%m/%Y}')
    with st.form('week_editor'):
        edited=st.data_editor(subset,num_rows='dynamic',hide_index=True,use_container_width=True,key=f'week_{start}_{st.session_state.rev}',column_config={'Date':st.column_config.DateColumn(format='DD/MM/YYYY',required=True),'Session':st.column_config.SelectboxColumn(options=TYPES,required=True),'Planned km':st.column_config.NumberColumn(min_value=0.,format='%.2f'),'Actual km':st.column_config.NumberColumn(min_value=0.,format='%.2f')})
        save=st.form_submit_button('Save training week',type='primary')
    if save:
        try:
            edited=clean_plan(edited)
            if not edited['Date'].between(start,end).all(): raise ValueError('Dates must stay within the selected week.')
            st.session_state.plan=pd.concat([plan.loc[~mask],edited],ignore_index=True).sort_values('Date')
            st.session_state.rev+=1; st.rerun()
        except Exception as e: st.error(str(e))
    a,b=st.columns(2); a.metric('Saved planned mileage',f"{subset['Planned km'].sum():.1f} km"); actual=subset['Actual km'].sum(min_count=1); b.metric('Saved actual mileage',f'{actual:.1f} km' if pd.notna(actual) else '—')
    st.subheader('All training weeks'); st.dataframe(weekly(),hide_index=True,use_container_width=True)
elif page=='Race Calendar':
    st.header('Race calendar'); countdowns()
    with st.form('race_editor'):
        edited=st.data_editor(races,num_rows='dynamic',hide_index=True,use_container_width=True,key=f'races_{st.session_state.rev}',column_config={'Date':st.column_config.DateColumn(format='DD/MM/YYYY',required=True),'Distance km':st.column_config.NumberColumn(min_value=0.01,format='%.3f'),'Status':st.column_config.SelectboxColumn(options=['Target / unverified','Provisional','Confirmed','Completed','Cancelled'])})
        save=st.form_submit_button('Save races',type='primary')
    if save:
        try: st.session_state.races=clean_races(edited); st.session_state.rev+=1; st.rerun()
        except Exception as e: st.error(str(e))
elif page=='Settings & Backup':
    st.header('Settings & Backup')
    with st.form('goals'):
        threshold=st.text_input('Estimated threshold pace (min/km)',goals['threshold']); pb=st.text_input('Historical 5K PB',goals['pb']); peak=st.number_input('Peak weekly mileage target',min_value=0,max_value=250,value=int(goals['peak']))
        if st.form_submit_button('Save goals'): st.session_state.goals={'threshold':threshold,'pb':pb,'peak':peak}; st.success('Goals saved for this session.')
    st.warning('Changes live in this browser session only. Download a backup before refreshing or closing the app.')

from supabase import create_client

try:
    supabase = create_client(
        st.secrets["supabase"]["url"],
        st.secrets["supabase"]["key"]
    )

    supabase.table("dashboard_data").select("id").limit(1).execute()

    st.sidebar.success("Database connected")

except Exception:
    st.sidebar.error("Database connection failed")

