# Math MVP

Math MVP is a small Flask application for student math practice. Students can register, log in, take short quizzes by topic, review their own history, and retry missed questions. Teachers can add, edit, or delete questions, view all student results, and export results as CSV.

## Current feature set

- Student registration and login
- Teacher login with a seeded default account
- Topic-based quizzes loaded from `questions.json`
- Three-question quiz sessions selected randomly from the chosen topic
- Automatic score saving in SQLite
- Student practice history
- Teacher results dashboard
- CSV export for all saved results
- Teacher question authoring and management from the web UI

## Project structure

```text
math_mvp/
|-- app.py
|-- appV1.py
|-- docs/
|   `-- QUESTION_AUTHORING.md
|-- math_app.db
|-- questions.json
|-- results.json
|-- static/
|   `-- style.css
`-- templates/
    |-- add.html
    |-- history.html
    |-- home.html
    |-- login.html
    |-- quiz.html
    |-- quiz3.html
    |-- register.html
    |-- result.html
    `-- results.html
```

## Requirements

- Python 3.10+ recommended
- Flask

Install dependencies with:

```powershell
python -m pip install flask
```

## Run locally

From the project folder:

```powershell
python app.py
```

Flask starts the app in debug mode. Open:

```text
http://127.0.0.1:5000
```

## Default teacher account

The application seeds a teacher account if one does not already exist:

- Username: `teacher`
- Password: `teach123`

Student accounts are created from the registration page and are always assigned the `student` role.

## How the app works

### Student flow

1. Register a new student account or log in.
2. Choose a topic from the home page.
3. Complete a three-question quiz for that topic, or fewer if the topic contains fewer than three questions.
4. See the score on the result page.
5. Retry only the missed questions when available.
6. Review saved attempts on the history page.

### Teacher flow

1. Log in with the teacher account.
2. Choose from teacher-only actions on the home page:
   - Add a question
   - Manage existing questions
   - View the results dashboard
   - Download results as CSV
3. Add new questions directly through the browser form.
4. Edit or delete existing questions from the question management page.

## Data and persistence

### `questions.json`

This file stores the quiz bank. The home page builds its topic list from the distinct `topic` values found here.

### `math_app.db`

SQLite stores:

- `users`
- `results`

The app creates missing tables automatically and inserts the default teacher account when needed.

## Quiz behavior

- Quizzes are pulled from `questions.json`.
- The app randomly selects up to three questions from the chosen topic.
- Supported question types are `multiple_choice` and `short_answer`.
- Answer checking accepts exact matches and also treats equivalent fraction and decimal values as correct when possible.
  Example: `1/2` and `0.5` are treated as equal.
- A completed quiz is saved once per session before the result page renders.

## Authoring questions

Teachers can add questions from the `/add` page in the UI, manage existing questions from `/questions`, or edit the file directly if needed.

Question authoring rules:

- Every question needs `topic`, `question`, `type`, and `answer`.
- `type` must be `multiple_choice` or `short_answer`.
- Multiple-choice questions need at least two choices.
- For multiple-choice questions, the correct answer must exactly match one of the listed choices.

A deeper authoring guide lives in [docs/QUESTION_AUTHORING.md](docs/QUESTION_AUTHORING.md).

## Main routes

- `/` home page
- `/register` student registration
- `/login` login page
- `/logout` logout
- `/start/<topic>` begin a quiz
- `/quiz` answer the current question
- `/next` move to the next question
- `/result` final score page
- `/retry_wrong` retry missed questions
- `/history` student history
- `/results` teacher results dashboard
- `/export` teacher CSV export
- `/add` teacher question form
- `/questions` teacher question management
- `/questions/<question_index>/edit` teacher question editor
- `/questions/<question_index>/delete` teacher question delete action

## Notes for future development

- `app.secret_key` is hardcoded in `app.py`; move it to an environment variable before any production deployment.
- The app currently uses the built-in Flask development server.
- There is no dedicated `requirements.txt` file yet, so dependency installation is currently manual.
- `static/style.css` exists but is empty, so the UI is mostly unstyled HTML at the moment.
