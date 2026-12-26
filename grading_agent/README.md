# Exam agent: write exams and grade them

Writes quizzes, homework and exams from your lectures, and grades student work against a rubric, from text or
scanned paper. The grading is based on the
[evaluator-optimizer pattern](../patterns/agents/evaluator_optimizer.ipynb).

1. The **grader** scores each rubric item and quotes the student's words as evidence.
2. The **checker** compares the grade with the rubric. If something is wrong, the grader tries again.
3. After three tries without approval, the answer is marked `CHECK BY HAND`.

Python adds up the points. The grades are drafts: the instructor makes the final decision.

## Files

- `question.json`: a practice question, reference answer and rubric
- `answers.json`: three made-up student answers
- `grade.py`: the agent
- `app.py`, `page.html`: a web page with two parts, Write and Grade
- `exams.py`, `writer.py`, `write.js`: courses, question banks and writing exams
- `materials.py`, `word_export.py`: reading lectures, making Word files
- `storage.py`: where the data is and how slow steps run
- `analysis.py`: class statistics, standing and the written analysis
- `INSTALL_MAC_MINI.md`: installation steps for a Mac mini (in Chinese)

## Run it

You need Python 3.10 or newer and an [Anthropic API key](https://platform.claude.com/settings/keys).
API use is billed separately from a Claude subscription.

```bash
cd grading_agent
python3 -m venv ~/grading-venv
source ~/grading-venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=your-key-here" > .env
python grade.py
```

The results are saved in `results/`: `grades.csv` has the points for each question and the total,
and `reports/` has one file per student with the reasons and feedback.

## Use the web page

```bash
python app.py
```

Open http://127.0.0.1:8001 and keep the terminal window open.

### Write

1. Add a **course** and upload its **lectures** (PDF, PowerPoint or Word, with the number in the file name).
   Labs are optional. Add **old exams** to its question bank, one at a time, with the answer key.
2. Choose the kind (quiz, homework, midterm, final), the first and last lecture, how many questions of each
   type, the points, the time and the difficulty.
3. Claude writes the questions, solves them again without seeing the answers, and rewrites the ones with a
   problem. What it could not fix is marked for you.
4. Read and edit everything. You can ask for another question or take one from the bank.
5. **Finish the exam** puts the questions in the bank and marks them as used, so that the next exam avoids them.
6. Save the exam and the solution as Word or PDF, and click **Grade this exam** when the work comes in.

Upload the lectures as PDF. Claude then gets the text and a picture of every page, so it can use diagrams,
circuits and scans. The checks afterwards only get the pages that the questions name. The pictures cost about
$0.20 for a lecture of 30 pages, and you can turn them off for an exam. From PowerPoint and Word files only
the text is read.

### Grade

1. Fill in the semester, course and assignment name.
2. Upload the **assignment** (optional), your **solution**, and the **folder of student work**: one
   PDF or photo per student, or one subfolder per student. An unzipped Canvas download works too.
3. Click **Draft the rubric**. Check the questions, reference answers and points, correct them, and save.
4. Click **Grade the class**.

The class report has the average, median, score charts, A to F bands, each student's standing, the results
for every question and a written analysis. Click **Report** next to a student to read the reasons and
change a score. Everything is counted again, and answers the program was unsure about are marked. You can download the grades and student reports, or print
it. **Class standing** shows every student across all assignments of a course. It needs the same
student name or code each time, counts every assignment the same, and skips missing work.

The page saves everything in `~/grading-data`, outside this repository. Delete a subfolder there to
delete an assignment. Only this computer can open the page. To open it from your own devices, use
`tailscale serve --bg --https=8443 8001`. There is no login, so never make it public.

File names stay on this computer, but the pages themselves are sent to the Claude API, including
any names written on them.

## Grade a whole exam from the terminal

Put all questions in one file, for example `private/exam.json`:

```json
{
  "title": "Midterm",
  "total_points": 100,
  "questions": [
    {
      "id": "Q1",
      "points": 10,
      "question": "...",
      "reference_answer": "...",
      "rubric": [
        {"id": "a", "points": 6, "criterion": "..."},
        {"id": "b", "points": 4, "criterion": "..."}
      ]
    }
  ]
}
```

The program stops before grading if the rubric points do not add up to `points` and
`total_points`. If a question has a figure, describe the figure in the question text.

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
python grade.py --exam private/exam.json --scans private/scans --out private/results
```

1. A **reader** step copies the handwritten answers to all questions as text. It does not see the reference answers,
   and it is told to keep the student's mistakes.
2. The text is graded as usual, and the report shows it under the grade so you can compare it
   with the paper.
3. Unreadable words, drawings and missing answers are marked `CHECK BY HAND`, with the question
   number. A blank answer is not graded and counts as 0 in the total until you decide.

The reader can still misread handwriting without noticing. If it does, correct the text in
`transcripts.json`, clear its `unclear` note, and grade again without reading the scans:

```bash
python grade.py --exam private/exam.json --answers private/results/transcripts.json --out private/results
```

The results are saved after every student. Each run replaces `grades.csv`, so use a new `--out`
folder if you want to keep the old one.

## Before you use real student work

- **This repository is public.** Never commit student answers, grades, or exam questions you plan
  to reuse. Git ignores `private/`, `results/` and `.env`, so keep them there.
- Remove names and student IDs, also from the scanned pages (cover or leave out the name area), and check your university's rules on student records and AI tools.
- Grade 10 to 20 answers by hand first and compare them with the agent's scores.
