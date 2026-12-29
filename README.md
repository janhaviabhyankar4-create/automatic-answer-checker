# Automatic Answer Checker

A Flask-based educational prototype for evaluating IT subjective answers.

## Setup
1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Create and activate a virtual environment (optional but recommended).
4. Run `pip install -r requirements.txt`.
5. Run `python app.py`.
6. Open http://127.0.0.1:5000 in your browser.

## Deploy to Render

This repository includes a Render Blueprint in `render.yaml`. Create a new
Blueprint Instance in Render and select this GitHub repository. Set the
`ADMIN_PASSWORD` secret when prompted if you need an administrator account;
the username defaults to `admin`. No administrator account is created when
that secret is unset. Render generates `SECRET_KEY` for the web service.

The included free service does not have persistent storage. Accounts, results,
and uploaded files can be lost when the service restarts or redeploys. Do not
use this public demo for real exams or sensitive student data.

## Local administrator

To create an administrator on first startup, set `ADMIN_PASSWORD` in the
environment before running `python app.py`. `ADMIN_USERNAME` is optional and
defaults to `admin`. Set a stable, private `SECRET_KEY` for local deployments
that need sessions to remain valid across restarts.

## Handwritten answers and copy detection

Subjective questions accept typed answers or a PNG, JPG, TIFF, BMP, or PDF upload. Uploaded text is extracted with PyMuPDF or Tesseract OCR when available and then evaluated normally. Scanned PDFs require the Tesseract executable to be installed on the host. The exam and admin result views also show copy-detection alerts when an answer is at least 85% similar to an answer submitted by another student for the same question.

## Notes
The starter question bank contains 40 IT subjective questions plus 5 single-word MCQs. Each attempt includes 10 random subjective questions and all 5 MCQs, for 15 questions total. Subjective questions are worth 5 marks each and MCQs are worth 2 marks each, for 60 marks total. The evaluator uses TF-IDF cosine similarity and keyword coverage for subjective answers. MCQs are marked correct only when the selected option exactly matches the answer. The evaluator is not a reliable substitute for a human examiner and should not be used for high-stakes grading without validation and human review.
