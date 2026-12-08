from __future__ import annotations
import os, re
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, DateTime, ForeignKey, Text, JSON, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from passlib.context import CryptContext
from jose import jwt, JWTError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from .resume_tools import analyze_resume, extract_text

DATABASE_URL=os.getenv('DATABASE_URL','postgresql+psycopg://jobhunter:jobhunter@db:5432/jobhunter')
SECRET=os.getenv('JWT_SECRET',''); ALGORITHM='HS256'; pwd=CryptContext(schemes=['argon2'],deprecated='auto')
engine=create_engine(DATABASE_URL,pool_pre_ping=True); SessionLocal=sessionmaker(engine,expire_on_commit=False)
class Base(DeclarativeBase): pass
class User(Base):
 __tablename__='users'; id:Mapped[int]=mapped_column(primary_key=True); email:Mapped[str]=mapped_column(String(320),unique=True,index=True); full_name:Mapped[str]=mapped_column(String(160),default=''); password_hash:Mapped[str]=mapped_column(String(256)); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Preference(Base):
 __tablename__='preferences'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),unique=True); regions:Mapped[list]=mapped_column(JSON,default=list); categories:Mapped[list]=mapped_column(JSON,default=list); max_age_hours:Mapped[int]=mapped_column(Integer,default=24)
class Job(Base):
 __tablename__='jobs'; id:Mapped[int]=mapped_column(primary_key=True); title:Mapped[str]=mapped_column(String(240)); company:Mapped[str]=mapped_column(String(240)); location:Mapped[str]=mapped_column(String(240)); source:Mapped[str]=mapped_column(String(80)); url:Mapped[str]=mapped_column(Text,unique=True); posted_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True); category:Mapped[str]=mapped_column(String(80)); description:Mapped[str]=mapped_column(Text,default='')
class SavedJob(Base):
 __tablename__='saved_jobs'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True); job_id:Mapped[int]=mapped_column(ForeignKey('jobs.id',ondelete='CASCADE')); status:Mapped[str]=mapped_column(String(40),default='Saved'); notes:Mapped[str]=mapped_column(Text,default=''); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Draft(Base):
 __tablename__='drafts'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True); kind:Mapped[str]=mapped_column(String(40)); content:Mapped[dict]=mapped_column(JSON); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class ExampleJob(Base):
 __tablename__='example_jobs'; id:Mapped[int]=mapped_column(primary_key=True); title:Mapped[str]=mapped_column(String(240)); company:Mapped[str]=mapped_column(String(240)); location:Mapped[str]=mapped_column(String(240)); category:Mapped[str]=mapped_column(String(80)); description:Mapped[str]=mapped_column(Text); status:Mapped[str]=mapped_column(String(40),default='Example — not a live listing')
class Register(BaseModel): email:EmailStr;password:str=Field(min_length=10,max_length=128);full_name:str=Field(default='',max_length=160)
class Login(BaseModel):email:EmailStr;password:str
class AnalysisIn(BaseModel):resume_text:str=Field(min_length=1,max_length=100000);job_description:str=Field(min_length=1,max_length=50000)
class DraftIn(BaseModel):kind:str;content:dict
class PreferencesIn(BaseModel):regions:list[str]=[];categories:list[str]=[];max_age_hours:int=Field(default=24,ge=1,le=24)
class DiscoverIn(BaseModel):
 categories:list[str]=['HR / HRIS','DevOps / Cloud','Data Engineering'];regions:list[str]=['India','Worldwide']

app=FastAPI(title='AI Job Hunter API',version='1.0.0')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
scheduler=AsyncIOScheduler(timezone='UTC')
def db():
 s=SessionLocal()
 try: yield s
 finally:s.close()
