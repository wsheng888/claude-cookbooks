# Lab agent

A web page that manages a university robotics lab: the equipment, who borrowed what, and the lists for
people who join or leave. You write one sentence, such as "Lent the Pioneer to Alex until Friday", and
Claude proposes the change. Nothing is saved before you click Save.

## Start

```bash
cd lab_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=your-key-here" > .env
python app.py
```

Open http://127.0.0.1:8003 and keep the terminal window open. `INSTALL_MAC_MINI.md` has the steps for a Mac
mini, in Chinese.

## What it does

- **Equipment:** what there is, where it is, how many are broken, and who has it. Add things with a
  sentence, a photo of a shelf, a pasted list, or by hand.
- **Joining:** a new person gets a list of steps, such as safety training, accounts and a first demo.
- **Leaving:** a list for code, data, accounts and keys. Everything the person borrowed is shown. The
  person can only be marked as gone when all steps are done and everything is back.
- **README check:** paste the README of a project, and Claude says what a new student would miss.
- **History:** the last 100 changes.

## Good to know

- Everything is saved in `~/lab-data`, outside this public repository. A copy from before the first
  change of each day is in `~/lab-data/backups`, for the last 60 days with changes.
- A sentence, a photo or a README that you send goes to the Claude API, and with a sentence or a photo also
  the equipment list, the loans and the names and projects of the people. Changes by hand do not.
- Never write passwords here or in GitHub. Use a password manager.
- The page has no login, and whoever can open it can change everything. To open it from your own devices,
  use `tailscale serve --bg --https=8445 8003`, and never make it public.

## Files

- `app.py`, `page.html`: the web page
- `lab.py`: the records, and the rules for changing them
- `agent.py`: the questions to Claude
