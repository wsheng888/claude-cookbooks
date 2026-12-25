# Grading agent (ECEN4213 practice example)

Grades short answers against a rubric. It is based on the
[evaluator-optimizer pattern](../patterns/agents/evaluator_optimizer.ipynb).

1. The **grader** scores each rubric item and quotes the student's words as evidence.
2. The **checker** compares the grade with the rubric. If something is wrong, the grader tries again.
3. After three tries without approval, the answer is marked `CHECK BY HAND`.

Python adds up the points. The grades are drafts: the instructor makes the final decision.

## Files

- `question.json`: the question, reference answer and rubric
- `answers.json`: three made-up student answers
- `grade.py`: the agent

## Run it

You need Python 3.10 or newer and an [Anthropic API key](https://platform.claude.com/settings/keys).
API use is billed separately from a Claude subscription.

```bash
cd grading_agent
python3 -m venv ~/grading-venv
source ~/grading-venv/bin/activate
pip install anthropic python-dotenv
echo "ANTHROPIC_API_KEY=your-key-here" > .env
python grade.py
```

The results are saved in `results/`: `grades.csv` for a spreadsheet, and `report.md` with the
reasons and feedback.

## Try your own question

Copy the two JSON files, change them, and run:

```bash
python grade.py --question private/q2.json --answers private/a2.json --out private/results
```

## Grade scanned paper exams

Put the scans in one folder, with one PDF or photo per student. If a student has several photos,
put them in a subfolder and name them in page order (`page1.jpg`, `page2.jpg`). PDF, PNG, JPG and
WEBP files work. Use a code as the file name, not the student's name.

```text
private/scans/
  S01.pdf
  S02.pdf
  S03/page1.jpg
  S03/page2.jpg
```

```bash
python grade.py --question private/q2.json --scans private/scans --out private/results
```

1. A **reader** step copies each handwritten answer as text. It does not see the reference answer,
   and it is told to keep the student's mistakes.
2. The text is graded as usual, and `report.md` shows it under the grade so you can compare it
   with the paper.
3. Unreadable words, drawings and missing answers are marked `CHECK BY HAND`. Blank answers
   are not scored.

The reader can still misread handwriting without noticing. If it does, correct the text in
`transcripts.json`, clear its `unclear` note, and grade again without reading the scans:

```bash
python grade.py --question private/q2.json --answers private/results/transcripts.json --out private/results
```

Each run grades one question. For an exam with several questions, make one question file for each
and run the same scans once per question, with a different `--out` folder.

## Before you use real student work

- **This repository is public.** Never commit student answers, grades, or exam questions you plan
  to reuse. Git ignores `private/`, `results/` and `.env`, so keep them there.
- Remove names and student IDs, also from the scanned pages (cover or leave out the name area), and check your university's rules on student records and AI tools.
- Grade 10 to 20 answers by hand first and compare them with the agent's scores.
