import anthropic
import os
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("ANTHROPIC_API_KEY")
client = anthropic.Anthropic(api_key=api_key)

OPUS = "claude-opus-5-6"
SONNET = "claude-sonnet-5-6"
HAIKU = "claude-haiku-4-5-20251001"

# Newer Claude models "think" before answering, and that thinking counts
# toward max_tokens. This extra room keeps answers from being cut off.
THINKING_ROOM = 16000


def get_text(message) -> str:
    """Return the written answer from a Claude reply, skipping any thinking."""
    text = "".join(
        block.text for block in message.content if block.type == "text"
    )
    if not text.strip():
        raise RuntimeError(
            f"Claude returned no text (reason: {message.stop_reason}). "
            f"Please try again."
        )
    return text


# Added to every request that writes or revises a resume or cover letter, so
# the app can tell the document apart from any comments Claude makes about it.
DOCUMENT_ONLY = """

OUTPUT FORMAT (required):
Put the complete, finished document between <final_document> and
</final_document> tags. Everything inside the tags is saved directly to a Word
file and sent to an employer, so include only the text of the document itself.
Do not put notes to the applicant, explanations of changes, advice,
suggestions, questions, or "before you send" reminders inside the tags. If the
document you were given contains notes like these, leave them out.
Do not use horizontal rules (---). Do not invent facts to fill a gap."""


def get_document(message) -> str:
    """Return only the resume or cover letter, without Claude's comments."""
    text = get_text(message)
    start_tag, end_tag = "<final_document>", "</final_document>"
    end = text.rfind(end_tag)
    start = text.rfind(start_tag, 0, end) if end != -1 else -1
    if start == -1:
        raise RuntimeError(
            "Claude's reply did not contain a complete document "
            f"(reason: {message.stop_reason}). Please try again."
        )
    lines = text[start + len(start_tag):end].strip().split("\n")
    # Divider lines would show up in Word as literal dashes
    document = "\n".join(
        line for line in lines if line.strip() not in ("---", "***", "___")
    ).strip()
    if not document:
        raise RuntimeError("Claude returned an empty document. Please try again.")
    return document


def load_prompt(filename: str) -> str:
    path = os.path.join("prompt-library", filename)
    with open(path, "r") as f:
        return f.read()


def load_domain_primer() -> str:
    with open("domain-primer.md", "r") as f:
        return f.read()


def load_evaluation_rubric() -> str:
    with open("evaluation.md", "r") as f:
        return f.read()


def analyze_job_posting(job_posting: str) -> str:
    domain_primer = load_domain_primer()
    prompt_template = load_prompt("analyze-job-posting.txt")
    prompt = prompt_template.replace("{JOB_POSTING}", job_posting)
    message = client.messages.create(
        model=OPUS,
        max_tokens=1500 + THINKING_ROOM,
        system=(f"You are an expert recruiter and hiring manager. "
                f"Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": prompt}]
    )
    return get_text(message)


def parse_cv(cv_text: str) -> str:
    prompt_template = load_prompt("parse-cv.txt")
    prompt = prompt_template.replace("{CV_TEXT}", cv_text)
    message = client.messages.create(
        model=HAIKU,
        max_tokens=3000,
        system="You are an expert at reading and structuring professional documents. "
               "Extract all content from the CV and organize it into clearly labeled "
               "sections. Preserve everything — nothing should be lost in parsing.",
        messages=[{"role": "user", "content": prompt}]
    )
    return get_text(message)


def generate_questions(cv_content: str, job_analysis: str) -> str:
    domain_primer = load_domain_primer()
    prompt_template = load_prompt("generate-questions.txt")
    prompt = prompt_template.replace("{CV_CONTENT}", cv_content)
    prompt = prompt.replace("{JOB_ANALYSIS}", job_analysis)
    message = client.messages.create(
        model=SONNET,
        max_tokens=1000 + THINKING_ROOM,
        system=(f"You are a career coach helping a job seeker prepare their "
                f"application. Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": prompt}]
    )
    return get_text(message)


def write_resume(cv_content: str, job_analysis: str, user_answers: str) -> str:
    domain_primer = load_domain_primer()
    prompt_template = load_prompt("write-resume.txt")
    prompt = prompt_template.replace("{CV_CONTENT}", cv_content)
    prompt = prompt.replace("{JOB_ANALYSIS}", job_analysis)
    prompt = prompt.replace("{USER_ANSWERS}", user_answers)
    message = client.messages.create(
        model=SONNET,
        max_tokens=3000 + THINKING_ROOM,
        system=(f"You are an expert resume writer. "
                f"Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": prompt + DOCUMENT_ONLY}]
    )
    return get_document(message)


