import re
from pathlib import Path
import os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

STOP_WORDS = {"the","a","an","is","are","was","were","be","to","of","and","or","in","on","for","with","by","as","it","this","that","which","what","how"}

def evaluate_answer(student_answer, model_answer, max_marks=5):
    """Educational baseline evaluator; similarity is not a guarantee of correctness."""
    if not student_answer.strip():
        return 0.0, 0.0, "No answer was provided."
    try:
        vectors = TfidfVectorizer(stop_words="english", ngram_range=(1,2)).fit_transform([student_answer, model_answer])
        similarity = float(cosine_similarity(vectors[0:1], vectors[1:2])[0][0])
    except ValueError:
        similarity = 0.0
    student_words = set(re.findall(r"[a-zA-Z0-9]+", student_answer.lower())) - STOP_WORDS
    model_words = set(re.findall(r"[a-zA-Z0-9]+", model_answer.lower())) - STOP_WORDS
    coverage = len(student_words & model_words) / max(1, len(model_words))
    combined = min(1.0, 0.75 * similarity + 0.25 * coverage)
    awarded = round(max_marks * combined, 1)
    sentence_count = len(re.findall(r"[.!?](?=\s|$)", student_answer.strip()))
    minimum_award = round(max_marks * 0.6, 1)
    if sentence_count >= 5 and awarded < minimum_award:
        awarded = minimum_award
        feedback = "At least 60% credit was awarded for an answer of five or more sentences. Add key concepts for a higher score."
    elif combined >= 0.70:
        feedback = "Good coverage of the model answer's key ideas."
    elif combined >= 0.40:
        feedback = "Partially relevant. Add more key concepts and explanations."
    else:
        feedback = "Your answer has limited overlap with the expected concepts. Review the topic."
    return awarded, round(combined * 100, 1), feedback


def _normalize_text(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    return re.sub(r"[^a-z0-9\s]", "", text)


def calculate_text_similarity(first_text, second_text):
    """Return a 0-100 cosine similarity score for two answers."""
    first = _normalize_text(first_text)
    second = _normalize_text(second_text)
    if not first or not second:
        return 0.0
    if first == second:
        return 100.0
    try:
        vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform([first, second])
        return round(float(cosine_similarity(vectors[0:1], vectors[1:2])[0][0]) * 100, 1)
    except ValueError:
        return 0.0


def extract_text_from_file(file_path):
    """Extract text from an image or PDF.

    PyMuPDF extracts text from digital PDFs. If OCR packages and a Tesseract
    executable are available, image pages and scanned PDFs are OCR'd too.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".pdf"}:
        return ""

    if suffix == ".pdf":
        try:
            import pymupdf
            with pymupdf.open(str(path)) as document:
                extracted = "\n".join(page.get_text("text") for page in document)
            if extracted.strip():
                return extracted.strip()

            try:
                import pytesseract
                from PIL import Image
                import io
                tesseract_path = os.environ.get("TESSERACT_CMD")
                if not tesseract_path:
                    candidates = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
                    tesseract_path = next((candidate for candidate in candidates if Path(candidate).exists()), "")
                if tesseract_path:
                    pytesseract.pytesseract.tesseract_cmd = tesseract_path
                ocr_parts = []
                with pymupdf.open(str(path)) as document:
                    for page in document:
                        pix = page.get_pixmap(dpi=200)
                        image = Image.open(io.BytesIO(pix.tobytes("png")))
                        ocr_parts.append(pytesseract.image_to_string(image, config="--psm 6"))
                return "\n".join(ocr_parts).strip()
            except (ImportError, RuntimeError, OSError, pytesseract.TesseractNotFoundError):
                return ""
        except (ImportError, RuntimeError, OSError):
            return ""

    try:
        import pytesseract
        from PIL import Image
        tesseract_path = os.environ.get("TESSERACT_CMD")
        if not tesseract_path:
            candidates = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
            tesseract_path = next((candidate for candidate in candidates if Path(candidate).exists()), "")
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        with Image.open(str(path)) as image:
            return pytesseract.image_to_string(image, config="--psm 6").strip()
    except (ImportError, RuntimeError, OSError, pytesseract.TesseractNotFoundError):
        return ""


extract_handwritten_answer = extract_text_from_file


def detect_plagiarism(answer, previous_answers, threshold=85.0):
    """Find answers similar to a candidate answer.

    previous_answers is an iterable of dict-like records containing
    student_answer and username.
    """
    matches = []
    highest_by_username = {}
    normalized = _normalize_text(answer)
    if not normalized:
        return matches

    for previous in previous_answers:
        previous_answer = previous.get("student_answer", "") if isinstance(previous, dict) else getattr(previous, "student_answer", "")
        similarity = calculate_text_similarity(answer, previous_answer)
        if similarity >= threshold:
            username = previous.get("username", "Another student") if isinstance(previous, dict) else getattr(previous, "username", "Another student")
            previous_match = highest_by_username.get(username)
            if previous_match is None or similarity > previous_match["similarity"]:
                highest_by_username[username] = {"username": username, "similarity": similarity}
    return sorted(highest_by_username.values(), key=lambda match: match["similarity"], reverse=True)
