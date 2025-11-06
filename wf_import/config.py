"""Configuration management for Workflowy API key and import tracking."""

import os
import json
from pathlib import Path


CONFIG_DIR = Path.home() / ".workflowy-import"
CONFIG_FILE = CONFIG_DIR / "config"
IMPORT_TRACKING_FILE = CONFIG_DIR / "import_session.json"


def ensure_config_dir():
    """Ensure the config directory exists."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def get_api_key():
    """
    Read the API key from the config file.
    
    Returns:
        str: The API key
        
    Raises:
        ValueError: If the API key is not found in the config file
    """
    if not CONFIG_FILE.exists():
        raise ValueError(
            f"Config file not found at {CONFIG_FILE}. "
            "Please run 'wf-import --setup' to configure your API key."
        )
    
    with open(CONFIG_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("API_KEY="):
                api_key = line.split("=", 1)[1].strip()
                if api_key:
                    return api_key
    
    raise ValueError(
        f"API_KEY not found in {CONFIG_FILE}. "
        "Please run 'wf-import --setup' to configure your API key."
    )


def set_api_key(api_key=None):
    """
    Save the API key to the config file.
    
    Args:
        api_key: Optional API key. If not provided, will prompt the user.
        
    Returns:
        str: The saved API key
    """
    ensure_config_dir()
    
    if api_key is None:
        print("\nWorkflowy API Key Setup")
        print("=" * 50)
        print("To get your API key:")
        print("1. Visit https://beta.workflowy.com/api-reference")
        print("2. Click 'Get API Key' button")
        print("3. Copy your API key")
        print()
        api_key = input("Enter your Workflowy API key: ").strip()
    
    if not api_key:
        raise ValueError("API key cannot be empty")
    
    with open(CONFIG_FILE, "w") as f:
        f.write(f"API_KEY={api_key}\n")
    
    # Set restrictive permissions on the config file
    os.chmod(CONFIG_FILE, 0o600)
    
    print(f"\nAPI key saved to {CONFIG_FILE}")
    return api_key


def has_api_key():
    """Check if an API key is configured."""
    try:
        get_api_key()
        return True
    except ValueError:
        return False


# Import session tracking functions

def load_import_session():
    """
    Load the current import session from disk.
    
    Returns:
        dict or None: Session data with structure:
            {
                "directory": "/path/to/dir",
                "parent_id": "inbox",
                "pattern": "*.md",
                "batch_name": "optional",
                "files": [
                    {"path": "file1.md", "status": "completed"},
                    {"path": "file2.md", "status": "pending"},
                    ...
                ]
            }
    """
    if not IMPORT_TRACKING_FILE.exists():
        return None
    
    try:
        with open(IMPORT_TRACKING_FILE, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_import_session(session_data):
    """
    Save import session to disk.
    
    Args:
        session_data: Session dictionary with directory, parent_id, and files list
    """
    ensure_config_dir()
    with open(IMPORT_TRACKING_FILE, 'w') as f:
        json.dump(session_data, f, indent=2)


def create_import_session(directory, parent_id, files, pattern="*.md", batch_name=None):
    """
    Create a new import session with all files marked as pending.
    
    Args:
        directory: Directory path being imported
        parent_id: Workflowy parent node ID
        files: List of file paths to import
        pattern: File pattern used for filtering
        batch_name: Optional batch container name
        
    Returns:
        dict: Session data
    """
    session_data = {
        "directory": str(directory),
        "parent_id": parent_id,
        "pattern": pattern,
        "batch_name": batch_name,
        "files": [{"path": str(f), "status": "pending"} for f in files]
    }
    save_import_session(session_data)
    return session_data


def mark_file_completed(file_path):
    """
    Mark a file as successfully uploaded.
    
    Args:
        file_path: Path to the file that was uploaded
    """
    session = load_import_session()
    if session:
        for file_entry in session["files"]:
            if file_entry["path"] == str(file_path):
                file_entry["status"] = "completed"
                break
        save_import_session(session)


def get_pending_files(session):
    """
    Get list of pending files from session.
    
    Args:
        session: Session data dict
        
    Returns:
        list: List of file paths with status="pending"
    """
    if not session:
        return []
    return [f["path"] for f in session["files"] if f["status"] == "pending"]


def is_session_complete(session):
    """
    Check if all files in session have been imported.
    
    Args:
        session: Session data dict
        
    Returns:
        bool: True if all files are completed
    """
    if not session:
        return True
    return all(f["status"] == "completed" for f in session["files"])


def clear_import_session():
    """Delete the import session file."""
    if IMPORT_TRACKING_FILE.exists():
        IMPORT_TRACKING_FILE.unlink()

