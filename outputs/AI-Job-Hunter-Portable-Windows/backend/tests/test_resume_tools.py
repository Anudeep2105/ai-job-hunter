from app.resume_tools import analyze_resume, clean_text, extract_text
import io, zipfile

def test_analyze_is_truthful_and_requires_approval():
    result=analyze_resume('Senior Data Engineer Python Spark AWS','Python developer with Spark experience')
    assert result['keyword_overlap_percent'] > 0
    assert 'not an ATS score' in result['score_note']
    assert 'Add only terms that accurately describe your experience.' in result['tailored_resume']
    assert result['recruiter_email_draft']['requires_user_approval'] is True

def test_parse_text_and_clean_nulls():
    assert extract_text('resume.txt',b'Ada\x00\n\n\nEngineer')=='Ada\n\nEngineer'

def test_extract_docx_paragraphs():
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Ada Lovelace</w:t></w:r></w:p></w:body></w:document>')
    assert extract_text('resume.docx',data.getvalue())=='Ada Lovelace'
