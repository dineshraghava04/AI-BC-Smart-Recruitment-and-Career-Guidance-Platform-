# Career insights: skill-based trending courses (API) and external resources
from __future__ import absolute_import
import os
import urllib.parse

try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen

from ml_services.config import (
    LINKEDIN_JOBS_BASE,
    INDEED_JOBS_BASE,
    GLASSDOOR_JOBS_BASE,
    DEFAULT_JOB_LOCATION,
    RAPIDAPI_UDEMY_HOST,
    RAPIDAPI_COURSES_URL,
)


def get_courses_for_skills(skills, limit=15):
    """
    Return trending/recommended courses for given skills using an external API.
    Uses RapidAPI Udemy if RAPIDAPI_KEY is set; else returns curated fallback per skill.
    """
    if not skills:
        skills = ["programming", "career development"]
    keywords = " ".join(skills[:5])  # top 5 skills

    api_key = os.environ.get("RAPIDAPI_KEY") or os.environ.get("RAPIDAPI_KEY_UDEMY")
    if api_key:
        try:
            url = RAPIDAPI_COURSES_URL + "?search=" + urllib.parse.quote(keywords)
            req = Request(url)
            req.add_header("X-RapidAPI-Key", api_key)
            req.add_header("X-RapidAPI-Host", RAPIDAPI_UDEMY_HOST)
            with urlopen(req, timeout=10) as resp:
                data = resp.read()
            import json
            out = json.loads(data.decode("utf-8"))
            courses = []
            for c in (out.get("results") or out if isinstance(out, list) else [])[:limit]:
                if isinstance(c, dict):
                    courses.append({
                        "title": c.get("title") or c.get("headline") or "Course",
                        "url": c.get("url") or c.get("link") or "",
                        "source": "Udemy",
                        "price": c.get("price") or "Free/Paid",
                    })
                else:
                    continue
            if courses:
                return courses
        except Exception:
            pass

    # Curated fallback by skill (trending topics) with skill highlights
    skill_lower = [s.lower() for s in skills]
    curated = []
    skill_courses = {
        "python": [("Python for Everybody", "https://www.coursera.org/specializations/python"), ("Automate the Boring Stuff", "https://automateboringstuff.com")],
        "java": [("Java Programming", "https://www.coursera.org/specializations/java-object-oriented"), ("Spring Framework", "https://spring.io/guides")],
        "javascript": [("JavaScript - The Complete Guide", "https://www.udemy.com/topic/javascript/"), ("freeCodeCamp", "https://www.freecodecamp.org")],
        "sql": [("SQL for Data Science", "https://www.coursera.org/learn/sql-for-data-science"), ("SQLZoo", "https://sqlzoo.net")],
        "aws": [("AWS Fundamentals", "https://www.coursera.org/specializations/aws-fundamentals"), ("AWS Training", "https://aws.amazon.com/training/")],
        "machine learning": [("Machine Learning", "https://www.coursera.org/learn/machine-learning"), ("Fast.ai", "https://www.fast.ai")],
        "react": [("React - The Complete Guide", "https://www.udemy.com/topic/react/"), ("React docs", "https://react.dev")],
        "data analysis": [("Data Analysis with Python", "https://www.coursera.org/learn/data-analysis-with-python"), ("Kaggle Learn", "https://www.kaggle.com/learn")],
        "project management": [("Google Project Management", "https://www.coursera.org/professional-certificates/google-project-management"), ("PMI", "https://www.pmi.org")],
        "agile": [("Agile and Scrum", "https://www.coursera.org/learn/agile-development"), ("Scrum.org", "https://www.scrum.org")],
    }
    skill_highlights_map = get_skill_highlights_map()
    for s in skill_lower:
        highlights = skill_highlights_map.get(s, ["Relevant for your career growth.", "Build projects to reinforce learning."])
        for title, url in skill_courses.get(s, []) + [("Career skills", "https://www.linkedin.com/learning/")]:
            curated.append({
                "title": title,
                "url": url,
                "source": "Curated",
                "price": "Free/Paid",
                "skill": s,
                "highlights": highlights,
            })
            if len(curated) >= limit:
                break
        if len(curated) >= limit:
            break
    if not curated:
        curated = [
            {"title": "Programming Foundations", "url": "https://www.coursera.org", "source": "Coursera", "price": "Free/Paid", "skill": "programming", "highlights": ["Foundational for tech roles.", "Practice with small projects."]},
            {"title": "LinkedIn Learning", "url": "https://www.linkedin.com/learning/", "source": "LinkedIn", "price": "Subscription", "skill": "career", "highlights": ["Wide range of professional skills.", "Certificates to showcase on profile."]},
        ]
    return curated[:limit]


