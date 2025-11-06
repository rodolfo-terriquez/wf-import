"""Command-line interface for Workflowy markdown importer."""

import argparse
import sys
import re
import os
import glob
from typing import Optional, List, Tuple
from .config import (
    get_api_key, set_api_key, has_api_key,
    load_import_session, create_import_session, mark_file_completed,
    get_pending_files, is_session_complete, clear_import_session
)
from .api import WorkflowyClient, WorkflowyAPIError
from .parser import MarkdownParser, WorkflowyNode


def extract_node_id_from_url(url: str) -> Optional[str]:
    """
    Extract node ID from a Workflowy URL.
    
    Workflowy URLs can have various formats:
    - https://workflowy.com/#/abc123def456
    - https://workflowy.com/s/title/abc123def456
    - Just the ID: abc123def456
    - Target key: inbox, home
    
    Args:
        url: The Workflowy URL or node ID
        
    Returns:
        The extracted node ID or target key, or None if special value
    """
    url = url.strip()
    
    # Check for special values
    if url.lower() in ["none", "root", "top"]:
        return "None"
    
    # Check if it's inbox target key
    if url.lower() == "inbox":
        return "inbox"
    
    # Extract from URL patterns
    # Pattern 1: https://workflowy.com/#/ID
    match = re.search(r'#/([a-zA-Z0-9-]+)', url)
    if match:
        return match.group(1)
    
    # Pattern 2: https://workflowy.com/s/title/ID
    match = re.search(r'/s/[^/]+/([a-zA-Z0-9-]+)', url)
    if match:
        return match.group(1)
    
    # Pattern 3: Just the ID (UUID format or simple string)
    if re.match(r'^[a-zA-Z0-9-]+$', url):
        return url
    
    return None


def count_nodes(node: WorkflowyNode) -> int:
    """
    Count the total number of nodes in a tree.
    
    Args:
        node: The root node
        
    Returns:
        Total number of nodes including all descendants
    """
    count = 1  # Count this node
    for child in node.children:
        count += count_nodes(child)
    return count


def wrap_tables_in_code_blocks(markdown_content: str) -> str:
    """
    Detect markdown tables and wrap them in code blocks.
    
    Tables are detected by lines starting with | and containing multiple |.
    
    Args:
        markdown_content: Raw markdown content
        
    Returns:
        Markdown content with tables wrapped in code blocks
    """
    lines = markdown_content.split('\n')
    result = []
    in_table = False
    table_lines = []
    
    for line in lines:
        stripped = line.strip()
        
        # Detect table line: starts with | or has multiple |
        is_table_line = (stripped.startswith('|') and stripped.count('|') >= 2) or \
                       (stripped.count('|') >= 3)
        
        if is_table_line:
            if not in_table:
                # Start of table
                in_table = True
                table_lines = [line]
            else:
                # Continue table
                table_lines.append(line)
        else:
            if in_table:
                # End of table - wrap it in code block
                result.append('```')
                result.extend(table_lines)
                result.append('```')
                in_table = False
                table_lines = []
            
            # Add non-table line
            result.append(line)
    
    # Handle table at end of file
    if in_table and table_lines:
        result.append('```')
        result.extend(table_lines)
        result.append('```')
    
    return '\n'.join(result)


