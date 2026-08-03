"""Production-quality minimal browser automation agent using browser-use and Gemini.

Fully audited with download detection, Cloudflare handling, SSL fix, graceful retries,
and event-based waiting.
"""

import argparse
import asyncio
import logging
import os
import sys
from typing import Any, Dict, List, Optional, Set, Tuple

import certifi
from dotenv import load_dotenv

# Fix SSL Certificate Verification Failures for browser-use and HTTP requests
os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()

# Custom SUCCESS logging level (Level 25)
SUCCESS_LEVEL_NUM = 25
logging.addLevelName(SUCCESS_LEVEL_NUM, "SUCCESS")


def log_success(self: logging.Logger, message: str, *args: Any, **kws: Any) -> None:
    if self.isEnabledFor(SUCCESS_LEVEL_NUM):
        self._log(SUCCESS_LEVEL_NUM, message, args, **kws)


logging.Logger.success = log_success  # type: ignore[attr-defined]

# Configure concise logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("weba_gent")

# Suppress verbose third-party loggers
for quiet_logger in ("google_genai", "urllib3", "cdp", "playwright", "httpx"):
    logging.getLogger(quiet_logger).setLevel(logging.WARNING)

# Keywords indicating security challenge or non-retryable failures
SECURITY_KEYWORDS = (
    "just a moment...",
    "checking your browser",
    "cloudflare",
    "attention required! | cloudflare",
    "verify you are human",
    "hcaptcha",
    "recaptcha",
    "turnstile",
    "challenge-running",
)

NON_RETRYABLE_ERRORS = (
    "api_key",
    "unauthenticated",
    "permissiondenied",
    "invalid_api_key",
    "401",
    "403",
)


def validate_environment() -> None:
    """Validate required environment variables before execution."""
    load_dotenv()
    if not os.getenv("GOOGLE_API_KEY"):
        logger.error(
            "GOOGLE_API_KEY environment variable is missing. "
            "Please create a '.env' file containing: GOOGLE_API_KEY=your_gemini_key\n"
            "Get a free API key at: https://aistudio.google.com/apikey"
        )
        sys.exit(1)


def get_config() -> Dict[str, Any]:
    """Load configuration settings from environment variables with sensible defaults."""
    download_dir = os.path.abspath(os.getenv("DOWNLOAD_DIR", "./downloads"))
    os.makedirs(download_dir, exist_ok=True)
    return {
        "headless": os.getenv("HEADLESS", "false").lower() in ("true", "1", "yes"),
        "max_steps": int(os.getenv("MAX_STEPS", "30")),
        "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        "max_retries": int(os.getenv("MAX_RETRIES", "3")),
        "retry_delay": float(os.getenv("RETRY_DELAY", "2.0")),
        "download_dir": download_dir,
    }