def get_skill_highlights_map():
    """Return dict skill -> list of 2-3 highlighted points about the skill."""
    return {
        "python": ["In-demand for data science, automation, and backend development.", "Strong foundation for machine learning and scripting.", "Widely used in industry; great for building a portfolio."],
        "java": ["Core language for enterprise and Android development.", "Object-oriented skills transfer to other languages.", "Large ecosystem: Spring, Maven, and many job openings."],
        "javascript": ["Essential for front-end and full-stack web development.", "Node.js enables server-side and tooling; one language end-to-end.", "React, Vue, and Angular rely on strong JS fundamentals."],
        "sql": ["Required for data roles: analysts, engineers, and scientists.", "Querying and reporting skills are valued in every industry.", "Combine with Python or R for powerful analytics."],
        "aws": ["Cloud skills are highly sought after; AWS leads the market.", "Certifications (e.g. Solutions Architect) boost resume.", "Hands-on practice with free tier builds real experience."],
        "machine learning": ["ML/AI roles are among the fastest-growing in tech.", "Python + statistics + ML frameworks form a strong base.", "Projects and Kaggle competitions demonstrate capability."],
        "react": ["React is a leading front-end library; many jobs list it.", "Component-based thinking helps in UI and system design.", "Works with TypeScript and modern tooling (Vite, etc.)."],
        "data analysis": ["Data-driven decisions drive business; analysts are key.", "Excel, SQL, and visualization tools are the core toolkit.", "Storytelling with data improves communication impact."],
        "project management": ["PM skills apply across industries and roles.", "Agile/Scrum familiarity is expected in tech teams.", "Certifications (PMP, CAPM, etc.) add credibility."],
        "agile": ["Agile and Scrum are standard in software teams.", "Understanding ceremonies and artifacts improves collaboration.", "Product ownership and backlog management are transferable skills."],
        "programming": ["Coding opens roles in software, data, and automation.", "Start with one language; concepts transfer to others.", "Build small projects to practice and showcase skills."],
        "career": ["Continuous learning keeps your profile competitive.", "Mix courses with hands-on practice and networking.", "Share certificates and projects on LinkedIn."],
    }