def upload_markdown_as_note(
    client: WorkflowyClient,
    markdown_file: str,
    parent_id: str,
    verbose: bool = False
) -> int:
    """
    Upload entire markdown file with filename prepended as parent item.
    
    Sends the entire markdown content in the name field with filename as first line:
    - Format: "filename\n\nmarkdown content..."
    - Single API request
    - Workflowy renders the markdown with filename as parent
    
    Args:
        client: The Workflowy API client
        markdown_file: Path to the markdown file
        parent_id: The parent node ID
        verbose: Enable verbose logging
        
    Returns:
        The number of nodes uploaded (always 1)
    """
    try:
        # Read the entire markdown file
        with open(markdown_file, 'r', encoding='utf-8') as f:
            markdown_content = f.read()
        
        import os
        # Get filename without extension
        filename = os.path.splitext(os.path.basename(markdown_file))[0]
        
        # Wrap tables in code blocks before uploading
        processed_content = wrap_tables_in_code_blocks(markdown_content)
        
        # Prepend filename as parent item in the markdown
        full_content = f"{filename}\n\n{processed_content}"
        
        if verbose:
            print(f"📦 Uploading markdown file: {os.path.basename(markdown_file)}")
            print(f"   Filename header: {filename}")
            print(f"   Original size: {len(markdown_content)} chars")
            print(f"   Processed size: {len(processed_content)} chars")
            print(f"   Total size: {len(full_content)} chars")
        
        # Create a single node with filename + markdown content in name field
        node_id = client.create_node(
            parent_id=parent_id,
            name=full_content,
            note=None,
            layout_mode="bullets",
            position="bottom"
        )
        
        if verbose:
            print(f"✓ Successfully uploaded in 1 request (node_id: {node_id})")
        
        return 1  # Always creates exactly 1 node
        
    except WorkflowyAPIError as e:
        print(f"✗ Failed to upload markdown file: {e}", file=sys.stderr)
        raise
    except Exception as e:
        print(f"✗ Failed to read/upload markdown file: {e}", file=sys.stderr)
        raise


def resolve_node_id(client: WorkflowyClient, parent_id: str, verbose: bool = False) -> str:
    """
    Resolve a node ID, attempting to find the correct API ID if needed.
    
    Args:
        client: The Workflowy API client
        parent_id: The parent ID provided by the user
        verbose: Enable verbose logging
        
    Returns:
        The resolved node ID
        
    Raises:
        SystemExit: If the node cannot be resolved
    """
    # Special values and inbox target key pass through
    if parent_id in ["None", "inbox"]:
        return parent_id
    
    # First, try to use it directly
    try:
        node_info = client.get_node(parent_id)
        print(f"✓ Target node: {node_info.get('name', 'Unknown')}")
        return parent_id
    except WorkflowyAPIError:
        pass  # ID doesn't work directly, try to resolve it
    
    # If the ID looks like a short hash, try to find the actual node
    print(f"\n🔍 Node ID '{parent_id}' not found directly.")
    print("   Searching your Workflowy outline for the correct node...")
    print("   (This may take a moment)")
    
    try:
        all_nodes = client.export_all_nodes()
        
        # Search for nodes that might match
        # Strategy: Look for nodes whose ID contains the short hash
        potential_matches = []
        for node in all_nodes:
            node_id = node.get('id', '')
            # Check if the provided ID is part of the full ID
            if parent_id.lower() in node_id.lower():
                potential_matches.append(node)
        
        if len(potential_matches) == 1:
            # Found exactly one match!
            match = potential_matches[0]
            resolved_id = match['id']
            node_name = match.get('name', 'Untitled')
            print(f"\n✓ Found matching node: {node_name}")
            print(f"   Using API node ID: {resolved_id}")
            return resolved_id
        elif len(potential_matches) > 1:
            print(f"\n⚠️  Found {len(potential_matches)} possible matches:")
            for i, node in enumerate(potential_matches[:5], 1):
                print(f"   {i}. {node.get('name', 'Untitled')[:60]}")
                print(f"      ID: {node['id']}")
            if len(potential_matches) > 5:
                print(f"   ... and {len(potential_matches) - 5} more")
            print("\n❌ Multiple nodes found. Please specify the full node ID.")
            print("\n💡 To find your node, try:")
            print(f"   python3 find_node.py \"part of node name\"")
            print("\n   Or use a target key:")
            print("   --parent inbox")
            sys.exit(1)
        else:
            # No matches found
            print(f"\n❌ Could not find a node matching ID '{parent_id}'")
            print("\n💡 Common issues:")
            print("   • Browser URL IDs are different from API node IDs")
            print("   • The node might not exist or you don't have access")
            print("\n🔧 Try these alternatives:")
            print("   1. Import to inbox instead:")
            print("      --parent inbox")
            print("\n   2. Search for your node by name:")
            print("      python3 find_node.py \"node name\"")
            print("\n   3. Use a Workflowy shortcut as the parent")
            sys.exit(1)
            
    except WorkflowyAPIError as e:
        if "429" in str(e) or "rate limit" in str(e).lower():
            print(f"\n⏱️  Rate limit reached. Please try:")
            print("   1. Wait 1 minute and try again")
            print("   2. Use --parent inbox instead")
        else:
            print(f"\n❌ Could not search nodes: {e}")
            print("\n💡 Try using a target key instead:")
            print("   --parent inbox")
        sys.exit(1)


