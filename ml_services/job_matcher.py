# Job-resume matching using sentence-transformers (all-MiniLM-L6-v2), CPU-only
from __future__ import absolute_import
import math

_sentence_model = None


def _get_model():
    global _sentence_model
    if _sentence_model is not None:
        return _sentence_model
    try:
        from sentence_transformers import SentenceTransformer
        from ml_services.config import EMBEDDING_MODEL
        _sentence_model = SentenceTransformer(EMBEDDING_MODEL)
        return _sentence_model
    except Exception:
        return None


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def embed_texts(model, texts):
    """Embed list of strings. Returns list of lists (vectors)."""
    if not model or not texts:
        return []
    try:
        return model.encode(texts, convert_to_numpy=True).tolist()
    except Exception:
        return []


def match_jobs(resume_extracted, jobs_list):
    """
    Score and sort jobs by match to resume.
    resume_extracted: dict from resume_extractor.extract_resume_details()
    jobs_list: list of dicts with keys: role, skills, experience, location (and optionally recruiter)
    Returns list of dicts: { job, score } sorted by score descending.
    """
    from ml_services.resume_extractor import resume_to_match_text

    resume_text = resume_to_match_text(resume_extracted)
    if not resume_text:
        resume_text = (resume_extracted.get("raw_text_preview") or "")[:2000]

    job_texts = []
    for j in jobs_list:
        role = j.get("role") or ""
        skills = j.get("skills") or ""
        exp = j.get("experience") or ""
        loc = j.get("location") or ""
        job_texts.append(" ".join([str(role), str(skills), str(exp), str(loc)]).strip() or "Job")

    model = _get_model()
    if not model:
        # Fallback: no model, return jobs with score 0.5
        return [{"job": j, "score": 0.5} for j in jobs_list]

    texts_to_embed = [resume_text] + job_texts
    vectors = embed_texts(model, texts_to_embed)
    if not vectors or len(vectors) < 2:
        return [{"job": j, "score": 0.5} for j in jobs_list]

    resume_vec = vectors[0]
    job_vecs = vectors[1 : 1 + len(jobs_list)]
    scored = []
    for j, jvec in zip(jobs_list, job_vecs):
        score = _cosine(resume_vec, jvec)
        scored.append({"job": j, "score": round(score, 4)})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored


def match_jobs_from_raw_resume_text(raw_resume_text, jobs_list):
    """When you only have raw text (e.g. from blockchain), build a minimal extracted dict."""
    from ml_services.resume_extractor import extract_skills_from_text
    extracted = {
        "summary": raw_resume_text[:2000],
        "skills": extract_skills_from_text(raw_resume_text),
        "experience": [],
        "raw_text_preview": raw_resume_text[:2000],
    }
    return match_jobs(extracted, jobs_list)


# Role-to-common-skills mapping for missing-skills recommendation
ROLE_SKILLS = {
    "developer": ["python", "java", "javascript", "sql", "git", "rest", "api", "problem solving"],
    "software engineer": ["python", "java", "c++", "sql", "git", "agile", "testing", "communication"],
    "data analyst": ["sql", "excel", "python", "data analysis", "tableau", "power bi", "communication"],
    "data scientist": ["python", "machine learning", "sql", "r", "statistics", "data analysis"],
    "project manager": ["project management", "agile", "scrum", "communication", "leadership", "jira"],
    "devops": ["docker", "kubernetes", "aws", "linux", "ci/cd", "jenkins", "python"],
    "frontend": ["javascript", "react", "html", "css", "angular", "vue", "typescript"],
    "backend": ["python", "java", "node", "sql", "rest", "api", "mongodb"],
    "full stack": ["javascript", "python", "react", "node", "sql", "html", "css", "git"],
    "engineer": ["problem solving", "communication", "excel", "project management", "analytics"],
}


def hiring_probability_and_missing_skills(resume_extracted, target_role):
    """
    Compute hiring probability (0-100) for target role based on resume, and list of missing skills.
    Uses same embedding similarity (resume vs role description) and role-skills mapping.
    """
    from ml_services.resume_extractor import resume_to_match_text
    resume_text = resume_to_match_text(resume_extracted) if resume_extracted else ""
    if not resume_text:
        resume_text = (resume_extracted or {}).get("raw_text_preview", "")[:2000]
    resume_skills = set((resume_extracted or {}).get("skills") or [])
    role_lower = (target_role or "").lower().strip()
    # Similarity: embed resume vs "target role" text
    model = _get_model()
    if model and resume_text and role_lower:
        try:
            vecs = embed_texts(model, [resume_text, role_lower + " role position"])
            if len(vecs) >= 2:
                sim = _cosine(vecs[0], vecs[1])
                probability = int(round(sim * 100))
                probability = max(0, min(100, probability))
            else:
                probability = 50
        except Exception:
            probability = 50
    else:
        probability = 50
    # Missing skills: find best matching role key and recommend skills not in resume
    missing = []
    for key, skills in ROLE_SKILLS.items():
        if key in role_lower or role_lower in key:
            for s in skills:
                if s.lower() not in [x.lower() for x in resume_skills]:
                    missing.append(s)
            break
    if not missing and role_lower:
        for key, skills in ROLE_SKILLS.items():
            if any(w in role_lower for w in key.split()):
                for s in skills:
                    if s.lower() not in [x.lower() for x in resume_skills]:
                        missing.append(s)
                break
    if not missing:
        missing = ["communication", "problem solving", "relevant certifications", "portfolio projects"]
    return probability, list(dict.fromkeys(missing))[:10]
