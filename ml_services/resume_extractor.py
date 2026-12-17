# Resume extraction: PDF/DOCX text + entity/skills extraction (Hugging Face NER + regex)
from __future__ import absolute_import
import os
import re
import json
import base64

# Text extraction
try:
    import PyPDF2
except ImportError:
    PyPDF2 = None
try:
    from docx import Document as DocxDocument
except ImportError:
    DocxDocument = None

# NER (optional)
_ner_pipeline = None

# Common skills list for matching (subset; extend as needed)
COMMON_SKILLS = [
    "python", "java", "javascript", "sql", "aws", "react", "node", "html", "css",
    "machine learning", "data analysis", "excel", "project management", "agile",
    "communication", "leadership", "problem solving", "c++", "c#", ".net", "php",
    "docker", "kubernetes", "linux", "git", "rest", "api", "mongodb", "redis",
    "tensorflow", "pytorch", "nlp", "cv", "scrum", "jira", "tableau", "power bi",
    "azure", "gcp", "devops", "ci/cd", "jenkins", "testing", "cybersecurity",
    "r", "spark", "hadoop", "kafka", "graphql", "angular", "vue", "typescript",
]


def _get_ner_pipeline():
    global _ner_pipeline
    if _ner_pipeline is not None:
        return _ner_pipeline
    try:
        from transformers import pipeline
        from ml_services.config import NER_MODEL
        _ner_pipeline = pipeline("ner", model=NER_MODEL, aggregation_strategy="simple")
        return _ner_pipeline
    except Exception:
        return None


def extract_text_from_pdf(content):
    if PyPDF2 is None:
        return ""
    try:
        from io import BytesIO
        reader = PyPDF2.PdfReader(BytesIO(content))
        parts = []
        for page in reader.pages:
            t = page.extract_text()
            if t:
                parts.append(t)
        return "\n".join(parts)
    except Exception:
        return ""


def extract_text_from_docx(content):
    if DocxDocument is None:
        return ""
    try:
        from io import BytesIO
        doc = DocxDocument(BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)
    except Exception:
        return ""


def extract_text(content, filename):
    """Extract raw text from PDF or DOCX. Supports .pdf, .docx (and .doc if docx can read)."""
    fn = (filename or "").lower()
    if fn.endswith(".pdf"):
        return extract_text_from_pdf(content)
    if fn.endswith(".docx") or fn.endswith(".doc"):
        return extract_text_from_docx(content)
    # Fallback: try pdf then docx
    if content[:5] == b"%PDF-":
        return extract_text_from_pdf(content)
    return extract_text_from_docx(content)


def extract_email(text):
    m = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
    return m.group(0) if m else ""


def extract_phone(text):
    # Common phone patterns
    m = re.search(r"(\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{2,4}[-.\s]?\d{2,4}([-.\s]?\d{2,4})?", text)
    return (m.group(0).strip() if m else "").replace("\n", " ")[:30]


def extract_skills_from_text(text):
    """Match COMMON_SKILLS and tokenized words (2+ chars) that look like skills."""
    text_lower = text.lower()
    found = set()
    for s in COMMON_SKILLS:
        if s in text_lower:
            found.add(s)
    # Optional: tokenize and keep words that appear in all-caps or after "skills:" etc.
    for match in re.finditer(r"(?:skills?|expertise|proficient in|experience with)\s*[:\-]?\s*([^\n.]+)", text_lower, re.I):
        part = match.group(1)
        for word in re.findall(r"[a-zA-Z#+]+", part):
            w = word.lower()
            if len(w) >= 2 and w in COMMON_SKILLS:
                found.add(w)
    return list(found)


