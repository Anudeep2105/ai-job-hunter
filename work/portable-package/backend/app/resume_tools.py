"""Resume parsing, keyword analysis, and truthful tailoring based on the earlier RoleReady tool."""
from __future__ import annotations

import html
import io
import re
import zipfile
from collections import Counter
from xml.etree import ElementTree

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
