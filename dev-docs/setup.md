# PlayAgent — Setup Guide
> Complete this before running any prompt in prompt.md

---

## Prerequisites checklist

- [ ] Windows 10/11
- [ ] Python 3.11 installed
- [ ] VS Code installed
- [ ] Claude Code extension installed in VS Code
- [ ] Git installed
- [ ] GitHub account: github.com/emartai
- [ ] Repo created: github.com/emartai/playagent (private, empty)
- [ ] OpenAI API key (for adapters + classifier)
- [ ] Anthropic API key (for Anthropic adapter)

---

## Step 1 — Verify Python

Open PowerShell and confirm:

```powershell
python --version
# Expected: Python 3.11.x

pip --version
# Expected: pip 23.x or higher
```

If pip is outdated:
```powershell
python -m pip install --upgrade pip
```

---

## Step 2 — Install Git

Check if Git is installed:
```powershell
git --version
```

If not installed, download from: https://git-scm.com/download/win  
Use all default options during install.

Configure your identity:
```powershell
git config --global user.name "emartai"
git config --global user.email "your@email.com"
```

---

## Step 3 — Create the project folder

```powershell
cd C:\Users\YourUsername\Documents
mkdir playagent
cd playagent
```

Initialize git and connect to GitHub:
```powershell
git init
git remote add origin https://github.com/emartai/playagent.git
git branch -M main
```

---

## Step 4 — Create the Python virtual environment

Inside the `playagent` folder:

```powershell
python -m venv .venv
```

Activate it:
```powershell
.venv\Scripts\activate
```

You should see `(.venv)` at the start of your prompt. You must activate this every time you open a new terminal session.

Verify:
```powershell
python --version
# Still shows 3.11.x — good
```

---

## Step 5 — Create the folder skeleton

Run these commands inside the `playagent` folder with `.venv` active:

```powershell
# Root config files
New-Item -ItemType File pyproject.toml
New-Item -ItemType File README.md
New-Item -ItemType File CHANGELOG.md
New-Item -ItemType File LICENSE
New-Item -ItemType File CONTRIBUTING.md
New-Item -ItemType File .gitignore
New-Item -ItemType File .env.example

# Main package
mkdir playagent
New-Item -ItemType File playagent\__init__.py
New-Item -ItemType File playagent\core.py
New-Item -ItemType File playagent\storage.py
New-Item -ItemType File playagent\models.py
New-Item -ItemType File playagent\assertions.py
New-Item -ItemType File playagent\classifier.py
New-Item -ItemType File playagent\cli.py

# Adapters
mkdir playagent\adapters
New-Item -ItemType File playagent\adapters\__init__.py
New-Item -ItemType File playagent\adapters\openai.py
New-Item -ItemType File playagent\adapters\anthropic.py

# Personas
mkdir playagent\personas
New-Item -ItemType File playagent\personas\__init__.py

# Tests
mkdir tests
New-Item -ItemType File tests\__init__.py
New-Item -ItemType File tests\conftest.py
New-Item -ItemType File tests\test_core.py
New-Item -ItemType File tests\test_assertions.py
New-Item -ItemType File tests\test_classifier.py
New-Item -ItemType File tests\test_adapters.py
New-Item -ItemType File tests\test_cli.py

# GitHub Actions
mkdir .github
mkdir .github\workflows
New-Item -ItemType File .github\workflows\ci.yml
New-Item -ItemType File action.yml

# Assets
mkdir assets

# Docs
mkdir docs
New-Item -ItemType File docs\quickstart.md
New-Item -ItemType File docs\assertions.md
New-Item -ItemType File docs\failure-types.md
```

---

## Step 6 — Create the .env file

Create a file named `.env` in the root `playagent` folder:

```powershell
New-Item -ItemType File .env
```

Open it in VS Code and paste:

```
OPENAI_API_KEY=your_openai_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here
PLAYAGENT_DB_PATH=~/.playagent/db.sqlite
PLAYAGENT_CLASSIFIER_MODEL=gpt-4o-mini
```

Replace the placeholder values with your real API keys.

Create `.env.example` with the same content but empty values — this gets committed to GitHub:
```
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
PLAYAGENT_DB_PATH=~/.playagent/db.sqlite
PLAYAGENT_CLASSIFIER_MODEL=gpt-4o-mini
```

---

## Step 7 — Create .gitignore

Open `.gitignore` and paste:

```
# Environment
.env
.venv/
__pycache__/
*.pyc
*.pyo
*.pyd

# PlayAgent local data
.playagent/

# VS Code
.vscode/
*.code-workspace

# Python build
dist/
build/
*.egg-info/
.eggs/

# Testing
.pytest_cache/
.coverage
htmlcov/

# OS
.DS_Store
Thumbs.db
```

---

## Step 8 — Open project in VS Code with Claude Code

```powershell
code .
```

In VS Code:
1. Open the Claude Code panel (left sidebar)
2. Confirm it sees your project folder
3. Make sure `.venv` is selected as the Python interpreter:
   - Press `Ctrl+Shift+P`
   - Type: `Python: Select Interpreter`
   - Choose the one that shows `.venv`

---

## Step 9 — Create a PyPI account

You need this before the publish prompt runs.

1. Go to https://pypi.org/account/register/
2. Create account with username `emartai`
3. Verify your email
4. Go to Account Settings → API tokens → Add API token
5. Name it `playagent-publish`, scope to entire account
6. Copy the token — save it somewhere safe, you only see it once
7. Add it to GitHub repo secrets:
   - Go to github.com/emartai/playagent → Settings → Secrets and variables → Actions
   - New repository secret: name `PYPI_API_TOKEN`, paste the token

---

## Step 10 — Initial git commit

```powershell
git add .
git commit -m "chore: initial project skeleton"
git push -u origin main
```

---

## You are now ready

Open `prompt.md` and begin with Prompt 1.

**Every time you open a new terminal session, remember to activate the venv first:**
```powershell
cd C:\Users\YourUsername\Documents\playagent
.venv\Scripts\activate
```

---

## Troubleshooting

**`.venv\Scripts\activate` is blocked by execution policy:**
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```
Then try activating again.

**`python` not found:**
During Python install, ensure "Add Python to PATH" was checked. Reinstall with that option enabled.

**Claude Code not seeing project:**
File → Open Folder → select the `playagent` folder directly.
