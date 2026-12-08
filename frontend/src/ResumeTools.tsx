import { FormEvent, useState } from 'react';

type Analysis = {
  terms:string[]; matched:string[]; missing:string[]; keyword_overlap_percent:number; score_note:string; job_title:string;
  tailored_resume:string; cover_letter:string;
  recruiter_email_draft:{to:string;subject:string;body:string;requires_user_approval:boolean};
  ai_enabled?:boolean; ai_model?:string; ai_note?:string; ai_job_summary?:string; ai_match_summary?:string;
  ai_match_score?:number; ai_strengths?:string[]; ai_gaps?:string[];
};

function AiMatchPanel({result}:{result:Analysis}) {
  if (!result.ai_enabled) return null;
  return <article className="panel">
    <div className="result-heading"><div><label className="field-label">AI REVIEW</label><h2>Job summary &amp; match</h2></div><span className="badge">{result.ai_match_score ?? '—'}% MATCH</span></div>
    <p><b>Job summary</b><br/>{result.ai_job_summary}</p>
    <p><b>Evidence-based match</b><br/>{result.ai_match_summary}</p>
    <div className="term-list">{(result.ai_strengths||[]).map(item=><span key={`s-${item}`} className="term">Strength: {item}</span>)}{(result.ai_gaps||[]).map(item=><span key={`g-${item}`} className="term">Gap: {item}</span>)}</div>
  </article>;
}

/** Resume Parser + Optimizer: deterministic by default, with explicit opt-in AI tailoring. */
export function ResumeTools({token,onSaveDraft}:{token:string;onSaveDraft:(draft:Analysis)=>void}) {
  const [resume,setResume]=useState(''),[jd,setJd]=useState(''),[useAI,setUseAI]=useState(false),[result,setResult]=useState<Analysis|null>(null),[error,setError]=useState('');
  async function read(file?:File) { if(!file)return; const form=new FormData();form.append('file',file);try{const r=await fetch('/api/resume/parse',{method:'POST',headers:{Authorization:`Bearer ${token}`},body:form});const d=await r.json();if(!r.ok)throw Error(d.detail||'Unable to read file');setResume(d.text);setError('');}catch(e){setError(e instanceof Error?e.message:'Unable to read file')} }
  async function analyze(e:FormEvent){e.preventDefault();setError('');try{const r=await fetch('/api/resume/analyze',{method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({resume_text:resume,job_description:jd,use_ai:useAI})});const d=await r.json();if(!r.ok)throw Error(d.detail||'Analysis failed');setResult(d);onSaveDraft(d)}catch(e){setError(e instanceof Error?e.message:'Analysis failed')}}
  return <section className="tool-page"><header className="page-head"><div><div className="eyebrow">CAREER TOOLKIT / RESUME</div><h1>Make your experience easier to find.</h1><p>Parse a resume, compare it with a job description, then review an honest, evidence-based draft.</p></div><span className="badge">PRIVATE TO YOUR ACCOUNT</span></header>
    <form onSubmit={analyze} className="resume-grid"><article className="panel"><label className="field-label">01 / YOUR RESUME</label><label className="upload-box"><input type="file" accept=".pdf,.docx,.txt" onChange={e=>read(e.target.files?.[0])}/><span className="upload-icon">↑</span><b>Drop a resume or browse</b><small>PDF, DOCX or TXT · parsed in your private workspace</small></label><textarea required value={resume} onChange={e=>setResume(e.target.value)} placeholder="Your parsed resume text appears here. Review it carefully before continuing." rows={14}/><div className="word-count">{resume.trim()?resume.trim().split(/\s+/).length:0} words · Editable before analysis</div></article>
    <article className="panel"><label className="field-label">02 / TARGET ROLE</label><label className="input-label">Job description</label><textarea required value={jd} onChange={e=>setJd(e.target.value)} placeholder="Paste a job description to compare skills and responsibilities…" rows={17}/><label className="check-row"><input type="checkbox" checked={useAI} onChange={e=>setUseAI(e.target.checked)}/><span><b>Enable AI tailoring</b><small>Sends your resume and job description to OpenAI only when checked.</small></span></label><button className="primary wide" type="submit">{useAI?'AI tailor &amp; optimize':'Parse &amp; optimize'} <span>↗</span></button></article></form>
    {error&&<p className="error-banner">{error}</p>}{result&&<div className="analysis-results"><article className="panel score-panel"><div className="score-number">{result.keyword_overlap_percent}<small>%</small></div><div><b>{result.matched.length} of {result.terms.length} role terms appear in your resume</b><p>{result.score_note}</p>{result.ai_note&&<p>{result.ai_enabled?'AI-assisted: ':'AI note: '}{result.ai_note}</p>}</div></article><AiMatchPanel result={result}/><article className="panel"><div className="result-heading"><div><label className="field-label">REVIEW BEFORE USING</label><h2>Tailoring suggestions {result.ai_enabled&&<span className="badge">AI-ASSISTED</span>}</h2></div><button className="secondary" onClick={()=>onSaveDraft(result)}>Save draft</button></div><p>These terms are absent from the text. Add only terms that accurately describe your background.</p><div className="term-list">{result.missing.slice(0,14).map(k=><span key={k} className="term">+ {k}</span>)}</div><h3>Resume draft</h3><textarea rows={14} readOnly value={result.tailored_resume}/><h3>Cover letter draft</h3><textarea rows={8} readOnly value={result.cover_letter}/><h3>Recruiter email draft <span className="badge">APPROVAL REQUIRED</span></h3><p className="muted">Draft only. Nothing is sent. Review and approve before using in an email app.</p><input className="text-input" value={result.recruiter_email_draft.subject} readOnly/><textarea rows={5} readOnly value={result.recruiter_email_draft.body}/></article></div>}</section>
}

