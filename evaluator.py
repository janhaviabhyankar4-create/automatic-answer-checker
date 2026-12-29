import re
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