def get_downloaded_files(
    download_dir: str, initial_files: Set[str], session_downloads: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """Scan and verify all downloaded files from disk and browser session."""
    found_files = []
    seen_paths = set()

    # 1. Inspect disk directory
    if os.path.exists(download_dir):
        current_files = set(os.listdir(download_dir))
        for filename in sorted(current_files - initial_files):
            if filename.endswith((".crdownload", ".tmp")) or filename.startswith("."):
                continue
            path = os.path.abspath(os.path.join(download_dir, filename))
            if os.path.isfile(path) and path not in seen_paths:
                try:
                    size = os.path.getsize(path)
                    seen_paths.add(path)
                    found_files.append({"filename": filename, "path": path, "size_bytes": size, "status": "SUCCESS"})
                except OSError:
                    pass

    # 2. Inspect session downloads
    if session_downloads:
        for filepath in session_downloads:
            path = os.path.abspath(str(filepath))
            if os.path.isfile(path) and path not in seen_paths:
                filename = os.path.basename(path)
                try:
                    size = os.path.getsize(path)
                    seen_paths.add(path)
                    found_files.append({"filename": filename, "path": path, "size_bytes": size, "status": "SUCCESS"})
                except OSError:
                    pass

    return found_files


def is_transient_error(err: Exception) -> bool:
    """Check if an exception is transient and safe to retry."""
    if isinstance(err, KeyboardInterrupt):
        return False
    err_msg = str(err).lower()
    return not any(kw in err_msg for kw in NON_RETRYABLE_ERRORS)


async def run_task_with_retry(task: str, config: Dict[str, Any]) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Execute browser automation task with retries, early download stop, and Cloudflare detection."""
    from browser_use import Agent, BrowserSession, ChatGoogle

    max_retries = config["max_retries"]
    base_delay = config["retry_delay"]
    download_dir = config["download_dir"]
    initial_files = set(os.listdir(download_dir)) if os.path.exists(download_dir) else set()

    for attempt in range(1, max_retries + 1):
        logger.info(f"Starting task execution (Attempt {attempt}/{max_retries})...")

        # Event-based waiting & SSL extension fix configuration
        browser_session = BrowserSession(
            headless=config["headless"],
            downloads_path=download_dir,
            enable_default_extensions=False,  # Fix SSL cert error when downloading extensions
            wait_for_network_idle_page_load_time=0.5,
            minimum_wait_page_load_time=0.5,
            auto_download_pdfs=True,
        )

        agent_state: Dict[str, Any] = {"download_stop": False, "cloudflare_count": 0}

        async def check_should_stop() -> bool:
            """Stop agent early if download is completed or manual security check is required."""
            # 1. Early Download Detection
            session_files = getattr(browser_session, "downloaded_files", [])
            downloads = get_downloaded_files(download_dir, initial_files, session_files)
            if downloads:
                logger.success(f"Download detected! Halting further LLM steps. File: {downloads[0]['path']}")  # type: ignore[attr-defined]
                agent_state["download_stop"] = True
                return True

            # 2. Cloudflare / CAPTCHA Detection & Intelligent Wait
            try:
                title = (await browser_session.get_current_page_title() or "").lower()
                url = (await browser_session.get_current_page_url() or "").lower()
                if any(kw in title or kw in url for kw in SECURITY_KEYWORDS):
                    agent_state["cloudflare_count"] += 1
                    logger.warning(f"Security challenge (Cloudflare/CAPTCHA) detected on page: {url}")
                    if agent_state["cloudflare_count"] >= 2:
                        logger.error("Manual interaction required for security challenge. Stopping gracefully.")
                        return True
                else:
                    agent_state["cloudflare_count"] = 0
            except Exception:
                pass

            return False

        try:
            llm = ChatGoogle(model=config["model"])
            agent = Agent(
                task=task,
                llm=llm,
                browser_session=browser_session,
                use_vision=True,
                register_should_stop_callback=check_should_stop,
            )

            history = await agent.run(max_steps=config["max_steps"])

            session_files = getattr(browser_session, "downloaded_files", [])
            downloads = get_downloaded_files(download_dir, initial_files, session_files)
            final_result = history.final_result()

            if downloads:
                logger.success(f"Task completed with {len(downloads)} downloaded file(s).")  # type: ignore[attr-defined]
                return final_result or f"Successfully downloaded: {downloads[0]['path']}", downloads

            logger.success("Task execution finished.")  # type: ignore[attr-defined]
            return final_result, []

        except KeyboardInterrupt:
            logger.warning("Execution interrupted by user (Ctrl+C).")
            raise
        except Exception as err:
            if not is_transient_error(err):
                logger.error(f"Non-retryable failure encountered: {type(err).__name__}: {err}")
                raise

            logger.warning(f"Attempt {attempt}/{max_retries} failed: {type(err).__name__}: {err}")
            if attempt == max_retries:
                logger.error("Maximum retry attempts reached. Task failed.")
                raise

            delay = base_delay * (2 ** (attempt - 1))
            logger.info(f"Retrying transient failure in {delay:.1f} seconds...")
            await asyncio.sleep(delay)

        finally:
            try:
                await browser_session.kill()
                logger.info("Browser session closed cleanly.")
            except Exception as cleanup_err:
                logger.debug(f"Cleanup error: {cleanup_err}")

    return None, []


def parse_task() -> str:
    """Parse task input from command-line argument or interactive prompt."""
    parser = argparse.ArgumentParser(description="Browser automation agent powered by browser-use.")
    parser.add_argument(
        "task",
        nargs="?",
        type=str,
        help="Task description (if omitted, interactive prompt is used)",
    )
    args = parser.parse_args()

    if args.task:
        return args.task.strip()

    logger.info("No task argument passed via CLI. Launching interactive prompt...")
    prompt_text = "What task would you like the agent to perform?\n> "
    user_task = input(prompt_text).strip()

    if not user_task:
        default_task = "google.com'a gir ve 'browser use' aramasi yap"
        logger.info(f"No task entered. Using default task: '{default_task}'")
        return default_task

    return user_task


def main() -> None:
    """Cross-platform entry point for the agent CLI."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    validate_environment()
    config = get_config()
    task = parse_task()

    logger.info(f"Target task: '{task}'")
    logger.info(
        f"Settings: model='{config['model']}', headless={config['headless']}, "
        f"max_steps={config['max_steps']}, download_dir='{config['download_dir']}'"
    )

    try:
        result, downloads = asyncio.run(run_task_with_retry(task, config))

        print("\n" + "=" * 20 + " TASK RESULT " + "=" * 20)
        if downloads:
            print("STATUS: DOWNLOAD_COMPLETED")
            for idx, df in enumerate(downloads, 1):
                print(f"File {idx}: {df['filename']}")
                print(f"Path:   {df['path']}")
                print(f"Size:   {df['size_bytes']} bytes")
        print("\nSUMMARY:")
        print(result if result else "(No text result produced)")
        print("=" * 53 + "\n")

    except KeyboardInterrupt:
        logger.warning("Operation aborted by user.")
        sys.exit(130)
    except Exception as exc:
        logger.error(f"Task failed fatally: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()