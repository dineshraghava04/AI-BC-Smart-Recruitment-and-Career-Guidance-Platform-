# Skill-based MCQ tests for mock interview. Each question: { "q": str, "options": [str], "correct": int }
from __future__ import absolute_import

MCQ_BY_SKILL = {
    "python": [
        {"q": "What is the output of: print(type([]))?", "options": ["<class 'list'>", "<class 'array'>", "<class 'tuple'>", "None"], "correct": 0},
        {"q": "Which keyword is used to define a function in Python?", "options": ["func", "def", "function", "define"], "correct": 1},
        {"q": "What does the 'with' statement do?", "options": ["Loops", "Context manager / resource handling", "Imports", "Exception only"], "correct": 1},
        {"q": "What is the correct way to create a virtual environment?", "options": ["venv", "python -m venv myenv", "virtualenv only", "pip venv"], "correct": 1},
        {"q": "What does list.append(x) do?", "options": ["Adds x at index 0", "Adds x at the end", "Replaces last element", "Adds x at middle"], "correct": 1},
    ],
    "javascript": [
        {"q": "What is the result of: typeof null?", "options": ["'null'", "'object'", "'undefined'", "null"], "correct": 1},
        {"q": "Which is used to declare a block-scoped variable?", "options": ["var", "let", "int", "variable"], "correct": 1},
        {"q": "What does === compare?", "options": ["Value only", "Value and type", "Reference only", "Type only"], "correct": 1},
        {"q": "What is a Promise used for?", "options": ["Synchronous code", "Asynchronous operations", "Loops", "Imports"], "correct": 1},
        {"q": "What does array.map() return?", "options": ["Same array", "New array with transformed elements", "Single value", "undefined"], "correct": 1},
    ],
    "sql": [
        {"q": "Which clause filters rows before grouping?", "options": ["HAVING", "WHERE", "GROUP BY", "ORDER BY"], "correct": 1},
        {"q": "What does JOIN do?", "options": ["Sorts tables", "Combines rows from two or more tables", "Deletes duplicates", "Creates index"], "correct": 1},
        {"q": "Which is used to get unique values?", "options": ["UNIQUE", "DISTINCT", "ONLY", "SINGLE"], "correct": 1},
        {"q": "What does COUNT(*) return?", "options": ["Sum of column", "Number of rows", "First row", "Last row"], "correct": 1},
        {"q": "What is a primary key?", "options": ["Any column", "Unique identifier for each row", "Foreign key", "Index only"], "correct": 1},
    ],
    "communication": [
        {"q": "In a conflict, the best first step is usually to:", "options": ["Ignore it", "Listen and clarify", "Escalate immediately", "Send an email only"], "correct": 1},
        {"q": "When giving feedback, it's best to:", "options": ["Be vague", "Be specific and constructive", "Only praise", "Only criticize"], "correct": 1},
        {"q": "Active listening includes:", "options": ["Interrupting often", "Summarizing and asking questions", "Silence only", "Taking over the conversation"], "correct": 1},
        {"q": "In a team meeting, you should:", "options": ["Speak only when asked", "Contribute and respect others' turns", "Dominate the discussion", "Stay silent"], "correct": 1},
        {"q": "Stakeholder communication is most effective when:", "options": ["Technical only", "Tailored to their level and needs", "Lengthy", "Rare"], "correct": 1},
    ],
    "problem_solving": [
        {"q": "When facing a complex problem, a good approach is to:", "options": ["Solve everything at once", "Break it into smaller sub-problems", "Avoid the problem", "Guess the answer"], "correct": 1},
        {"q": "What does 'time complexity' describe?", "options": ["Code length", "How runtime grows with input size", "Memory only", "Number of bugs"], "correct": 1},
        {"q": "A good first step in debugging is often:", "options": ["Change code randomly", "Reproduce and isolate the issue", "Restart the server only", "Ignore the bug"], "correct": 1},
        {"q": "Pseudocode is useful for:", "options": ["Final implementation", "Planning logic before coding", "Replacing documentation", "Nothing"], "correct": 1},
        {"q": "When optimizing, you should:", "options": ["Optimize everything", "Measure first, then optimize bottlenecks", "Never optimize", "Only change algorithms"], "correct": 1},
    ],
    "aws": [
        {"q": "What does S3 stand for?", "options": ["Simple Storage Service", "Secure Storage System", "Server Storage Service", "Static Storage Service"], "correct": 0},
        {"q": "Which service is used for virtual servers?", "options": ["S3", "EC2", "Lambda", "RDS only"], "correct": 1},
        {"q": "What is AWS Lambda used for?", "options": ["Long-running batch jobs only", "Serverless, event-driven functions", "Storage only", "Networking only"], "correct": 1},
        {"q": "Which service provides managed relational databases?", "options": ["DynamoDB only", "RDS", "S3", "EC2"], "correct": 1},
        {"q": "What does IAM manage?", "options": ["Billing only", "Access and permissions", "Regions only", "Support only"], "correct": 1},
    ],
}