# Per-skill curated resources (name, url, type) for hiring prediction suggestions
SKILL_RESOURCES = {
    "python": [
        {"name": "Coursera · Python for Everybody", "url": "https://www.coursera.org/specializations/python", "type": "Course"},
        {"name": "Automate the Boring Stuff", "url": "https://automateboringstuff.com", "type": "Book/Free"},
        {"name": "Real Python", "url": "https://realpython.com", "type": "Tutorials"},
    ],
    "java": [
        {"name": "Coursera · Java Programming", "url": "https://www.coursera.org/specializations/java-object-oriented", "type": "Course"},
        {"name": "Spring Framework Guides", "url": "https://spring.io/guides", "type": "Docs"},
    ],
    "javascript": [
        {"name": "freeCodeCamp", "url": "https://www.freecodecamp.org", "type": "Free"},
        {"name": "MDN Web Docs", "url": "https://developer.mozilla.org/en-US/docs/Web/JavaScript", "type": "Docs"},
    ],
    "sql": [
        {"name": "SQL for Data Science", "url": "https://www.coursera.org/learn/sql-for-data-science", "type": "Course"},
        {"name": "SQLZoo", "url": "https://sqlzoo.net", "type": "Practice"},
    ],
    "aws": [
        {"name": "AWS Training", "url": "https://aws.amazon.com/training/", "type": "Official"},
        {"name": "Coursera · AWS Fundamentals", "url": "https://www.coursera.org/specializations/aws-fundamentals", "type": "Course"},
    ],
    "machine learning": [
        {"name": "Coursera · Machine Learning", "url": "https://www.coursera.org/learn/machine-learning", "type": "Course"},
        {"name": "Fast.ai", "url": "https://www.fast.ai", "type": "Free"},
    ],
    "react": [
        {"name": "React Official Docs", "url": "https://react.dev", "type": "Docs"},
        {"name": "Udemy · React", "url": "https://www.udemy.com/topic/react/", "type": "Course"},
    ],
    "data analysis": [
        {"name": "Data Analysis with Python", "url": "https://www.coursera.org/learn/data-analysis-with-python", "type": "Course"},
        {"name": "Kaggle Learn", "url": "https://www.kaggle.com/learn", "type": "Free"},
    ],
    "project management": [
        {"name": "Google Project Management", "url": "https://www.coursera.org/professional-certificates/google-project-management", "type": "Course"},
        {"name": "PMI", "url": "https://www.pmi.org", "type": "Certification"},
    ],
    "agile": [
        {"name": "Agile and Scrum", "url": "https://www.coursera.org/learn/agile-development", "type": "Course"},
        {"name": "Scrum.org", "url": "https://www.scrum.org", "type": "Certification"},
    ],
    "git": [
        {"name": "Git Handbook", "url": "https://guides.github.com/introduction/git-handbook/", "type": "Docs"},
        {"name": "Learn Git Branching", "url": "https://learngitbranching.js.org", "type": "Interactive"},
    ],
    "docker": [
        {"name": "Docker Get Started", "url": "https://docs.docker.com/get-started/", "type": "Docs"},
        {"name": "Coursera · Containers", "url": "https://www.coursera.org/learn/containers-docker-kubernetes", "type": "Course"},
    ],
    "communication": [
        {"name": "LinkedIn Learning · Communication", "url": "https://www.linkedin.com/learning/topics/communication", "type": "Course"},
        {"name": "Coursera · Work Smarter", "url": "https://www.coursera.org/learn/work-smarter-not-harder", "type": "Course"},
    ],
    "problem solving": [
        {"name": "LeetCode", "url": "https://leetcode.com", "type": "Practice"},
        {"name": "HackerRank", "url": "https://www.hackerrank.com", "type": "Practice"},
    ],
    "leadership": [
        {"name": "LinkedIn Learning · Leadership", "url": "https://www.linkedin.com/learning/topics/leadership", "type": "Course"},
        {"name": "Coursera · Inspiring Leadership", "url": "https://www.coursera.org/learn/leadership", "type": "Course"},
    ],
    "excel": [
        {"name": "Coursera · Excel Skills", "url": "https://www.coursera.org/specializations/excel", "type": "Course"},
        {"name": "Microsoft Learn", "url": "https://learn.microsoft.com/en-us/training/", "type": "Free"},
    ],
    "relevant certifications": [
        {"name": "Coursera Professional Certs", "url": "https://www.coursera.org/professional-certificates", "type": "Certification"},
        {"name": "LinkedIn Learning", "url": "https://www.linkedin.com/learning/", "type": "Course"},
    ],
    "portfolio projects": [
        {"name": "GitHub", "url": "https://github.com", "type": "Build"},
        {"name": "freeCodeCamp Projects", "url": "https://www.freecodecamp.org", "type": "Projects"},
    ],
}


def get_resources_for_skill(skill):
    """Return list of {name, url, type} for a single skill (for hiring prediction suggestions)."""
    if not skill:
        return []
    key = skill.lower().strip()
    if key in SKILL_RESOURCES:
        return list(SKILL_RESOURCES[key])
    for k, resources in SKILL_RESOURCES.items():
        if k in key or key in k:
            return list(resources)
    return [
        {"name": "LinkedIn Learning", "url": "https://www.linkedin.com/learning/", "type": "Course"},
        {"name": "Coursera", "url": "https://www.coursera.org", "type": "Course"},
    ]


def get_resources_for_suggestions(suggestions):
    """Return list of {skill, resources} for each suggested skill."""
    return [{"skill": s, "resources": get_resources_for_skill(s)} for s in (suggestions or [])]


def get_external_resources_for_skills(skills, location=None):
    """
    Return external resource links: job search (LinkedIn, Indeed, Glassdoor) and learning.
    """
    location = location or DEFAULT_JOB_LOCATION
    keywords = "+".join(urllib.parse.quote_plus(s) for s in (skills or ["jobs"])[:3])
    loc_enc = urllib.parse.quote_plus(location) if location else ""

    resources = [
        {"name": "LinkedIn Jobs", "url": LINKEDIN_JOBS_BASE.format(keywords=keywords, location=loc_enc), "type": "jobs"},
        {"name": "Indeed", "url": INDEED_JOBS_BASE.format(keywords=keywords, location=loc_enc), "type": "jobs"},
        {"name": "Glassdoor", "url": GLASSDOOR_JOBS_BASE.format(keywords=keywords), "type": "jobs"},
        {"name": "LinkedIn Learning", "url": "https://www.linkedin.com/learning/", "type": "learning"},
        {"name": "Coursera", "url": "https://www.coursera.org", "type": "learning"},
        {"name": "edX", "url": "https://www.edx.org", "type": "learning"},
    ]
    return resources
