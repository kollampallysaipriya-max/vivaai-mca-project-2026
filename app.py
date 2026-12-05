import os
import re
import tempfile
from pathlib import Path

import pdfplumber
import pytesseract
from pdf2image import convert_from_path
from flask import Flask, render_template, request, send_file, flash, redirect, url_for
from werkzeug.utils import secure_filename
from google import genai

APP_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = APP_DIR / "uploads"
RESULT_DIR = APP_DIR / "results"
UPLOAD_DIR.mkdir(exist_ok=True)
RESULT_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB

ALLOWED_EXTENSIONS = {"pdf"}
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_CHARS = 45000

def get_client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("The website owner has not configured GEMINI_API_KEY.")
    return genai.Client(api_key=api_key)

def extract_report_text(pdf_path):
    """Extract selectable PDF text first; use OCR if the PDF is scanned."""
    chunks = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                chunks.append(page_text)

    text = "\n\n".join(chunks).strip()
    if len(text) >= 100:
        return text[:MAX_CHARS], "PDF text extraction"

    # Scanned PDF fallback. Poppler and Tesseract are installed in deployment.
    pages_as_images = convert_from_path(pdf_path, dpi=180)
    ocr_chunks = []
    for image in pages_as_images:
        ocr_chunks.append(pytesseract.image_to_string(image, lang="eng"))
    ocr_text = "\n\n".join(ocr_chunks).strip()

    if len(ocr_text) < 100:
        raise ValueError(
            "Could not read enough text from this PDF. Please upload a clearer, "
            "text-based PDF or an English scanned PDF with readable pages."
        )
    return ocr_text[:MAX_CHARS], "OCR (scanned PDF)"

def ask_gemini(client, prompt):
    response = client.models.generate_content(model=MODEL, contents=prompt)
    answer = getattr(response, "text", None)
    if not answer:
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return answer

def run_agents(report_text):
    client = get_client()

    # Agent 1 output is the extracted report text (performed by PDF/OCR reader).
    # Agent 2: understand the report.
    analysis = ask_gemini(client, f"""
You are Agent 2, the Project Report Analysis Agent.
Analyze the report and summarize:
- project title and domain
- problem statement and objectives
- existing and proposed system
- methodology and workflow
- modules and their responsibilities
- technologies, tools, and datasets
- important results, limitations, and future scope

Use only facts supported by the report. Explicitly say "Not stated in the report"
when a detail is missing. Do not invent project details.

PROJECT REPORT:
{report_text}
""")

    # Agent 3: create viva questions.
    questions = ask_gemini(client, f"""
You are Agent 3, the Viva Question Generator.
Using the analysis below, create exactly 25 numbered viva questions with
clear, student-friendly answers. Organize them into these five sections:
1. Basic concepts (5)
2. Project understanding (5)
3. Technical implementation (5)
4. Application and testing (5)
5. Advanced thinking and future scope (5)

Keep project-specific answers faithful to the analysis. If a fact is not
available, say what the student should verify in their report. Avoid duplicates.

PROJECT ANALYSIS:
{analysis}
""")

    # Agent 4: review the generated content against source report.
    reviewed = ask_gemini(client, f"""
You are Agent 4, the Viva Quality Reviewer.
Review and improve the draft. Remove duplicates, correct unsupported claims,
make answers concise and easy to speak aloud, and preserve the five sections.
Do not add project-specific facts that are absent from the report. Mark general
technical explanations as "General concept" where appropriate.
Return the final 25 questions and answers in clean Markdown.

REPORT EXTRACT:
{report_text[:18000]}

DRAFT:
{questions}
""")
    return analysis, reviewed

@app.route("/", methods=["GET"])
def home():
    return render_template("index.html")

@app.route("/generate", methods=["POST"])
def generate():
    uploaded = request.files.get("report")
    if not uploaded or not uploaded.filename:
        flash("Please choose a PDF project report.", "error")
        return redirect(url_for("home"))
    if Path(uploaded.filename).suffix.lower() != ".pdf":
        flash("Only PDF files are supported.", "error")
        return redirect(url_for("home"))

    safe_name = secure_filename(uploaded.filename) or "project-report.pdf"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf", dir=UPLOAD_DIR) as tmp:
            uploaded.save(tmp)
            temp_path = Path(tmp.name)

        report_text, extraction_method = extract_report_text(temp_path)
        analysis, final_questions = run_agents(report_text)

        result_name = f"viva_questions_{os.urandom(6).hex()}.md"
        result_path = RESULT_DIR / result_name
        result_path.write_text(
            "# VivaAI – Generated Viva Preparation\n\n"
            f"**Source file:** {safe_name}\n\n"
            f"**Text extraction:** {extraction_method}\n\n"
            "## Project analysis\n\n" + analysis +
            "\n\n## Viva questions and answers\n\n" + final_questions,
            encoding="utf-8"
        )
        return render_template(
            "result.html",
            source_name=safe_name,
            extraction_method=extraction_method,
            analysis=analysis,
            questions=final_questions,
            download_name=result_name
        )
    except Exception as exc:
        message = str(exc)
        # Keep the page helpful without exposing internal stack traces.
        return render_template("error.html", message=message), 400
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)

@app.route("/download/<name>")
def download(name):
    # Only allow generated markdown files from the results folder.
    if not re.fullmatch(r"viva_questions_[a-f0-9]+\.md", name):
        return "Invalid file name", 400
    path = RESULT_DIR / name
    if not path.exists():
        return "This download has expired or is unavailable.", 404
    return send_file(path, as_attachment=True, download_name="VivaAI_Questions.md")

@app.errorhandler(413)
def too_large(_error):
    return render_template("error.html", message="Your PDF is larger than the 20 MB upload limit."), 413

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