def token_for(u:User):return jwt.encode({'sub':str(u.id),'exp':datetime.now(timezone.utc)+timedelta(hours=12)},SECRET,algorithm=ALGORITHM)
def current_user(authorization:Optional[str]=Header(None),s:Session=Depends(db)):
 if not SECRET:raise HTTPException(503,'Set JWT_SECRET before enabling authentication')
 try:
  scheme,raw=authorization.split();payload=jwt.decode(raw,SECRET,algorithms=[ALGORITHM]);u=s.get(User,int(payload['sub']))
  if scheme.lower()!='bearer' or not u:raise ValueError()
  return u
 except (Exception,JWTError):raise HTTPException(401,'Please sign in again')
def job_json(j:Job):return {'id':j.id,'title':j.title,'company':j.company,'location':j.location,'source':j.source,'url':j.url,'posted_at':j.posted_at.isoformat(),'category':j.category,'description':j.description,'status':'New'}
@app.on_event('startup')
async def startup():
 if not SECRET: print('WARNING: set JWT_SECRET in .env before exposing this service')
 Base.metadata.create_all(engine)
 with SessionLocal() as s:
  if not s.scalar(select(ExampleJob).limit(1)):
   s.add_all([ExampleJob(title='Senior HRIS Analyst',company='Example · people systems',location='Bengaluru, India',category='HR / HRIS',description='Example only. Configure a public job board feed and discover current listings.'),ExampleJob(title='Platform Engineer',company='Example · cloud platform',location='Remote · India',category='DevOps / Cloud',description='Example only. Configure a public job board feed and discover current listings.'),ExampleJob(title='Data Platform Engineer',company='Example · data systems',location='Remote · International',category='Data Engineering',description='Example only. Configure a public job board feed and discover current listings.')]);s.commit()
 scheduler.add_job(refresh_jobs,'interval',hours=24,id='daily-job-discovery',replace_existing=True);scheduler.start()
@app.on_event('shutdown')
async def shutdown():
 if scheduler.running:scheduler.shutdown()
@app.get('/api/health')
def health():return {'status':'ok','service':'ai-job-hunter-api'}
@app.post('/api/auth/register')
def register(body:Register,s:Session=Depends(db)):
 email=body.email.lower()
 if s.scalar(select(User).where(User.email==email)):raise HTTPException(409,'An account with this email already exists')
 u=User(email=email,full_name=body.full_name.strip(),password_hash=pwd.hash(body.password));s.add(u);s.commit();s.refresh(u);return {'access_token':token_for(u),'token_type':'bearer','user':{'email':u.email,'full_name':u.full_name}}
@app.post('/api/auth/login')
def login(body:Login,s:Session=Depends(db)):
 u=s.scalar(select(User).where(User.email==body.email.lower()))
 if not u or not pwd.verify(body.password,u.password_hash):raise HTTPException(401,'Email or password was not recognized')
 return {'access_token':token_for(u),'token_type':'bearer','user':{'email':u.email,'full_name':u.full_name}}
@app.get('/api/auth/me')
def me(u:User=Depends(current_user)):return {'email':u.email,'full_name':u.full_name}
@app.post('/api/resume/parse')
async def parse_resume(file:UploadFile=File(...),u:User=Depends(current_user)):
 content=await file.read(10*1024*1024+1)
 if len(content)>10*1024*1024:raise HTTPException(413,'Resume files must be 10 MB or smaller')
 try:return {'text':extract_text(file.filename or '',content)}
 except ValueError as e:raise HTTPException(400,str(e))
@app.post('/api/resume/analyze')
def analyze(body:AnalysisIn,u:User=Depends(current_user)):return analyze_resume(body.job_description,body.resume_text)
@app.post('/api/resume/drafts',status_code=201)
def save_draft(body:DraftIn,u:User=Depends(current_user),s:Session=Depends(db)):
 d=Draft(user_id=u.id,kind=body.kind,content=body.content);s.add(d);s.commit();s.refresh(d);return {'id':d.id,'kind':d.kind,'created_at':d.created_at.isoformat()}
