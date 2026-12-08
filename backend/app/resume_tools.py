"""Resume parsing, keyword analysis, and truthful tailoring based on the earlier RoleReady tool."""
from __future__ import annotations

import html
import io
import json
import os
import re
import zipfile
from collections import Counter
from xml.etree import ElementTree

import httpx

STOP_WORDS = set("about above across after again against all also among an and any are as at be because been before being below between both but by can could did do does doing down during each few for from further get got had has have having he her here hers herself him himself his how i if in into is it its itself just me more most my myself no nor not of off on once only or other our ours ourselves out over own same she should so some such than that the their theirs themselves then there these they this those through to too under until up very was we were what when where which while who whom why will with would you your yours yourselves looking seeking role job team work experience skills responsibilities qualifications the a use using must preferred required strong ability years candidates candidate join within able".split())
_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
_WORD = re.compile(r"[a-z][a-z+#.-]{2,}", re.I)
_TITLE = re.compile(r"engineer|manager|designer|analyst|developer|director|specialist|associate|consultant|scientist|coordinator|lead|architect|officer|intern|product|marketing|sales|recruiter", re.I)


def extract_text(filename: str, content: bytes) -> str:
    """Extract readable text from TXT, DOCX or text-based PDF uploads."""
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext in {"txt", "md", "text"}:
        text = content.decode("utf-8-sig", errors="replace")
    elif ext == "docx":
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        text = "\n".join("".join(node.itertext()) for node in root.findall(".//w:p", ns))
    elif ext == "pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF parsing requires the bundled pypdf dependency") from exc
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
    else:
        raise ValueError("Supported resume formats are PDF, DOCX, and TXT")
    return clean_text(text)


def clean_text(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text.replace("\x00", ""))).strip()


def analyze_resume(jd: str, resume: str) -> dict:
    words = [w.lower() for w in _WORD.findall(jd) if w.lower() not in STOP_WORDS]
    terms = [w for w, _ in Counter(words).most_common(24)]
    lowered = resume.lower()
    matched = [term for term in terms if term in lowered]
    missing = [term for term in terms if term not in lowered]
    lines = [line.strip() for line in jd.splitlines() if line.strip()]
    title = next((line for line in lines[:8] if len(line) < 110 and _TITLE.search(line)), "the role")
    emails = list(dict.fromkeys(_EMAIL.findall(jd)))
    return {
        "terms": terms,
        "matched": matched,
        "missing": missing,
        "keyword_overlap_percent": round(len(matched) / len(terms) * 100) if terms else 0,
        "score_note": "Rough text keyword overlap only; this is not an ATS score.",
        "job_title": title,
        "contact_emails": emails,
        "tailored_resume": resume.strip() + ("\n\nROLE TERMS TO REVIEW\n" + " · ".join(missing[:14]) + "\n(Add only terms that accurately describe your experience.)" if missing else ""),
        "cover_letter": (f"Dear Hiring Manager,\n\nI’m writing to express my interest in {title}. My experience in {', '.join(matched[:3]) or 'the areas outlined in my resume'} may be relevant to this opportunity. Please personalize this draft with specific examples from your experience.\n\nThank you for your time and consideration.\n\nSincerely,\nApplicant"),
        "recruiter_email_draft": {"to": emails[0] if emails else "", "subject": f"Application for {title}", "body": f"Hello,\n\nI’m reaching out to apply for {title}. I’ve attached my resume for your consideration. Please personalize this draft before sending.\n\nThank you for your time.\n\nBest,\nApplicant", "requires_user_approval": True},
    }


def ai_tailor_resume(jd: str, resume: str, baseline: dict) -> tuple[dict | None, str]:
    """Use the OpenAI Responses API for opt-in, evidence-grounded tailoring."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None, "AI tailoring is not configured. Add OPENAI_API_KEY on the backend to enable it."

    model = os.getenv("OPENAI_MODEL", "gpt-6.2-astra").strip() or "gpt-6.2-astra"
    prompt = f"""Return only valid JSON with these keys: job_summary, match_summary, match_score, strengths, gaps, tailored_resume, cover_letter, recruiter_email_subject, recruiter_email_body, note.

You are an exacting resume editor. Summarize the job in 2-3 sentences, assess the candidate's evidence-based fit from 0 to 100 (not an ATS score), list concrete strengths and gaps, and tailor the resume to the job description using only facts explicitly present in the candidate resume. Never invent employers, dates, titles, certifications, metrics, tools, industries, or achievements. Do not add a requirement merely because it appears in the job description. Keep the result professional, concise, and truthful. The recruiter email is a draft and must not claim that an application was submitted.

<CANDIDATE_RESUME>
{resume[:30000]}
</CANDIDATE_RESUME>
<JOB_DESCRIPTION>
{jd[:30000]}
</JOB_DESCRIPTION>
"""
    try:
        response = httpx.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "input": prompt, "max_output_tokens": 2400},
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
        raw = payload.get("output_text", "")
        if not raw:
            chunks = []
            for item in payload.get("output", []):
                for content in item.get("content", []):
                    if isinstance(content, dict) and isinstance(content.get("text"), str):
                        chunks.append(content["text"])
            raw = "\n".join(chunks)
        raw = raw.strip().strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
        parsed = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
        required = ("job_summary", "match_summary", "tailored_resume", "cover_letter", "recruiter_email_subject", "recruiter_email_body")
        if not all(isinstance(parsed.get(key), str) and parsed[key].strip() for key in required):
            raise ValueError("AI response did not include all required draft fields")
        score = max(0, min(100, int(parsed.get("match_score"))))
        strengths = [str(item).strip() for item in parsed.get("strengths", []) if str(item).strip()][:8]
        gaps = [str(item).strip() for item in parsed.get("gaps", []) if str(item).strip()][:8]
        return {
            "ai_job_summary": parsed["job_summary"].strip()[:2000],
            "ai_match_summary": parsed["match_summary"].strip()[:2000],
            "ai_match_score": score,
            "ai_strengths": strengths,
            "ai_gaps": gaps,
            "tailored_resume": parsed["tailored_resume"].strip()[:30000],
            "cover_letter": parsed["cover_letter"].strip()[:12000],
            "recruiter_email_draft": {
                "to": baseline["recruiter_email_draft"].get("to", ""),
                "subject": parsed["recruiter_email_subject"].strip()[:240],
                "body": parsed["recruiter_email_body"].strip()[:12000],
                "requires_user_approval": True,
            },
            "ai_enabled": True,
            "ai_model": model,
            "ai_note": str(parsed.get("note") or "AI-assisted draft; verify every statement against your experience before using it.")[:500],
        }, ""
    except Exception:
        return None, "AI tailoring was unavailable, so the evidence-based draft was kept. Check the API key, model, and backend logs."