def extract_entities_ner(text):
    """Use Hugging Face NER for PERSON, ORG, etc. (CPU)."""
    pipe = _get_ner_pipeline()
    if not pipe or not text.strip():
        return {}
    try:
        # NER models have token limit; use first ~4000 chars
        chunk = text[:4000].replace("\n", " ")
        out = pipe(chunk)
        by_type = {}
        for ent in (out if isinstance(out, list) else []):
            if isinstance(ent, dict):
                label = ent.get("entity_group") or ent.get("entity", "")
                word = ent.get("word", "").strip()
            else:
                continue
            if label in ("PER", "PERSON", "B-PER", "I-PER"):
                by_type.setdefault("names", []).append(word)
            elif label in ("ORG", "B-ORG", "I-ORG"):
                by_type.setdefault("organizations", []).append(word)
        # Dedupe and take first few
        for k in by_type:
            seen = set()
            uniq = []
            for x in by_type[k]:
                x = x.replace("##", "").strip()
                if x and x not in seen:
                    seen.add(x)
                    uniq.append(x)
            by_type[k] = uniq[:15]
        return by_type
    except Exception:
        return {}


def extract_education(text):
    """Simple regex for degree and institution patterns."""
    education = []
    for m in re.finditer(r"(?:(?:b\.?s\.?|b\.?a\.?|m\.?s\.?|m\.?a\.?|b\.?tech|m\.?tech|ph\.?d|b\.?e\.?|m\.?e\.?|b\.?com|m\.?com)\b[^.]*\.?)", text, re.I):
        education.append(m.group(0).strip()[:200])
    for m in re.finditer(r"(?:university|college|institute|school of)[^.\n]{2,120}", text, re.I):
        education.append(m.group(0).strip()[:120])
    return list(dict.fromkeys(education))[:10]


def extract_experience_sentences(text):
    """Heuristic: lines/sentences with job-like keywords."""
    experience = []
    for line in text.split("\n"):
        line = line.strip()
        if not line or len(line) < 10:
            continue
        if re.search(r"\d{4}\s*[-–—]\s*(?:present|\d{4})", line, re.I) or re.search(
            r"(?:engineer|developer|manager|analyst|consultant|lead|director|intern)", line, re.I
        ):
            experience.append(line[:300])
    return experience[:20]


def extract_resume_details(content, filename):
    """
    Extract structured details from resume (PDF/DOCX).
    Returns dict: name, email, phone, summary, skills, experience, education, languages, certifications.
    """
    raw = extract_text(content, filename)
    if not raw.strip():
        return {"raw_text_preview": "", "skills": [], "error": "Could not extract text from file."}

    # Regex-based
    email = extract_email(raw)
    phone = extract_phone(raw)
    skills = extract_skills_from_text(raw)
    education = extract_education(raw)
    experience = extract_experience_sentences(raw)

    # Optional NER for name/org
    entities = extract_entities_ner(raw)
    names = entities.get("names", [])
    name = names[0] if names else ""

    # Summary: first 2–3 non-empty lines or first 400 chars
    lines = [l.strip() for l in raw.split("\n") if l.strip() and len(l.strip()) > 20]
    summary = " ".join(lines[:3])[:400] if lines else raw[:400]

    # Simple certifications/languages (keyword)
    certs = []
    for m in re.finditer(r"(?:certification|certified|aws|google cloud|azure|pmp|cissp)\s*[:\-]?\s*[^.\n]+", raw, re.I):
        certs.append(m.group(0).strip()[:150])
    languages = []
    for m in re.finditer(r"(?:english|spanish|french|german|mandarin|hindi|language)s?\s*[:\-]?\s*[^.\n]+", raw, re.I):
        languages.append(m.group(0).strip()[:100])

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "summary": summary,
        "skills": skills,
        "experience": experience,
        "education": education[:10],
        "languages": languages[:5] or [],
        "certifications": certs[:10] or [],
        "raw_text_preview": raw[:1500],
    }


def resume_to_match_text(extracted):
    """Build a single string for embedding: summary + skills + experience snippet."""
    parts = [
        extracted.get("summary") or "",
        " ".join(extracted.get("skills") or []),
        " ".join((extracted.get("experience") or [])[:3]),
    ]
    return " ".join(p for p in parts if p).strip() or extracted.get("raw_text_preview", "")[:2000]


def encode_resume_for_blockchain(extracted):
    """JSON + base64 for storing in blockchain."""
    return base64.b64encode(json.dumps(extracted).encode("utf-8")).decode("ascii")


def decode_resume_from_blockchain(b64_str):
    """Decode blockchain resume payload to dict."""
    try:
        return json.loads(base64.b64decode(b64_str.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