def get_skills_list():
    """Return list of {id, name, count} for each skill test."""
    names = {
        "python": "Python",
        "javascript": "JavaScript",
        "sql": "SQL",
        "communication": "Communication",
        "problem_solving": "Problem Solving",
        "aws": "AWS",
    }
    return [
        {"id": k, "name": names.get(k, k.replace("_", " ").title()), "count": len(v)}
        for k, v in MCQ_BY_SKILL.items()
    ]


def get_questions_for_skill(skill_id):
    """Return list of questions for skill. Each has q, options, correct (0-based index)."""
    return list(MCQ_BY_SKILL.get(skill_id.lower(), []))


def get_skill_name(skill_id):
    """Display name for skill."""
    names = {
        "python": "Python",
        "javascript": "JavaScript",
        "sql": "SQL",
        "communication": "Communication",
        "problem_solving": "Problem Solving",
        "aws": "AWS",
    }
    return names.get(skill_id.lower(), skill_id.replace("_", " ").title())


def score_answers(skill_id, answers):
    """
    answers: list of int (selected option index per question, -1 if skipped).
    Returns (correct_count, total, percentage).
    """
    questions = get_questions_for_skill(skill_id)
    if not questions:
        return 0, 0, 0
    total = len(questions)
    correct = 0
    for i, q in enumerate(questions):
        if i < len(answers) and 0 <= answers[i] == q["correct"]:
            correct += 1
    pct = round((correct / total) * 100) if total else 0
    return correct, total, pct


def get_wrong_answers_detail(skill_id, answers):
    """
    Returns list of dicts for wrong answers: {question, options, user_choice_index, correct_index, user_text, correct_text}.
    """
    questions = get_questions_for_skill(skill_id)
    wrong = []
    for i, q in enumerate(questions):
        user_idx = answers[i] if i < len(answers) else -1
        correct_idx = q["correct"]
        if user_idx != correct_idx and 0 <= correct_idx < len(q.get("options", [])):
            options = q.get("options", [])
            wrong.append({
                "question": q.get("q", ""),
                "options": options,
                "user_choice_index": user_idx,
                "correct_index": correct_idx,
                "user_text": options[user_idx] if 0 <= user_idx < len(options) else "(skipped)",
                "correct_text": options[correct_idx],
            })
    return wrong


def get_feedback_for_score(percentage):
    """Return {title, message, tone} based on score percentage."""
    if percentage >= 90:
        return {
            "title": "Excellent",
            "message": "You have a strong grasp of this topic. Keep it up and consider helping others or taking advanced material.",
            "tone": "success",
        }
    if percentage >= 80:
        return {
            "title": "Very Good",
            "message": "You're well prepared. Review any missed questions and you'll be in great shape for interviews.",
            "tone": "success",
        }
    if percentage >= 70:
        return {
            "title": "Good",
            "message": "Solid performance. Focus on the areas you missed and practice a bit more to boost confidence.",
            "tone": "info",
        }
    if percentage >= 60:
        return {
            "title": "Fair",
            "message": "You're on the right track. We recommend revisiting the study material and retaking the test.",
            "tone": "warning",
        }
    return {
        "title": "Needs Improvement",
        "message": "Spend more time on this skill. Use the recommended resources on Career Insights and try again.",
        "tone": "warning",
    }
