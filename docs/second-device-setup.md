# GitHub and second device

Goal: the same project on several machines and for 2-3 teammates, with Claude Code getting all context from the repo itself (`CLAUDE.md` plus `docs/`), so nothing depends on one laptop or on the Obsidian vault.

## One time, on the machine that holds this folder
First activate the slash commands: `mkdir -p .claude && mv claude-commands .claude/commands`.

Create an empty **private** repo on GitHub, then in this folder:

```bash
git init -b main
git add .
git commit -m "Initial project scaffold from course starter"
git remote add origin https://github.com/<account>/luge-start.git
git push -u origin main
```
Or with the GitHub CLI: `gh repo create <account>/luge-start --private --source . --push`.

Make it private: it contains course material and a photo of named athletes. Add teammates under Settings, Collaborators. Choose the account (personal or a shared one) with the team.

## On a second device
1. Install git, Python 3.10+ (with Tkinter) and, if you want it, Claude Code.
2. Sign in to GitHub: `gh auth login`, or an SSH key, or a personal access token.
3. Clone and set up:
   ```bash
   git clone https://github.com/<account>/luge-start.git
   cd luge-start
   python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   python -c "import cv2, tkinter; print(cv2.__version__)"
   python main.py
   ```
4. Copy the recordings from the shared Drive into `data/` (not in git).
5. Start `claude` inside the folder. It reads `CLAUDE.md` automatically; run `/status` to see where the project stands.

## Daily routine
- Start: `git pull --rebase`. End: commit small, `git push`. Update the status line in `CLAUDE.md` and `docs/requirements-tracker.md`.
- One branch per person or per feature, merge when it works on real data. Do not edit the same file at the same time without telling each other.
- Never commit recordings or large files. If a video must be shared, use the Drive.
- Commit messages say what and why in one line.

## Course updates from the lecturers
The lecturers' starter repo (`mci-luge-start`) may receive updates. Its URL is not known yet `[CONFIRM]`. Until it is, check it by hand now and then and copy new files into `notebooks/` or `reference/`. If the repo is reachable, you can add it as a remote (`git remote add upstream <url>`, `git fetch upstream`) and take over single files with `git checkout upstream/main -- <path>`. Because this repo did not start as a clone, do not merge the two histories wholesale.

## What is not synced
The Obsidian study vault is separate and not part of this repo. Everything Claude needs for the project is duplicated in `CLAUDE.md` and `docs/` on purpose.
