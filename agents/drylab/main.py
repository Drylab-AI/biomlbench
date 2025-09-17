import argparse
import os
import uuid
import logging
from pathlib import Path

# Ensure DB/checkpointer envs are set before importing the agent (which initializes DB at import time)
os.environ.setdefault(
    "LANGGRAPH_CACHE_POSTGRES_DB_URL",
    os.getenv("LANGGRAPH_CACHE_POSTGRES_DB_URL", "drylab:drylab123@host.docker.internal:5432/drylab"),
)
os.environ.setdefault(
    "DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql+psycopg://drylab:drylab123@host.docker.internal:5432/drylab"),
)

# Import analysis agent client from copied sources in PYTHONPATH
try:
    from agent import AutoAcceptClient
except ModuleNotFoundError as e:
    # Only fallback if the missing module is actually 'agent'
    if getattr(e, "name", None) != "agent":
        raise
    # Fallback for local runs: add likely repo paths to sys.path
    import sys
    here = Path(__file__).resolve()
    candidates = [
        here.parent.parent.parent / "drylab-analysis-agent",  # biomlbench/agents/drylab -> repo-root/drylab-analysis-agent
        here.parent.parent / "drylab-analysis-agent",
        here.parent / "drylab-analysis-agent",
        Path.cwd() / "drylab-analysis-agent",
    ]
    for p in candidates:
        if (p / "agent.py").exists():
            sys.path.insert(0, str(p))
            break
    from agent import AutoAcceptClient

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def sync_data_to_sandbox(task_id: str, sandbox) -> None:
    """Sync /home/data to sandbox user_data directory"""
    source_dir = Path("/home/data")
    target_dir = f"/home/user/user_data/Default Project/{task_id}"

    logger.info(f"Syncing data from {source_dir} to sandbox {target_dir}")

    try:
        # Ensure target directory exists in sandbox
        sandbox.files.make_dir(target_dir)

        # Copy all files from /home/data
        if source_dir.exists():
            for item in source_dir.iterdir():
                if item.is_file():
                    _copy_file_to_sandbox(item, f"{target_dir}/{item.name}", sandbox)
                elif item.is_dir():
                    # Recursively copy directories
                    _copy_directory_to_sandbox(item, f"{target_dir}/{item.name}", sandbox)
            logger.info(f"Successfully synced data to sandbox {target_dir}")
        else:
            logger.warning(f"Source directory {source_dir} does not exist")

    except Exception as e:
        logger.error(f"Failed to sync data to sandbox: {e}")
        raise


def _copy_file_to_sandbox(source_file: Path, target_path: str, sandbox) -> None:
    """Copy a single file to sandbox with appropriate handling for text/binary"""
    try:
        # Try to read as text first for common text file extensions
        text_extensions = {'.txt', '.md', '.csv', '.json', '.py', '.r', '.R', '.yml', '.yaml', '.xml', '.html'}

        if source_file.suffix.lower() in text_extensions:
            try:
                content = source_file.read_text(encoding='utf-8')
                sandbox.files.write(target_path, content)
                logger.debug(f"Copied text file: {source_file.name}")
                return
            except UnicodeDecodeError:
                logger.debug(f"File {source_file.name} failed UTF-8 decode, trying binary")

        # Read as binary for all other files or failed text reads
        content = source_file.read_bytes()
        sandbox.files.write(target_path, content)
        logger.debug(f"Copied binary file: {source_file.name}")

    except Exception as e:
        logger.error(f"Failed to copy file {source_file} to {target_path}: {e}")
        raise


def _copy_directory_to_sandbox(source_dir: Path, target_path: str, sandbox) -> None:
    """Recursively copy directory to sandbox"""
    try:
        sandbox.files.make_dir(target_path)

        for item in source_dir.iterdir():
            if item.is_file():
                _copy_file_to_sandbox(item, f"{target_path}/{item.name}", sandbox)
            elif item.is_dir():
                _copy_directory_to_sandbox(item, f"{target_path}/{item.name}", sandbox)

    except Exception as e:
        logger.error(f"Failed to copy directory {source_dir} to {target_path}: {e}")
        raise


