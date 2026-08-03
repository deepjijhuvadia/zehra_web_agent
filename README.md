# Dinamik Web Agent

A production-quality, audited web automation agent built using [`browser-use`](https://github.com/browser-use/browser-use) and Google Gemini LLM.

---

## ✨ Features

- 🤖 **Powered by Gemini & Vision**: Uses Google's Gemini LLM with vision capabilities to intelligently navigate web pages.
- 📥 **Immediate Download Detection**: Instantly halts LLM steps upon detecting file downloads and reports complete file path, name, and size.
- 🛡️ **Cloudflare & Security Challenge Detection**: Detects CAPTCHA and "Checking your browser" screens, waits intelligently, and stops gracefully on manual challenges.
- 🔒 **SSL & Certificate Fix**: Pre-configures SSL CA bundles (`certifi`) and disables default extension downloads to eliminate SSL verification errors.
- 🔁 **Resilient Retry Engine**: Selectively retries transient network errors using exponential backoff while immediately halting on non-retryable auth/prompt errors.
- ⏱️ **Event-Based Waiting**: Replaces arbitrary sleeps with network-idle and page-load stabilization events.
- 🧹 **Guaranteed Resource Cleanup**: Always kills browser processes cleanly, avoiding orphan Chromium instances even on Ctrl+C interrupts.
- 🌐 **Cross-Platform**: Full compatibility across macOS, Linux, and Windows.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    CLI["CLI / User Task Input\n(sys.argv or Interactive Prompt)"] --> ENV["Environment & SSL Setup\n(validate_environment, certifi)"]
    ENV --> CFG["Config Loader\n(get_config & .env)"]
    CFG --> RETRY["Retry & Resilience Engine\n(run_task_with_retry)"]
    
    subgraph Execution ["Agent Execution & Watchdog Loop"]
        RETRY --> AGENT["browser-use Agent\n(ChatGoogle LLM + Vision)"]
        AGENT --> SESS["BrowserSession\n(Playwright Chromium)"]
        SESS --> WEB["Target Web Site"]
        
        SESS -- Page Title / URL --> SEC["Cloudflare / CAPTCHA Watchdog"]
        SESS -- Disk / Session Downloads --> DL["Download Detection Engine"]
        
        SEC -- Interactive CAPTCHA --> STOP1["Graceful Stop (Halt Steps)"]
        DL -- File Verified on Disk --> STOP2["Early Stop & Report Path"]
    end
    
    STOP1 --> CLEANUP["Browser Teardown\n(finally: await session.kill)"]
    STOP2 --> CLEANUP
    CLEANUP --> OUT["Structured Task Result & Summary"]
```

### Component Breakdown

1. **Input & Validation Layer (`validate_environment`, `parse_task`)**:
   - Configures system SSL certificate bundles (`certifi`) to prevent HTTPS verification failures.
   - Validates `GOOGLE_API_KEY` before launching browser processes.
   - Parses CLI positional arguments or provides an interactive task prompt.

2. **Configuration Loader (`get_config`)**:
   - Parses settings (`HEADLESS`, `MAX_STEPS`, `GEMINI_MODEL`, `MAX_RETRIES`, `RETRY_DELAY`, `DOWNLOAD_DIR`) with sensible defaults.
   - Automatically prepares absolute download paths on disk.

3. **Resilience & Retry Engine (`run_task_with_retry`, `is_transient_error`)**:
   - Retries transient network/CDP failures using exponential backoff (`base_delay * 2^(attempt-1)`).
   - Immediately aborts on non-retryable authentication, permission, or invalid prompt errors.

4. **Event-Based Browser Controller (`BrowserSession`)**:
   - Launches Playwright Chromium with event-driven page load and network-idle wait parameters (`wait_for_network_idle_page_load_time`, `minimum_wait_page_load_time`).
   - Disables default extension fetching to avoid SSL cert download errors.

5. **Real-time Agent Watchdogs (`check_should_stop`)**:
   - **Download Detection Watchdog**: Monitors active downloads on disk and session watchdogs. Halts agent execution immediately upon download completion, avoiding extra LLM costs.
   - **Security Challenge Watchdog**: Detects Cloudflare and CAPTCHA screens (`"just a moment..."`, `"turnstile"`, etc.). Stops execution gracefully when manual interaction is required.

6. **Teardown & Structured Output (`main`)**:
   - Guaranteed resource teardown via `finally: await browser_session.kill()`, preventing orphan Chrome processes even on `Ctrl+C`.
   - Displays structured output including status, downloaded file metadata (path, size), and task summary.

---

## 📋 Prerequisites

- **Python**: 3.10 or higher (Python 3.11+ recommended)
- **Google Gemini API Key**: Get a free API key at [Google AI Studio](https://aistudio.google.com/apikey).

---

## 🚀 Setup & Installation

### 1. Clone or Open Workspace Directory
Navigate to the project directory:
```bash
cd /path/to/weba-gent
```

### 2. Create and Activate a Virtual Environment

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (Command Prompt / PowerShell):**
```cmd
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Dependencies
Install required packages from `requirements.txt`:
```bash
pip install -r requirements.txt
```

### 4. Install Chromium Browser
Install the Chromium browser required by `browser-use`:
```bash
playwright install chromium
```

---

## 🔑 Environment Configuration

Create or update `.env` in the root folder of the project:

```env
# Required
GOOGLE_API_KEY=your_actual_gemini_api_key_here

# Optional Configuration (Defaults shown)
HEADLESS=false
MAX_STEPS=30
GEMINI_MODEL=gemini-2.5-flash
MAX_RETRIES=3
RETRY_DELAY=2.0
DOWNLOAD_DIR=./downloads
```

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GOOGLE_API_KEY` | *(Required)* | Gemini API Key from Google AI Studio. |
| `HEADLESS` | `false` | Run browser in headless mode (`true` / `false`). |
| `MAX_STEPS` | `30` | Maximum steps the agent can take per task. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name to use for reasoning. |
| `MAX_RETRIES` | `3` | Maximum retry attempts on execution failure. |
| `RETRY_DELAY` | `2.0` | Initial retry delay in seconds (doubles per retry). |
| `DOWNLOAD_DIR` | `./downloads` | Directory path where downloaded files are saved and verified. |

---

## 🏃 Running the Agent

### Command Line Task Argument
Pass your task description directly as a CLI positional argument:

```bash
python dinamik_web_agent.py "Go to news.ycombinator.com and list top 3 stories"
```

### Interactive Prompt Mode
Omit the argument to run in interactive prompt mode:

```bash
python dinamik_web_agent.py
```
```text
What task would you like the agent to perform?
> Enter your task description here...
```

### Custom Configuration On-the-Fly
Override environment settings for a single run:

```bash
HEADLESS=true DOWNLOAD_DIR=./my_downloads python dinamik_web_agent.py "Download Python cheatsheet PDF"
```

---

## 📁 Project Structure

```
weba-gent/
├── dinamik_web_agent.py  # Main audited agent CLI
├── requirements.txt      # Python dependencies
├── .env                  # Environment variables & API keys
├── .gitignore            # Git ignore configuration
└── README.md             # Documentation & architecture guide
```
