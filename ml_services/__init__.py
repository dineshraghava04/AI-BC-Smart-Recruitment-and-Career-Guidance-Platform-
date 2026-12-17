# ML services: resume extraction, job matching, career insights (Hugging Face + sentence-transformers, CPU)
from __future__ import absolute_import

from ml_services.resume_extractor import (
    extract_resume_details,
    resume_to_match_text,
    encode_resume_for_blockchain,
    decode_resume_from_blockchain,
)
from ml_services.job_matcher import match_jobs, match_jobs_from_raw_resume_text
from ml_services.career_insights import get_courses_for_skills, get_external_resources_for_skills

__all__ = [
    "extract_resume_details",
    "resume_to_match_text",
    "encode_resume_for_blockchain",
    "decode_resume_from_blockchain",
    "match_jobs",
    "match_jobs_from_raw_resume_text",
    "get_courses_for_skills",
    "get_external_resources_for_skills",
]