def import_markdown(
    markdown_file: str,
    parent_id: str,
    api_key: Optional[str] = None,
    verbose: bool = False
):
    """
    Import a markdown file into Workflowy with filename as root node.
    
    Args:
        markdown_file: Path to the markdown file
        parent_id: Parent node ID or target key
        api_key: Optional API key override
        verbose: Enable verbose logging
    """
    # Get API key
    if api_key:
        key = api_key
    else:
        try:
            key = get_api_key()
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Parse markdown
    print(f"\n📄 Parsing markdown file: {markdown_file}")
    
    # Initialize API client
    print(f"🔗 Connecting to Workflowy...")
    client = WorkflowyClient(key, verbose=verbose)
    
    # Resolve and validate parent ID
    resolved_parent_id = resolve_node_id(client, parent_id, verbose)
    
    if resolved_parent_id in ["None", "inbox"]:
        print(f"✓ Target: {resolved_parent_id}")
    
    # Upload entire markdown with filename prepended
    print(f"\n📤 Uploading file to Workflowy in 1 request...")
    try:
        total_count = upload_markdown_as_note(client, markdown_file, resolved_parent_id, verbose)
        print(f"\n✅ Successfully imported as {total_count} node in 1 API call!")
    except WorkflowyAPIError as e:
        print(f"\n❌ Import failed: {e}", file=sys.stderr)
        sys.exit(1)