@app.get('/api/resume/drafts')
def drafts(u:User=Depends(current_user),s:Session=Depends(db)):return [{'id':d.id,'kind':d.kind,'content':d.content,'created_at':d.created_at.isoformat()} for d in s.scalars(select(Draft).where(Draft.user_id==u.id).order_by(Draft.created_at.desc()))]
@app.put('/api/preferences')
def preferences(body:PreferencesIn,u:User=Depends(current_user),s:Session=Depends(db)):
 p=s.scalar(select(Preference).where(Preference.user_id==u.id))
 if not p:p=Preference(user_id=u.id);s.add(p)
 p.regions=body.regions;p.categories=body.categories;p.max_age_hours=body.max_age_hours;s.commit();return {'regions':p.regions,'categories':p.categories,'max_age_hours':p.max_age_hours}
@app.get('/api/jobs')
def list_jobs(category:Optional[str]=None,region:Optional[str]=None,u:User=Depends(current_user),s:Session=Depends(db)):
 cutoff=datetime.now(timezone.utc)-timedelta(hours=24);rows=list(s.scalars(select(Job).where(Job.posted_at>=cutoff).order_by(Job.posted_at.desc())))
 if category:rows=[j for j in rows if j.category==category]
 if region and region.lower()!='worldwide':rows=[j for j in rows if region.lower() in j.location.lower() or 'remote' in j.location.lower()]
 return {'jobs':[job_json(j) for j in rows]}
@app.get('/api/jobs/examples')
def example_jobs(u:User=Depends(current_user),s:Session=Depends(db)):
 return {'jobs':[{'id':j.id,'title':j.title,'company':j.company,'location':j.location,'category':j.category,'description':j.description,'status':j.status} for j in s.scalars(select(ExampleJob))]}
@app.post('/api/jobs/discover')
async def discover(body:DiscoverIn=DiscoverIn(),u:User=Depends(current_user),s:Session=Depends(db)):
 count=await refresh_jobs(body.categories,body.regions);s.expire_all();cutoff=datetime.now(timezone.utc)-timedelta(hours=24);rows=s.scalars(select(Job).where(Job.posted_at>=cutoff).order_by(Job.posted_at.desc()));return {'jobs':[job_json(j) for j in rows],'count':count,'checked_at':datetime.now(timezone.utc).isoformat(),'sources':['Greenhouse','Lever','Remotive']}
@app.post('/api/jobs/{job_id}/save')
def save_job(job_id:int,u:User=Depends(current_user),s:Session=Depends(db)):
 if not s.get(Job,job_id):raise HTTPException(404,'Role not found')
 item=s.scalar(select(SavedJob).where(SavedJob.user_id==u.id,SavedJob.job_id==job_id))
 if not item:item=SavedJob(user_id=u.id,job_id=job_id);s.add(item);s.commit()
 return {'status':item.status}
@app.put('/api/applications/{job_id}')
def update_application(job_id:int,status:str='Applied',notes:str='',u:User=Depends(current_user),s:Session=Depends(db)):
 if not s.get(Job,job_id):raise HTTPException(404,'Role not found')
 item=s.scalar(select(SavedJob).where(SavedJob.user_id==u.id,SavedJob.job_id==job_id))
 if not item:item=SavedJob(user_id=u.id,job_id=job_id);s.add(item)
 item.status=status[:40];item.notes=notes[:10000];s.commit();return {'status':item.status}
@app.get('/api/applications')
def applications(u:User=Depends(current_user),s:Session=Depends(db)):
 rows=s.scalars(select(SavedJob).where(SavedJob.user_id==u.id).order_by(SavedJob.created_at.desc()));return [{'job':job_json(x.job),'status':x.status,'notes':x.notes,'created_at':x.created_at.isoformat()} for x in rows]

def _fetch_json(url:str):
 import httpx
 r=httpx.get(url,timeout=15,headers={'User-Agent':'AIJobHunter/1.0 contact: configure JOB_HUNTER_CONTACT'});r.raise_for_status();return r.json()
