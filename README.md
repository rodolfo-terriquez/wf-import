# Workflowy Markdown Importer

A command-line tool to import markdown files into [Workflowy](https://workflowy.com) using the official Workflowy API.

## Features

- 📄 **Markdown to Workflowy**: Convert markdown files to Workflowy's hierarchical bullet structure
- 📂 **Batch Import**: Import entire directories of markdown files at once
- 🎨 **Preserve Formatting**: Maintains bold, italic, strikethrough, links, and inline code
- 📊 **Smart Conversion**: Handles headings, lists, code blocks, tables, and images
- 🔄 **Automatic Retry**: Built-in retry logic with exponential backoff for reliability
- 🎯 **Flexible Targeting**: Import to inbox or any specific node
- 🔒 **Secure**: API key stored securely in your home directory
- 📈 **Progress Tracking**: Real-time progress for batch imports with summary reports

## Installation

### From Source

1. Clone this repository:
```bash
git clone <repository-url>
cd wf-import
```

2. Install the package:
```bash
pip install -e .
```

Or install dependencies manually:
```bash
pip install -r requirements.txt
```

## Setup

Before importing, you need to configure your Workflowy API key.

### Get Your API Key

1. Visit [Workflowy API Reference](https://beta.workflowy.com/api-reference)
2. Click the **"Get API Key"** button
3. Copy your API key

### Configure the Tool

Run the setup command:
```bash
wf-import --setup
```

This will:
- Create a config directory at `~/.workflowy-import/`
- Prompt you for your API key
- Save it securely with restricted permissions

## Usage

### Basic Import

Import a markdown file to your inbox:
```bash
wf-import document.md
```

The tool will prompt you for the target location (defaults to "inbox").

### Import to Specific Location

Import to a specific target:
```bash
wf-import document.md --parent inbox
```

Import to a specific node using its UUID:
```bash
wf-import document.md --parent 6ed4b9ca-256c-bf2e-bd70-d8754237b505
```

Import using a Workflowy URL (automatically resolves to the correct node):
```bash
wf-import document.md --parent "https://workflowy.com/#/abc123def456"
```

The CLI will automatically:
- Extract the ID from the URL
- Verify it works with the API
- If not, search your outline to find the correct API node ID

Import to top-level (root):
```bash
wf-import document.md --parent none
```

### Verbose Mode

See detailed progress information:
```bash
wf-import document.md --verbose
```

### One-time API Key Override

Use a different API key without changing your config:
```bash
wf-import document.md --api-key YOUR_API_KEY
```

## Target Options

When specifying the `--parent` option, you can use:

1. **Target key**: `inbox` - your Workflowy inbox
2. **Node UUID**: The direct node identifier (e.g., `6ed4b9ca-256c-bf2e-bd70-d8754237b505`)
3. **Workflowy URLs**: Full URLs like `https://workflowy.com/#/abc123` (ID extracted automatically)

## Troubleshooting

### "Config file not found"

Run the setup command:
```bash
wf-import --setup
```

### "Authentication failed"

Your API key may be invalid or expired. Reconfigure it:
```bash
wf-import --setup
```

### Batch Importing

**Native batch import** for entire directories:

```bash
# Import all markdown files in a directory
python3 -m wf_import.cli --directory ./my-notes --parent inbox

# Import with custom file pattern
python3 -m wf_import.cli --directory ./docs --pattern "*.md" --parent inbox

# Create a container node for all imports
python3 -m wf_import.cli --directory ./notes --parent inbox --batch-name "Meeting Notes 2024"
```

## Configuration File

The configuration is stored at `~/.workflowy-import/config` in a simple format:
```
API_KEY=your_api_key_here
```

The file has restricted permissions (600) for security.

## Requirements

- Python 3.7 or higher
- `requests` library (for API calls)
- `mistletoe` library (for markdown parsing)

## License

MIT License

## Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

## Acknowledgments

- Built using the [Workflowy API](https://beta.workflowy.com/api-reference)
- Markdown parsing powered by [mistletoe](https://github.com/miyuchina/mistletoe)

## Support

For issues, questions, or suggestions:
- Check the troubleshooting section above
- Review the Workflowy API documentation
- Open an issue on the project repository