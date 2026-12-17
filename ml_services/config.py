# ML services config: model names and API (CPU-only, run from project directory)

# Sentence embedding for job-resume matching (sentence-transformers)
# all-MiniLM-L6-v2: better quality; paraphrase-MiniLM-L3-v2: faster/smaller
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# NER for resume entity extraction (Hugging Face)
NER_MODEL = "dslim/bert-base-NER"

# Career insights: course API (RapidAPI Udemy or similar)
# Set in env: RAPIDAPI_KEY and optionally RAPIDAPI_UDEMY_HOST
RAPIDAPI_UDEMY_HOST = "udemy-api.p.rapidapi.com"
RAPIDAPI_COURSES_URL = "https://udemy-api.p.rapidapi.com/courses"

# External job search base URLs (option C: links only)
LINKEDIN_JOBS_BASE = "https://www.linkedin.com/jobs/search/?keywords={keywords}&location={location}"
INDEED_JOBS_BASE = "https://www.indeed.com/jobs?q={keywords}&l={location}"
GLASSDOOR_JOBS_BASE = "https://www.glassdoor.com/Job/jobs.htm?sc.keyword={keywords}"

# Default location for external links
DEFAULT_JOB_LOCATION = ""