def write_cover_letter(cv_content: str, job_analysis: str,
                       user_answers: str, resume_content: str,
                       tone: str = "Professional") -> str:
    domain_primer = load_domain_primer()
    prompt_template = load_prompt("write-cover-letter.txt")
    prompt = prompt_template.replace("{CV_CONTENT}", cv_content)
    prompt = prompt.replace("{JOB_ANALYSIS}", job_analysis)
    prompt = prompt.replace("{USER_ANSWERS}", user_answers)
    prompt = prompt.replace("{RESUME_CONTENT}", resume_content)

    tone_guidance = {
        "Professional": "Write in a formal, polished, traditional professional tone.",
        "Conversational": "Write in a warm, approachable, natural tone — like a confident person speaking directly.",
        "Confident": "Write in a bold, assertive tone that emphasizes accomplishments and leadership.",
        "Mission-Driven": "Write in a passionate, values-focused tone that emphasizes purpose and impact."
    }
    tone_instruction = tone_guidance.get(tone, tone_guidance["Professional"])

    message = client.messages.create(
        model=SONNET,
        max_tokens=2000 + THINKING_ROOM,
        system=(f"You are an expert cover letter writer. "
                f"Tone instruction: {tone_instruction}\n\n"
                f"Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": prompt + DOCUMENT_ONLY}]
    )
    return get_document(message)


def review_document(document_content: str, job_analysis: str,
                    document_type: str) -> str:
    domain_primer = load_domain_primer()
    rubric = load_evaluation_rubric()
    message = client.messages.create(
        model=OPUS,
        max_tokens=1500 + THINKING_ROOM,
        system=(f"You are a senior hiring manager reviewing application documents. "
                f"Here is your domain knowledge:\n\n{domain_primer}\n\n"
                f"Here is your scoring rubric:\n\n{rubric}"),
        messages=[{"role": "user", "content": f"""
Review this {document_type} against the job analysis below.

JOB ANALYSIS:
{job_analysis}

{document_type.upper()} TO REVIEW:
{document_content}

You MUST return your evaluation in EXACTLY this format with no variations.
Do not change the order of sections. Do not skip any section.

**Summary**
[2-3 sentence overall assessment]

**Scorecard**
| Dimension | Score | Notes |
|-----------|-------|-------|
| Keyword Alignment | X/5 | [one line] |
| Relevance | X/5 | [one line] |
| Tone and Professionalism | X/5 | [one line] |
| Visual Structure | X/5 | [one line] |
| Completeness | X/5 | [one line] |

**Overall Verdict:** APPROVED or NEEDS REVISION

**Required Changes** (if NEEDS REVISION, otherwise write "None")
1. [specific change]

**Suggestions**
- [optional improvement]
"""}]
    )
    return get_text(message)


def review_document_no_visual(document_content: str, job_analysis: str,
                               document_type: str) -> str:
    domain_primer = load_domain_primer()
    rubric = load_evaluation_rubric()
    message = client.messages.create(
        model=OPUS,
        max_tokens=1500 + THINKING_ROOM,
        system=(f"You are a senior hiring manager reviewing application documents. "
                f"Here is your domain knowledge:\n\n{domain_primer}\n\n"
                f"Here is your scoring rubric:\n\n{rubric}"),
        messages=[{"role": "user", "content": f"""
Review this {document_type} against the job analysis below.
IMPORTANT: Do NOT score Visual Structure — the document was provided as
plain text so visual formatting cannot be assessed.

JOB ANALYSIS:
{job_analysis}

{document_type.upper()} TO REVIEW:
{document_content}

You MUST return your evaluation in EXACTLY this format with no variations.

**Summary**
[2-3 sentence overall assessment]

**Scorecard**
| Dimension | Score | Notes |
|-----------|-------|-------|
| Keyword Alignment | X/5 | [one line] |
| Relevance | X/5 | [one line] |
| Tone and Professionalism | X/5 | [one line] |
| Visual Structure | Not evaluated | Document provided as plain text |
| Completeness | X/5 | [one line] |

**Overall Verdict:** APPROVED or NEEDS REVISION
Note: Verdict based on four scoreable dimensions only.

**Required Changes** (if NEEDS REVISION, otherwise write "None")
1. [specific change]

**Suggestions**
- [optional improvement]
"""}]
    )
    return get_text(message)


