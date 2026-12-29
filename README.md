# AI Quiz & MCQ Generator
Instructors upload notes and generate quizzes. Students attempt them and review results.

## Run
pip install -r requirements.txt
streamlit run streamlit_app.py

## Dataset
SciQ: https://huggingface.co/datasets/allenai/sciq (CC BY-NC 3.0)

## Dataset details
- Fields: question, correct_answer (answer), distractor1-3 (options), support (context and explanation).
- SciQ has no topic or difficulty fields. The app sets these when generating.
- Cleaning (prepare_dataset.py): trim spaces, remove empty rows, repeated options and duplicate questions.
- Splits: official train, validation and test. No model is trained in this project.

## Question checks
Each question must have unique options, one correct answer, an explanation and a sentence found in the source. Near-duplicates are rejected. The instructor reviews questions before publishing.