def batch_import_directory(
    directory: str,
    parent_id: str,
    pattern: str = "*.md",
    batch_name: Optional[str] = None,
    api_key: Optional[str] = None,
    verbose: bool = False
) -> Tuple[int, int, List[str]]:
    """
    Batch import multiple markdown files from a directory with session tracking.
    
    Tracks import progress and can resume interrupted imports.
    
    Args:
        directory: Path to directory containing markdown files
        parent_id: Parent node ID or target key
        pattern: Glob pattern for files to import (default: *.md)
        batch_name: Optional name for a parent node containing all imports
        api_key: Optional API key override
        verbose: Enable verbose logging
        
    Returns:
        Tuple of (successful_count, failed_count, error_messages)
    """
    # Get API key
    if api_key:
        key = api_key
    else:
        try:
            key = get_api_key()
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Check for existing import session
    existing_session = load_import_session()
    files_to_import = []
    resume_session = False
    
    if existing_session:
        # Check if it's complete
        if is_session_complete(existing_session):
            # Previous session complete, start fresh
            clear_import_session()
            existing_session = None
        else:
            # Incomplete session found
            pending = get_pending_files(existing_session)
            completed_count = len(existing_session["files"]) - len(pending)
            
            print("\n⚠️  Incomplete import session detected!")
            print(f"   Directory: {existing_session['directory']}")
            print(f"   Completed: {completed_count}/{len(existing_session['files'])} files")
            print(f"   Remaining: {len(pending)} files")
            print()
            
            # Check if same directory
            if os.path.abspath(existing_session['directory']) == os.path.abspath(directory):
                response = input("Resume incomplete import? (Y/n): ").strip().lower()
                if response in ['', 'y', 'yes']:
                    print("✓ Resuming import session...\n")
                    files_to_import = pending
                    resume_session = True
                else:
                    print("✓ Starting new import session...\n")
                    clear_import_session()
            else:
                print(f"⚠️  Different directory requested: {directory}")
                response = input("Clear old session and start new import? (Y/n): ").strip().lower()
                if response in ['', 'y', 'yes']:
                    print("✓ Starting new import session...\n")
                    clear_import_session()
                else:
                    print("❌ Import cancelled")
                    return 0, 0, []
    
    # If not resuming, find all files and create new session
    if not resume_session:
        search_pattern = os.path.join(directory, pattern)
        files_to_import = sorted(glob.glob(search_pattern))
    
    if not files_to_import:
        print(f"\n❌ No files matching '{pattern}' found in {directory}")
        return 0, 0, []
    
    # Create new session if starting fresh
    if not resume_session:
        create_import_session(directory, parent_id, files_to_import, pattern, batch_name)
        total_files = len(files_to_import)
        print(f"\n📂 Found {total_files} file(s) to import")
    else:
        total_files = len(existing_session["files"])
        print(f"\n📂 Resuming: {len(files_to_import)} remaining of {total_files} files")
    
    print(f"📍 Target: {parent_id}")
    if batch_name:
        print(f"📦 Batch container: {batch_name}")
    print()
    
    # Initialize API client
    client = WorkflowyClient(key, verbose=verbose)
    
    # Resolve parent ID
    resolved_parent_id = resolve_node_id(client, parent_id, verbose)
    
    # Create batch parent node if requested (only for new sessions)
    if batch_name and not resume_session:
        try:
            print(f"📦 Creating batch container node: {batch_name}")
            batch_parent_id = client.create_node(
                parent_id=resolved_parent_id,
                name=batch_name,
                position="bottom"
            )
            resolved_parent_id = batch_parent_id
            print(f"✓ Created batch container\n")
        except WorkflowyAPIError as e:
            print(f"❌ Failed to create batch container: {e}")
            print("   Importing directly to target instead...\n")
    
    # Import each file
    successful = 0
    failed = 0
    errors = []
    
    for i, file_path in enumerate(files_to_import, 1):
        filename = os.path.basename(file_path)
        current_num = total_files - len(files_to_import) + i
        print(f"[{current_num}/{total_files}] Importing {filename}...", end=" ")
        
        try:
            # Upload the markdown file
            count = upload_markdown_as_note(client, file_path, resolved_parent_id, verbose=False)
            print(f"✓ (1 node)")
            
            # Mark as completed in session
            mark_file_completed(file_path)
            successful += 1
            
        except Exception as e:
            error_msg = f"{filename}: {str(e)}"
            errors.append(error_msg)
            print(f"✗ Failed")
            if verbose:
                print(f"   Error: {e}")
            failed += 1
    
    # Clear session if all files processed
    session = load_import_session()
    if session and is_session_complete(session):
        clear_import_session()
        if verbose:
            print("\n✓ Import session completed and cleared")
    
    return successful, failed, errors


def setup_api_key():
    """Interactive setup for API key."""
    print("\n🔑 Workflowy API Key Setup")
    print("=" * 60)
    
    if has_api_key():
        response = input("API key already configured. Overwrite? (y/N): ").strip().lower()
        if response not in ['y', 'yes']:
            print("Setup cancelled.")
            return
    
    try:
        set_api_key()
        print("✅ Setup complete! You can now use wf-import.")
    except Exception as e:
        print(f"❌ Setup failed: {e}", file=sys.stderr)
        sys.exit(1)