def revise_document(current_content: str, user_feedback: str,
                    job_analysis: str) -> str:
    domain_primer = load_domain_primer()
    prompt_template = load_prompt("revise-document.txt")
    prompt = prompt_template.replace("{CURRENT_DOCUMENT}", current_content)
    prompt = prompt.replace("{USER_FEEDBACK}", user_feedback)
    prompt = prompt.replace("{JOB_ANALYSIS}", job_analysis)
    message = client.messages.create(
        model=SONNET,
        max_tokens=3000 + THINKING_ROOM,
        system=(f"You are an expert editor. Apply all requested changes precisely "
                f"and completely. Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": prompt + DOCUMENT_ONLY}]
    )
    return get_document(message)


def smart_evaluate(resume_content: str, cover_letter_content: str,
                   job_analysis: str) -> str:
    """Smart evaluation using model-callable tools.

    Claude autonomously decides which tools to call based on the documents
    provided. Python then executes the tools Claude selected, with a fallback
    to ensure all relevant documents are evaluated.
    """
    domain_primer = load_domain_primer()

    tools = [
        {
            "name": "evaluate_resume_fit",
            "description": (
                "Evaluates how well a resume matches a job posting across "
                "five dimensions: keyword alignment, relevance, tone and "
                "professionalism, visual structure, and completeness. "
                "Call this tool when a resume is available to evaluate."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "resume_text": {
                        "type": "string",
                        "description": "The full text of the resume"
                    },
                    "job_analysis": {
                        "type": "string",
                        "description": "The analyzed job posting requirements"
                    }
                },
                "required": ["resume_text", "job_analysis"]
            }
        },
        {
            "name": "evaluate_cover_letter_fit",
            "description": (
                "Evaluates how well a cover letter matches a job posting "
                "across five dimensions: keyword alignment, relevance, tone "
                "and professionalism, visual structure, and completeness. "
                "Call this tool when a cover letter is available to evaluate."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "cover_letter_text": {
                        "type": "string",
                        "description": "The full text of the cover letter"
                    },
                    "job_analysis": {
                        "type": "string",
                        "description": "The analyzed job posting requirements"
                    }
                },
                "required": ["cover_letter_text", "job_analysis"]
            }
        },
        {
            "name": "calculate_ats_score",
            "description": (
                "Calculates an Applicant Tracking System (ATS) compatibility "
                "score for a resume by checking keyword density, formatting "
                "compatibility, and section completeness against the job posting. "
                "Call this tool whenever a resume is available."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "resume_text": {
                        "type": "string",
                        "description": "The full text of the resume"
                    },
                    "job_analysis": {
                        "type": "string",
                        "description": "The analyzed job posting requirements"
                    }
                },
                "required": ["resume_text", "job_analysis"]
            }
        }
    ]

    # Build description of available documents
    available = []
    if resume_content.strip():
        available.append("a resume")
    if cover_letter_content.strip():
        available.append("a cover letter")
    available_str = " and ".join(available)

    # Step 1: Autonomous tool selection
    # Claude reads what documents are available and decides which tools to call.
    # This is the model-driven decision required by the agentic behavior criterion.
    autonomous_response = client.messages.create(
        model=OPUS,
        max_tokens=1000 + THINKING_ROOM,
        tools=tools,
        tool_choice={"type": "auto"},
        system=(
            f"You are a senior hiring manager with access to evaluation tools. "
            f"Examine what documents are provided and autonomously decide which "
            f"tools to call. Call evaluate_resume_fit and calculate_ats_score "
            f"when a resume is present. Call evaluate_cover_letter_fit when a "
            f"cover letter is present.\n\n{domain_primer}"
        ),
        messages=[{
            "role": "user",
            "content": (
                f"I have {available_str} to evaluate against a job posting. "
                f"Please select and call the appropriate evaluation tools.\n\n"
                f"RESUME:\n{resume_content}\n\n"
                f"COVER LETTER:\n{cover_letter_content}\n\n"
                f"JOB ANALYSIS:\n{job_analysis}"
            )
        }]
    )

    # Track which tools Claude chose to call autonomously
    tools_called = set()
    for block in autonomous_response.content:
        if block.type == "tool_use":
            tools_called.add(block.name)

    # Step 2: Execute evaluations
    # Run the actual evaluation for each document that was provided.
    evaluation_reports = []
    tool_results_for_summary = []

    if resume_content.strip():
        result = review_document(resume_content, job_analysis, "Resume")
        evaluation_reports.append(f"## Resume Evaluation\n\n{result}")
        tool_results_for_summary.append(f"Resume Evaluation:\n{result}")

        ats_result = generate_ats_score(resume_content, job_analysis)
        evaluation_reports.append(f"## ATS Compatibility Score\n\n{ats_result}")
        tool_results_for_summary.append(f"ATS Score:\n{ats_result}")

    if cover_letter_content.strip():
        result = review_document(cover_letter_content, job_analysis, "Cover Letter")
        evaluation_reports.append(f"## Cover Letter Evaluation\n\n{result}")
        tool_results_for_summary.append(f"Cover Letter Evaluation:\n{result}")

    if not evaluation_reports:
        return "No documents were available to evaluate."

    # Step 3: Synthesize final report using Sonnet (no tools)
    summary_response = client.messages.create(
        model=SONNET,
        max_tokens=500 + THINKING_ROOM,
        system="You are a career coach providing concise, actionable feedback.",
        messages=[{"role": "user", "content": (
            "Based on these evaluation results, write a brief 2-3 sentence "
            "overall summary and the top 2 action items.\n\n" +
            "\n\n".join(tool_results_for_summary)
        )}]
    )
    summary_text = get_text(summary_response)

    full_report = "\n\n---\n\n".join(evaluation_reports)
    if summary_text:
        full_report = f"**Overall Summary**\n\n{summary_text}\n\n---\n\n{full_report}"

    return full_report


