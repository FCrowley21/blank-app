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