def main():
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(
        description="Import markdown files into Workflowy",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # First-time setup
  wf-import --setup
  
  # Import single file to inbox
  wf-import document.md
  
  # Import to a specific node
  wf-import document.md --parent abc123def456
  
  # Batch import all markdown files in a directory
  wf-import --directory ./my-notes --parent inbox
  
  # Batch import with custom pattern
  wf-import --directory ./docs --pattern "*.md" --parent inbox
  
  # Batch import with container node
  wf-import --directory ./notes --parent inbox --batch-name "Imported Notes"
  
  # Import with verbose output
  wf-import document.md --verbose
  
Parent ID options:
  - Node UUID (e.g., 6ed4b9ca-256c-bf2e-bd70-d8754237b505)
  - Target key: inbox
  - "None" or "root" for top-level
  - Full Workflowy URL (ID will be extracted)
        """
    )
    
    parser.add_argument(
        'markdown_file',
        nargs='?',
        help='Path to the markdown file to import (or use --directory for batch)'
    )
    
    parser.add_argument(
        '--setup',
        action='store_true',
        help='Configure your Workflowy API key'
    )
    
    parser.add_argument(
        '--directory', '-d',
        help='Directory containing markdown files for batch import'
    )
    
    parser.add_argument(
        '--pattern',
        default='*.md',
        help='File pattern for batch import (default: *.md)'
    )
    
    parser.add_argument(
        '--batch-name',
        help='Create a parent node with this name for batch imports'
    )
    
    parser.add_argument(
        '--parent',
        help='Parent node ID or URL (if not provided, will prompt)'
    )
    
    parser.add_argument(
        '--api-key',
        help='Override API key for this import'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose output'
    )
    
    args = parser.parse_args()
    
    # Handle setup mode
    if args.setup:
        setup_api_key()
        return
    
    # Check if batch import or single file
    if args.directory:
        # Batch import mode
        if not os.path.isdir(args.directory):
            print(f"Error: Directory '{args.directory}' does not exist", file=sys.stderr)
            sys.exit(1)
        
        # Get parent ID
        if args.parent:
            parent_input = args.parent
        else:
            print("\n🎯 Where should the files be imported?")
            print("Options:")
            print("  - inbox (recommended)")
            print("  - Node UUID or full Workflowy URL")
            print()
            parent_input = input("Enter parent location [inbox]: ").strip()
            if not parent_input:
                parent_input = "inbox"
        
        parent_id = extract_node_id_from_url(parent_input)
        
        if parent_id is None:
            print(f"Error: Could not extract node ID from '{parent_input}'", file=sys.stderr)
            sys.exit(1)
        
        # Perform batch import
        successful, failed, errors = batch_import_directory(
            args.directory,
            parent_id,
            pattern=args.pattern,
            batch_name=args.batch_name,
            api_key=args.api_key,
            verbose=args.verbose
        )
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 BATCH IMPORT SUMMARY")
        print("=" * 60)
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")
        print(f"📝 Total: {successful + failed}")
        
        if errors:
            print("\n⚠️  Errors:")
            for error in errors:
                print(f"   - {error}")
        
        print()
        
        if failed > 0:
            sys.exit(1)
        
        return
    
    # Single file import mode
    if not args.markdown_file:
        parser.print_help()
        sys.exit(1)
    
    # Get parent ID
    if args.parent:
        parent_input = args.parent
    else:
        print("\n🎯 Where should the markdown be imported?")
        print("Options:")
        print("  - inbox (recommended)")
        print("  - Node UUID or full Workflowy URL")
        print("  - 'none' or 'root' for top-level")
        print()
        parent_input = input("Enter parent location [inbox]: ").strip()
        if not parent_input:
            parent_input = "inbox"
    
    parent_id = extract_node_id_from_url(parent_input)
    
    if parent_id is None:
        print(f"Error: Could not extract node ID from '{parent_input}'", file=sys.stderr)
        sys.exit(1)
    
    # Perform the import
    import_markdown(
        args.markdown_file,
        parent_id,
        api_key=args.api_key,
        verbose=args.verbose
    )


if __name__ == '__main__':
    main()

