# VivaAI — Public Viva Question Creator

A Flask website that accepts an academic project report PDF, extracts text (PDFPlumber with OCR fallback), and uses a sequential four-stage Gemini workflow to analyze the report, generate 25 viva questions and answers, and review the result.

## Run locally

1. Install Python 3.10+.
2. Install system OCR dependencies:
   - Ubuntu/Debian: `sudo apt-get update && sudo apt-get install -y tesseract-ocr poppler-utils`
   - Windows: install Tesseract OCR and Poppler separately and ensure they are on PATH.
3. Create a virtual environment and install packages:
   `pip install -r requirements.txt`
4. Set environment variables:
   - `GEMINI_API_KEY` — your own key from https://aistudio.google.com/apikey
   - `GEMINI_MODEL` — default is `gemini-3.5-flash-lite`; change this to a model available to your API account if needed.
   - `FLASK_SECRET_KEY` — a long random secret.
5. Run: `python app.py`
6. Open `http://127.0.0.1:5000`.

## Deploy publicly on Render

1. Create a GitHub repository and upload the contents of this folder.
2. Sign in at https://render.com and choose **New + → Blueprint**.
3. Connect the repository. Render reads `render.yaml`.
4. In the Render service environment settings, add `GEMINI_API_KEY` with your own Gemini API key. Never put the key in source code or commit it to GitHub.
5. Deploy. Render will provide a public `onrender.com` URL.

## Important production notes

- This starter is suitable for a student project demo, not a high-security production service.
- The app limits uploads to 20 MB and deletes the temporary uploaded PDF after processing.
- Generated Markdown files are stored in `results/`; add a retention/cleanup policy before production use.
- Public deployment can incur Gemini API usage and hosting charges. Add authentication, rate limiting, quotas, malware scanning, and persistent storage before allowing unrestricted public use.
- The default model is configurable because model availability depends on the Google AI account and API access.
- Scanned-PDF OCR currently uses English (`eng`). Add other Tesseract language packs if needed.
