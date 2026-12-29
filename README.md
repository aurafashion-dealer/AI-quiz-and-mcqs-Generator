# AI Quiz & MCQ Generator
PFAI Final Term Project 3, Saba (17407).
Instructors upload notes and publish quizzes; students attempt them and review results.

## Install and run
    pip install -r requirements.txt
    streamlit run streamlit_app.py

## Environment setup
Set as environment variables or in Streamlit secrets. Never commit real values.

    INSTRUCTOR_CODE = "your-private-code"
    LLM_URL = "chat-completions URL of an OpenAI-compatible provider"
    LLM_KEY = "your-key"
    LLM_MODEL = "model name"

Without LLM_KEY a simple rule-based offline generator is used.

## Demo accounts
No accounts are preloaded. Sign up as `instructor` (needs the instructor code), create a quiz,
save access as `all`, then sign up as `student` and attempt it.

## Test
    pytest test_generator.py

## Dataset
SciQ, Allen Institute for AI: https://huggingface.co/datasets/allenai/sciq (CC BY-NC 3.0).
Citation: Welbl, Liu and Gardner (2017), Crowdsourcing Multiple Choice Science Questions.
Load and clean it with `python prepare_dataset.py`.
Fields: question, correct_answer, distractor1-3, support. No topic or difficulty labels.
Cleaning: trim spaces, drop empty rows, repeated options and duplicate questions.
Splits: official train/validation/test. No model is trained.

## Libraries
Streamlit (interface), PyMuPDF (PDF), python-docx (DOCX), scikit-learn (stop words),
requests (LLM API), pandas and datasets (SciQ), pytest (tests), SQLite (storage).
