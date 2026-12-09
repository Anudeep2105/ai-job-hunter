from __future__ import annotations
import os, re, html
from datetime import datetime, timedelta, timezone
from typing import Optional
from xml.etree import ElementTree
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, DateTime, ForeignKey, Text, JSON, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from passlib.context import CryptContext
from jose import jwt, JWTError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from .resume_tools import ai_tailor_resume, analyze_resume, extract_text

DATABASE_URL=os.getenv('DATABASE_URL','postgresql+psycopg://jobhunter:jobhunter@db:5432/jobhunter')
if os.getenv('COMPOSE_DB')=='1' and os.getenv('POSTGRES_PASSWORD'):
 DATABASE_URL=URL.create('postgresql+psycopg',username=os.getenv('POSTGRES_USER','jobhunter'),password=os.getenv('POSTGRES_PASSWORD'),host=os.getenv('POSTGRES_HOST','db'),port=int(os.getenv('POSTGRES_PORT','5432')),database=os.getenv('POSTGRES_DB','jobhunter'))
SECRET=os.getenv('JWT_SECRET',''); ALGORITHM='HS256'; pwd=CryptContext(schemes=['argon2'],deprecated='auto')
engine=create_engine(DATABASE_URL,pool_pre_ping=True); SessionLocal=sessionmaker(engine,expire_on_commit=False)
class Base(DeclarativeBase): pass
class User(Base):
 __tablename__='users'; id:Mapped[int]=mapped_column(primary_key=True); email:Mapped[str]=mapped_column(String(320),unique=True,index=True); full_name:Mapped[str]=mapped_column(String(160),default=''); password_hash:Mapped[str]=mapped_column(String(256)); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Preference(Base):
 __tablename__='preferences'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),unique=True); regions:Mapped[list]=mapped_column(JSON,default=list); categories:Mapped[list]=mapped_column(JSON,default=list); max_age_hours:Mapped[int]=mapped_column(Integer,default=24)
class Job(Base):
 __tablename__='jobs'; id:Mapped[int]=mapped_column(primary_key=True); title:Mapped[str]=mapped_column(String(240)); company:Mapped[str]=mapped_column(String(240)); location:Mapped[str]=mapped_column(String(240)); source:Mapped[str]=mapped_column(String(80)); url:Mapped[str]=mapped_column(Text,unique=True); posted_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True); application_deadline:Mapped[Optional[datetime]]=mapped_column(DateTime(timezone=True),nullable=True); experience_level:Mapped[str]=mapped_column(String(80),default='Not specified'); category:Mapped[str]=mapped_column(String(80)); description:Mapped[str]=mapped_column(Text,default='')
class SavedJob(Base):
 __tablename__='saved_jobs'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True); job_id:Mapped[int]=mapped_column(ForeignKey('jobs.id',ondelete='CASCADE')); status:Mapped[str]=mapped_column(String(40),default='Saved'); notes:Mapped[str]=mapped_column(Text,default=''); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Draft(Base):
 __tablename__='drafts'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True); kind:Mapped[str]=mapped_column(String(40)); content:Mapped[dict]=mapped_column(JSON); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class ExampleJob(Base):
 __tablename__='example_jobs'; id:Mapped[int]=mapped_column(primary_key=True); title:Mapped[str]=mapped_column(String(240)); company:Mapped[str]=mapped_column(String(240)); location:Mapped[str]=mapped_column(String(240)); category:Mapped[str]=mapped_column(String(80)); description:Mapped[str]=mapped_column(Text); status:Mapped[str]=mapped_column(String(40),default='Example — not a live listing')
class Register(BaseModel): email:EmailStr;password:str=Field(min_length=10,max_length=128);full_name:str=Field(default='',max_length=160)
class Login(BaseModel):email:EmailStr;password:str
class AnalysisIn(BaseModel):resume_text:str=Field(min_length=1,max_length=100000);job_description:str=Field(min_length=1,max_length=50000);use_ai:bool=False
class DraftIn(BaseModel):kind:str;content:dict
class PreferencesIn(BaseModel):regions:list[str]=[];categories:list[str]=[];max_age_hours:int=Field(default=24,ge=1,le=24)
class DiscoverIn(BaseModel):
 categories:list[str]=['HR / HRIS','DevOps / Cloud','Data Engineering'];regions:list[str]=['India','Worldwide']