def _fetch_feeds(categories:list[str],regions:list[str]):
 import httpx
 now=datetime.now(timezone.utc);cutoff=now-timedelta(hours=24);results=[];timeout=httpx.Timeout(12)
 def category(title:str,description:str):
  t=(title+' '+description).lower()
  if any(k in t for k in ['hris','human resources','people operations','workday','people systems','talent acquisition','hr manager']):return 'HR / HRIS'
  if any(k in t for k in ['devops','platform engineer','cloud engineer','site reliability','kubernetes','infrastructure engineer']):return 'DevOps / Cloud'
  if any(k in t for k in ['data engineer','data platform','analytics engineer','data pipeline','data infrastructure']):return 'Data Engineering'
  return None
 def add(title,company,loc,url,source,posted,desc,region='Worldwide'):
  c=category(title,desc)
  if not c or c not in categories or not url:return
  try:date=datetime.fromisoformat(str(posted).replace('Z','+00:00'))
  except (ValueError,TypeError):return
  if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
  if date<cutoff:return
  if region.lower() not in ['worldwide','india','india + remote'] and region.lower() not in loc.lower() and 'remote' not in loc.lower():return
  results.append({'title':str(title)[:240],'company':str(company)[:240],'location':str(loc or 'Remote')[:240],'source':source,'url':url,'posted_at':date,'category':c,'description':str(desc)[:10000]})
 with httpx.Client(timeout=timeout,headers={'User-Agent':'AIJobHunter/1.0 (public job board feeds)'}) as client:
  # Greenhouse and Lever publish company-specific board APIs; board slugs are set by the operator.
  for slug in filter(None,os.getenv('GREENHOUSE_BOARDS','').split(',')):
   try:
    for x in client.get(f'https://boards-api.greenhouse.io/v1/boards/{slug.strip()}/jobs?content=true').json().get('jobs',[]):
     content=re.sub('<[^>]+>',' ',x.get('content',''));loc=x.get('location',{}).get('name','Worldwide')
     add(x.get('title',''),slug.strip(),loc,x.get('absolute_url',''),'Greenhouse',x.get('updated_at'),content, 'India' if 'india' in loc.lower() else 'Worldwide')
   except Exception as e:print(f'Greenhouse board {slug.strip()} unavailable: {e}')
  for slug in filter(None,os.getenv('LEVER_SITES','').split(',')):
   try:
    for x in client.get(f'https://api.lever.co/v0/postings/{slug.strip()}?mode=json').json():
     cats=x.get('categories',{});loc=cats.get('location','Worldwide');
     add(x.get('text',''),slug.strip(),loc,x.get('hostedUrl',''),'Lever',x.get('createdAt') and datetime.fromtimestamp(x['createdAt']/1000,tz=timezone.utc).isoformat(),x.get('descriptionPlain',''),'India' if 'india' in loc.lower() else 'Worldwide')
   except Exception as e:print(f'Lever site {slug.strip()} unavailable: {e}')
  try:
   page=1
   while page<=3:
    data=client.get('https://remotive.com/api/remote-jobs',params={'category':'software-dev','limit':100,'page':page}).json();items=data.get('jobs',[])
    if not items:break
    for x in items:
     posted=datetime.fromisoformat(x['publication_date'].replace('Z','+00:00'))
     add(x.get('title',''),x.get('company_name',''),x.get('candidate_required_location','Worldwide'),x.get('url',''),'Remotive',posted.isoformat(),x.get('description',''))
    if len(items)<100:break
    page+=1
  except Exception as e:print(f'Remotive feed unavailable: {e}')
 return results
async def refresh_jobs(categories=None,regions=None):
 import asyncio
 categories=categories or ['HR / HRIS','DevOps / Cloud','Data Engineering'];regions=regions or ['India','Worldwide']
 items=await asyncio.to_thread(_fetch_feeds,categories,regions);s=SessionLocal();count=0
 try:
  for x in items:
   existing=s.scalar(select(Job).where(Job.url==x['url']))
   if existing:
    for k,v in x.items():setattr(existing,k,v)
   else:s.add(Job(**x))
   count+=1
  s.commit()
 finally:s.close()
 return count