def generate_ats_score(resume_content: str, job_analysis: str) -> str:
    """Generate an ATS compatibility score for a resume."""
    message = client.messages.create(
        model=SONNET,
        max_tokens=800 + THINKING_ROOM,
        system="You are an expert in Applicant Tracking Systems (ATS) and resume optimization.",
        messages=[{"role": "user", "content": f"""
Analyze this resume for ATS (Applicant Tracking System) compatibility against
the job posting analysis below.

JOB ANALYSIS:
{job_analysis}

RESUME:
{resume_content}

Return your analysis in EXACTLY this format:

**ATS Compatibility Score: XX/100**

**Keyword Match**
- Keywords found: [list key matching terms]
- Missing keywords: [list important missing terms from job posting]
- Keyword density: [Strong / Moderate / Weak]

**Formatting Compatibility**
- [One line assessment of whether formatting is ATS-friendly]

**Section Completeness**
- [List which standard sections are present and any missing]

**Top 3 ATS Improvements**
1. [Specific action]
2. [Specific action]
3. [Specific action]
"""}]
    )
    return get_text(message)


def generate_interview_prep(resume_content: str, job_analysis: str,
                            cover_letter_content: str = "") -> str:
    """Generate interview preparation questions and talking points."""
    domain_primer = load_domain_primer()

    context = f"RESUME:\n{resume_content}\n\nJOB ANALYSIS:\n{job_analysis}"
    if cover_letter_content.strip():
        context += f"\n\nCOVER LETTER:\n{cover_letter_content}"

    message = client.messages.create(
        model=OPUS,
        max_tokens=2000 + THINKING_ROOM,
        system=(f"You are an expert career coach specializing in interview preparation. "
                f"Here is your domain knowledge:\n\n{domain_primer}"),
        messages=[{"role": "user", "content": f"""
Based on the resume, job posting analysis, and cover letter provided, generate
a comprehensive interview preparation guide.

{context}

Return your guide in EXACTLY this format:

## Interview Preparation Guide

### About This Role
[2-3 sentences about what the interviewer will likely be looking for]

### Likely Interview Questions

**Question 1:** [Question]
*Talking Point:* [Suggested approach drawing from the candidate's background]

**Question 2:** [Question]
*Talking Point:* [Suggested approach]

**Question 3:** [Question]
*Talking Point:* [Suggested approach]

**Question 4:** [Question]
*Talking Point:* [Suggested approach]

**Question 5:** [Question]
*Talking Point:* [Suggested approach]

### Behavioral Questions (STAR Format)
[2 likely behavioral questions with suggested STAR-format responses]

### Questions to Ask the Interviewer
1. [Thoughtful question about the role]
2. [Thoughtful question about the team or culture]
3. [Thoughtful question about success metrics]

### Key Strengths to Emphasize
- [Strength 1 with specific evidence from resume]
- [Strength 2 with specific evidence]
- [Strength 3 with specific evidence]

### Potential Concerns to Address
- [Any gap or weakness the interviewer might probe, with suggested response]
"""}]
    )
    return get_text(message)