app=FastAPI(title='AI Job Hunter API',version='1.1.0')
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
def clean_job_description(value):
 text_value=str(value or '')
 for _ in range(3):
  decoded=html.unescape(text_value)
  if decoded==text_value:break
  text_value=decoded
 text_value=re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', text_value)
 text_value=re.sub(r'(?i)<br\s*/?>', '\n', text_value)
 text_value=re.sub(r'(?i)</(?:p|li|h[1-6]|div|ul|ol)>', '\n', text_value)
 text_value=re.sub(r'<[^>]+>', ' ', text_value)
 text_value=html.unescape(text_value)
 return re.sub(r'\s+', ' ', text_value).strip()[:10000]
def job_json(j:Job,sr_no:Optional[int]=None):return {'id':j.id,'sr_no':sr_no,'title':j.title,'company':j.company,'location':j.location,'source':j.source,'url':j.url,'posted_at':j.posted_at.isoformat(),'application_deadline':j.application_deadline.isoformat() if j.application_deadline else None,'experience_level':j.experience_level or 'Not specified','category':j.category,'description':clean_job_description(j.description),'status':'New'}
@app.on_event('startup')
async def startup():
 if not SECRET: print('WARNING: set JWT_SECRET in .env before exposing this service')
 Base.metadata.create_all(engine)
 with engine.begin() as conn:
  conn.execute(text("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS application_deadline TIMESTAMPTZ"))
  conn.execute(text("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS experience_level VARCHAR(80) NOT NULL DEFAULT 'Not specified'"))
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
def analyze(body:AnalysisIn,u:User=Depends(current_user)):
 result=analyze_resume(body.job_description,body.resume_text);result['ai_enabled']=False
 if body.use_ai:
  ai_result,ai_note=ai_tailor_resume(body.job_description,body.resume_text,result)
  if ai_result:result.update(ai_result)
  else:result['ai_note']=ai_note
 return result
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
 return {'jobs':[job_json(j,i) for i,j in enumerate(rows,1)]}
@app.get('/api/jobs/examples')
def example_jobs(u:User=Depends(current_user),s:Session=Depends(db)):
 return {'jobs':[{'id':j.id,'title':j.title,'company':j.company,'location':j.location,'category':j.category,'description':j.description,'status':j.status} for j in s.scalars(select(ExampleJob))]}
