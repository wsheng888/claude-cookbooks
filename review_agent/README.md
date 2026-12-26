# Review agent for papers, proposals and theses

Checks a draft against the rules of the venue, suggests changes, and simulates three reviewers. It
never changes the draft.

1. **Requirements:** turns the call, author guide or solicitation into a checklist that you can edit.
2. **Check:** says for each requirement if it is met, partly met, missing, or cannot be seen in the files.
3. **Changes:** a revision checklist with exact wording to find and replace. Python checks that each quoted
   passage is really in the draft and marks the ones that are not.
4. **Literature:** searches the web, reads the closest papers, follows their related work, and says what
   is still new. Python looks up every reference in Crossref or arXiv, and Claude searches for the ones
   that are not there. Python also marks addresses that were not in the search results, and works that
   Claude did not open.
5. **Reviewers:** three simulated reviews from different points of view. They use the literature search.
6. **Next version:** shows which points of the last review are fixed, partly fixed or open.

Page count and page size come from the PDF itself, not from the model.

## Run it

You need Python 3.10 or newer and an [Anthropic API key](https://platform.claude.com/settings/keys).

```bash
cd review_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=your-key-here" > .env
python app.py
```

Open http://127.0.0.1:8002 and keep the terminal window open. `INSTALL_MAC_MINI.md` has the steps for a Mac
mini, in Chinese.

## What to upload

- **Requirements:** web addresses, or PDF files if a page needs a login or cannot be read.
- **Accepted examples (optional):** two or three PDFs, so the reviewers can compare the level.
- **Draft:** the Overleaf source zip together with the PDF works best. A Word file, a LaTeX file or a PDF
  alone also works. Only LaTeX files that the main file uses are read, and comments are left out. For a
  proposal, every LaTeX file with its own `\documentclass` is read, because the parts are separate
  documents.

## Good to know

- The files are sent to the Claude API. Upload only your own drafts, or your students' drafts with their
  agreement. Never upload papers or proposals that you were asked to review: many venues and
  NSF forbid it.
- Check the rules of the venue and the university on using AI tools, and on saying that you did.
- The literature search can miss work, and the ratings do not predict the real decision.
- Claude is told to search only with general topic words, never with the title, sentences or results of
  the draft. The searches still say something about the topic. A search costs 1 cent, plus the tokens.
  The titles of the references go to Crossref, and arXiv numbers to arXiv.
- The literature step is the most expensive one. It has to finish once it has cost about 4 dollars. The
  limits are at the top of `review.py`.
- Everything is saved in `~/review-data`, outside this public repository.
- The page has no login. To open it from your own devices, use
  `tailscale serve --bg --https=8444 8002`, and never make it public.

## Files

- `app.py`, `page.html`: the web page
- `review.py`: the questions to Claude
- `literature.py`: looks up references and opens papers
- `sources.py`: reads zip, LaTeX, Word, PDF and web pages