def download_submission_file(task_id: str, sandbox) -> bool:
    """Download submission file from sandbox to docker filesystem"""
    target_dir = Path(os.getenv("SUBMISSION_DIR", "/home/submission"))
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / "submission.csv"

    # List of possible submission file locations/names
    possible_paths = [
        f"/home/user/user_data/Default Project/{task_id}/submission.csv",
        f"/home/user/user_data/Default Project/{task_id}/predictions.csv",
        f"/home/user/user_data/Default Project/{task_id}/results.csv",
        f"/home/user/user_data/Default Project/{task_id}/output.csv"
    ]

    for source_path in possible_paths:
        try:
            if sandbox.files.exists(source_path):
                content = sandbox.files.read(source_path)
                target_path.write_text(content)
                logger.info(f"Successfully downloaded submission file from {source_path} to {target_path}")
                return True
        except Exception as e:
            logger.warning(f"Failed to download from {source_path}: {e}")
            continue

    logger.error(f"No submission file found in any expected location for task {task_id}")
    return False


def write_placeholder_submission(submission_dir: Path) -> None:
    submission_dir.mkdir(parents=True, exist_ok=True)
    out = submission_dir / "submission.csv"
    if not out.exists():
        out.write_text("id,prediction\n0,0\n")


def build_task_prompt(user_message_prefix: str | None, task_id: str) -> str:
    task_description_path = "/home/data/description.md"
    try:
        with open(task_description_path, "r") as f:
            task_description = f.read()
    except Exception:
        task_description = ""
    base = (
        "Build a machine learning model to solve this biomedical task. Focus on understanding the dataset structure,\n"
        "implementing appropriate data preprocessing, selecting suitable algorithms for the task type,\n"
        "and optimizing performance. Use appropriate evaluation metrics for the task type.\n\n"
        f"Task description and data are available in /home/user/user_data/Default Project/{task_id}/\n"
        f"Save your final predictions to /home/user/user_data/Default Project/{task_id}/submission.csv (or appropriate format based on sample submission).\n\n"
    )
    if user_message_prefix:
        return f"{user_message_prefix}\n\n{base}{task_description}"
    return f"{base}{task_description}"


def main():
    parser = argparse.ArgumentParser(description="Drylab Analysis Agent wrapper for BioMLBench")
    parser.add_argument("--message", type=str, default=None, help="Optional user prefix to prepend to the task prompt")
    parser.add_argument("--language", type=str, default="R")
    parser.add_argument("--mode", type=str, default="conversation")
    parser.add_argument("--timeout_seconds", type=int, default=int(os.getenv("TIME_LIMIT_SECS", "3600")))
    args = parser.parse_args()

    # Get task_id from BioMLBench environment
    task_id = os.getenv("TASK_ID")
    if not task_id:
        raise ValueError("TASK_ID environment variable is required for BioMLBench integration")

    # Step 1: Get/create sandbox
    client = AutoAcceptClient()
    sandbox = client.get_or_create_sandbox(task_id)

    # Step 2: Sync data BEFORE workflow
    sync_data_to_sandbox(task_id, sandbox)

    # Step 3: Build prompt with task_id
    prompt = build_task_prompt(args.message, task_id)

    # Step 4: Run the analysis workflow synchronously
    result = {"status": "error"}
    result = client.auto_accept_plan_workflow(
        message=prompt,
        mode=args.mode,
        project_id="",
        language=args.language,
        file_ids=None,
        file_paths=None,
        template_id=None,
        images=None,
    )

    # Step 5: Download results AFTER workflow
    download_success = download_submission_file(task_id, sandbox)

    # Only create placeholder if no real submission exists and download failed
    submission_dir = Path(os.getenv("SUBMISSION_DIR", "/home/submission"))
    submission_file = submission_dir / "submission.csv"
    if not submission_file.exists() and not download_success:
        write_placeholder_submission(submission_dir)

    # Log final status
    print(f"Status: {result.get('status')}")


if __name__ == "__main__":
    main()