@app.post('/api/jobs/discover')
async def discover(body:DiscoverIn=DiscoverIn(),u:User=Depends(current_user),s:Session=Depends(db)):
 count=await refresh_jobs(body.categories,body.regions);s.expire_all();cutoff=datetime.now(timezone.utc)-timedelta(hours=24);rows=list(s.scalars(select(Job).where(Job.posted_at>=cutoff).order_by(Job.posted_at.desc())));note=''
 if not rows:note='No configured source returned a posting with a reliable timestamp in the last 24 hours. Add public Greenhouse or Lever board slugs in .env, then try again.'
 return {'jobs':[job_json(j,i) for i,j in enumerate(rows,1)],'count':count,'checked_at':datetime.now(timezone.utc).isoformat(),'sources':['Greenhouse','Lever','Remotive','Arbeitnow'],'note':note}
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
 def category(title:str,description:str,source_category:str=''):
  t=(title+' '+description+' '+source_category).lower()
  if any(k in t for k in ['hris','human resources','human resource','people operations','people partner','workday','people systems','talent acquisition','recruiter','recruiting']) or re.search(r'\bhr\b',t):return 'HR / HRIS'
  if any(k in t for k in ['devops','platform engineer','cloud engineer','site reliability','kubernetes','infrastructure engineer']):return 'DevOps / Cloud'
  if any(k in t for k in ['data engineer','data platform','analytics engineer','data pipeline','data infrastructure']):return 'Data Engineering'
  return None
 def parse_posted(value):
  if isinstance(value,datetime):return value
  if isinstance(value,(int,float)):return datetime.fromtimestamp(value,tz=timezone.utc)
  if not value:return None
  raw=str(value).strip().replace('Z','+00:00')
  relative=re.search(r'(\d+)\s+(minute|hour|day)s?\s+ago',raw,re.I)
  if relative:
   amount=int(relative.group(1));unit=relative.group(2).lower();delta=timedelta(minutes=amount) if unit=='minute' else timedelta(hours=amount) if unit=='hour' else timedelta(days=amount)
   return datetime.now(timezone.utc)-delta
  if raw.lower() in {'today','just now'}:return datetime.now(timezone.utc)
  for parser in (lambda x:datetime.fromisoformat(x),lambda x:datetime.strptime(x,'%d-%m-%Y %H:%M:%S'),lambda x:datetime.strptime(x,'%Y-%m-%d %H:%M:%S')):
   try:return parser(raw)
   except (ValueError,TypeError):pass
  return None
 def feed_items(payload,content_type=''):
  if 'xml' in content_type.lower() or str(payload).lstrip().startswith('<'):
   root=ElementTree.fromstring(payload if isinstance(payload,bytes) else str(payload).encode())
   items=[]
   for node in root.iter():
    if node.tag.rsplit('}',1)[-1].lower() in {'item','entry'}:
     row={}
     for child in list(node):
      key=child.tag.rsplit('}',1)[-1].lower();value=''.join(child.itertext()).strip()
      if key=='link' and child.attrib.get('href'):value=child.attrib['href']
      row[key]=html.unescape(value)
     items.append(row)
   return items
  data=payload if isinstance(payload,dict) else {}
  if isinstance(data,list):return data
  for key in ('jobs_results','results','jobs','data','listings','items'):
   if isinstance(data.get(key),list):return data[key]
  return []
 def parse_deadline(value,description=''):
  if isinstance(value,datetime):return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
  if isinstance(value,(int,float)):return datetime.fromtimestamp(value,tz=timezone.utc)
  raw=str(value or '').strip().replace('Z','+00:00')
  candidates=[raw]
  match=re.search(r'(?:apply by|application deadline|applications? close|closing date|last date to apply)\s*[:\-]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',description,re.I)
  if match:candidates.append(match.group(1))
  for candidate in candidates:
   for parser in (lambda x:datetime.fromisoformat(x),lambda x:datetime.strptime(x,'%d-%m-%Y'),lambda x:datetime.strptime(x,'%d/%m/%Y'),lambda x:datetime.strptime(x,'%Y-%m-%d')):
    try:
     date=parser(candidate);return date if date.tzinfo else date.replace(tzinfo=timezone.utc)
    except (ValueError,TypeError):pass
  return None
 def derive_experience(title,description='',source_category=''):
  t=(title+' '+description+' '+source_category).lower()
  for label,terms in [('Intern / Entry level',['intern','internship','entry level','entry-level','graduate','trainee']),('Junior',['junior','jr.','0-2 years','1-2 years']),('Mid level',['mid-level','mid level','2-5 years','3-5 years']),('Senior',['senior','sr.','5+ years','5-7 years','experienced']),('Lead / Principal',['lead','principal','staff']),('Manager / Director',['manager','director','head of'])]:
   if any(term in t for term in terms):return label
  return 'Not specified'
 def add(title,company,loc,url,source,posted,desc,region='Worldwide',source_category='',deadline=None,experience=''):
  c=category(title,desc,source_category)
  if not c or c not in categories or not url:return
  date=parse_posted(posted)
  if not date:return
  if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
  if date<cutoff:return
  if region.lower() not in ['worldwide','india','india + remote'] and region.lower() not in loc.lower() and 'remote' not in loc.lower():return
  clean_description=clean_job_description(desc)
  results.append({'title':str(title)[:240],'company':str(company)[:240],'location':str(loc or 'Remote')[:240],'source':source,'url':url,'posted_at':date,'application_deadline':parse_deadline(deadline,clean_description),'experience_level':experience or derive_experience(str(title),clean_description,source_category),'category':c,'description':clean_description})
 with httpx.Client(timeout=timeout,headers={'User-Agent':'AIJobHunter/1.0 (public job board feeds)'}) as client:
  # Greenhouse and Lever publish company-specific board APIs; board slugs are set by the operator.
  for slug in filter(None,os.getenv('GREENHOUSE_BOARDS','').split(',')):
   try:
    for x in client.get(f'https://boards-api.greenhouse.io/v1/boards/{slug.strip()}/jobs?content=true').json().get('jobs',[]):
     content=re.sub('<[^>]+>',' ',x.get('content',''));loc=x.get('location',{}).get('name','Worldwide');metadata=' '.join(str(item.get('value','')) for item in (x.get('metadata') or []) if isinstance(item,dict))
     add(x.get('title',''),slug.strip(),loc,x.get('absolute_url',''),'Greenhouse',x.get('updated_at'),content, 'India' if 'india' in loc.lower() else 'Worldwide',metadata)
   except Exception as e:print(f'Greenhouse board {slug.strip()} unavailable: {e}')
  for slug in filter(None,os.getenv('LEVER_SITES','').split(',')):
   try:
    for x in client.get(f'https://api.lever.co/v0/postings/{slug.strip()}?mode=json').json():
     cats=x.get('categories',{});loc=cats.get('location','Worldwide');level=cats.get('level','');
     add(x.get('text',''),slug.strip(),loc,x.get('hostedUrl',''),'Lever',x.get('createdAt') and datetime.fromtimestamp(x['createdAt']/1000,tz=timezone.utc).isoformat(),x.get('descriptionPlain',''),'India' if 'india' in loc.lower() else 'Worldwide',level,experience=level)
   except Exception as e:print(f'Lever site {slug.strip()} unavailable: {e}')
  try:
   for feed_category in ('software-dev','devops','data','human-resources'):
    page=1
    while page<=3:
     data=client.get('https://remotive.com/api/remote-jobs',params={'category':feed_category,'limit':100,'page':page}).json();items=data.get('jobs',[])
     if not items:break
     for x in items:
      add(x.get('title',''),x.get('company_name',''),x.get('candidate_required_location','Worldwide'),x.get('url',''),'Remotive',x.get('publication_date'),x.get('description',''),source_category=x.get('category',''),deadline=x.get('deadline'),experience=x.get('job_type',''))
     if len(items)<100:break
     page+=1
  except Exception as e:print(f'Remotive feed unavailable: {e}')
  try:
   data=client.get('https://www.arbeitnow.com/api/job-board-api').json()
   for x in data.get('data',[]):
    tags=x.get('tags') or []
    source_categories=x.get('categories') or []
    source_category=' '.join([str(v) for v in tags+source_categories])
    location=x.get('location') or ('Remote' if x.get('remote') else 'Europe')
    add(x.get('title',''),x.get('company_name',''),location,x.get('url',''),'Arbeitnow',x.get('created_at') or x.get('posted_at'),x.get('description',''),source_category=source_category,deadline=x.get('valid_through') or x.get('application_deadline'))
  except Exception as e:print(f'Arbeitnow feed unavailable: {e}')
  configured_feeds={
   'Indeed':os.getenv('INDEED_FEED_URL',''),
   'LinkedIn':os.getenv('LINKEDIN_FEED_URL',''),
   'Naukri':os.getenv('NAUKRI_FEED_URL',''),
   'Monster':os.getenv('MONSTER_FEED_URL',''),
   'Shine':os.getenv('SHINE_FEED_URL',''),
  }
  for source,feed_url in configured_feeds.items():
   if not feed_url:continue
   try:
    response=client.get(feed_url);response.raise_for_status();payload=response.json() if 'json' in response.headers.get('content-type','').lower() else response.text
    for x in feed_items(payload,response.headers.get('content-type','')):
     add(x.get('title') or x.get('job_title',''),x.get('company') or x.get('company_name',''),x.get('location') or x.get('job_location','Worldwide'),x.get('url') or x.get('link') or x.get('apply_url',''),source,x.get('posted_at') or x.get('publication_date') or x.get('created_at') or x.get('date'),x.get('description') or x.get('content',''),source_category=x.get('category') or x.get('tags',''),deadline=x.get('application_deadline') or x.get('deadline') or x.get('valid_through'),experience=x.get('experience_level') or x.get('level') or x.get('experience',''))
   except Exception as e:print(f'{source} feed unavailable: {e}')
  serpapi_key=os.getenv('SERPAPI_KEY','').strip()
  if serpapi_key:
   for query in filter(None,[x.strip() for x in os.getenv('GOOGLE_JOBS_QUERIES','HRIS analyst,DevOps cloud engineer,Data engineer').split(',')]):
    try:
     payload=client.get('https://serpapi.com/search.json',params={'engine':'google_jobs','q':query,'location':os.getenv('GOOGLE_JOBS_LOCATION','India'),'api_key':serpapi_key,'hl':'en'}).json()
     for x in payload.get('jobs_results',[]):
      extensions=x.get('detected_extensions') or {};options=x.get('apply_options') or [];url=(options[0].get('link') if options and isinstance(options[0],dict) else '') or x.get('share_link','')
      add(x.get('title',''),x.get('company_name',''),x.get('location','Worldwide'),url,f"Google Jobs · {x.get('via','') or 'Google'}",extensions.get('posted_at') or x.get('posted_at'),x.get('description',''),source_category=x.get('job_type',''),experience=x.get('experience_level',''))
    except Exception as e:print(f'Google Jobs feed unavailable: {e}')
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

