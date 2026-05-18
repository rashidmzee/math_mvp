# Question Authoring Guide

This guide explains how quiz content should be added and maintained for Math MVP.

## Where questions live

All quiz content is stored in:

```text
questions.json
```

The application reads this file to:

- build the topic list shown on the home page
- choose quiz questions for a selected topic
- validate answers during a quiz

## Supported question types

Math MVP currently supports two question types:

- `multiple_choice`
- `short_answer`

Any other value will be rejected by the teacher question form.

## JSON formats

### Multiple choice

```json
{
  "topic": "one_step_equations",
  "type": "multiple_choice",
  "question": "x + 4 = 9",
  "choices": ["3", "5", "7", "9"],
  "answer": "5"
}
```

Rules:

- `choices` must include at least two values.
- `answer` must exactly match one of the values in `choices`.
- Keep choices as strings for consistency with the current app behavior.

### Short answer

```json
{
  "topic": "fractions",
  "type": "short_answer",
  "question": "Write 1/2 as a decimal.",
  "answer": "0.5"
}
```

Rules:

- No `choices` field is required.
- The student enters the answer in a text box.

## Topic naming

Topics come directly from the `topic` field. Each unique value becomes a selectable topic on the home page.

Recommendations:

- Use lowercase with underscores for consistency, such as `two_step_equations`.
- Avoid creating near-duplicate topics with different capitalization or spacing.
- If you want a topic to appear separately, give it a distinct `topic` value.

## Answer matching details

Short-answer grading is more flexible than a plain text match.

The app marks answers correct when:

- the student entry exactly matches the stored answer after trimming spaces
- or both values can be interpreted as equivalent fractions or decimals

Examples that should match:

- `1/2` and `0.5`
- `2/4` and `1/2`

Examples that will not match reliably:

- different algebraic forms such as `x+x+x` versus `3x`
- answers that require symbolic simplification beyond fraction parsing

For algebraic short-answer questions, store answers in the same format you expect students to type.

## Quiz selection behavior

When a student starts a quiz:

- the app filters all questions by the selected topic
- it randomly chooses up to three questions from that topic

This means:

- topics with one or two questions will produce shorter quizzes
- topics should ideally contain at least three questions for a full round

## Adding questions through the UI

Teachers can add questions from the browser at `/add`.

Workflow:

1. Log in as a teacher.
2. Open the Add a Question page.
3. Enter the topic, question text, question type, and correct answer.
4. If the question is multiple choice, enter comma-separated choices.
5. Submit the form.

The app appends the new question to `questions.json`.

## Editing or deleting questions through the UI

Teachers can manage existing questions from `/questions`.

Workflow:

1. Log in as a teacher.
2. Open the Manage Questions page.
3. Review the current question list.
4. Choose Edit to update a question, or Delete to remove it.

Editing uses the same validation rules as adding:

- `topic`, `question`, `type`, and `answer` are required
- multiple-choice questions need at least two choices
- the correct answer must match one of the listed choices

## Editing `questions.json` manually

Manual editing is fine, but keep these safeguards in mind:

- preserve valid JSON formatting
- keep the file as a JSON array
- use double quotes for keys and string values
- check for trailing commas before saving

## Recommended content quality checks

Before adding a new batch of questions, confirm:

- the topic name is spelled consistently
- the answer is correct
- multiple-choice distractors are plausible
- the answer appears in `choices` for multiple-choice questions
- the wording is age-appropriate and unambiguous
- the topic has enough questions to support a three-question quiz

## Current limitations

- There is no schema validation beyond the checks in `app.py`.
- The app does not randomize answer choice order.
- Symbolic math equivalence is not supported beyond fraction-to-number comparison.
