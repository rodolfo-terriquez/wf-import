"""Markdown parser to convert markdown files to Workflowy node hierarchy."""

import os
from typing import List, Dict, Any, Optional
import mistletoe
from mistletoe import Document
from mistletoe.block_token import (
    Heading, Paragraph, List as MarkdownList, ListItem,
    BlockCode, Quote, ThematicBreak, Table
)
from mistletoe.span_token import (
    RawText, Strong, Emphasis, InlineCode, Link, Image,
    Strikethrough, LineBreak
)


class WorkflowyNode:
    """Represents a node in the Workflowy hierarchy."""
    
    def __init__(
        self,
        name: str,
        note: Optional[str] = None,
        layout_mode: str = "bullets",
        children: Optional[List['WorkflowyNode']] = None
    ):
        """
        Initialize a Workflowy node.
        
        Args:
            name: The main text content
            note: Optional note content
            layout_mode: Display mode (bullets, todo, h1, h2, h3)
            children: List of child nodes
        """
        self.name = name
        self.note = note
        self.layout_mode = layout_mode
        self.children = children or []
    
    def add_child(self, child: 'WorkflowyNode'):
        """Add a child node."""
        self.children.append(child)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert the node to a dictionary format for API submission.
        
        This creates a nested structure that can be sent in a single API request,
        allowing the entire tree to be created at once instead of node-by-node.
        
        Returns:
            Dictionary representation with nested children
        """
        result = {
            "name": self.name
        }
        
        # Add optional fields only if they're set
        if self.note:
            result["note"] = self.note
        
        if self.layout_mode and self.layout_mode != "bullets":
            result["layoutMode"] = self.layout_mode
        
        # Recursively convert children
        if self.children:
            result["children"] = [child.to_dict() for child in self.children]
        
        return result
    
    def __repr__(self):
        return f"WorkflowyNode(name={self.name[:30]}..., children={len(self.children)})"


class MarkdownParser:
    """Parser to convert markdown to Workflowy nodes."""
    
    def __init__(self, markdown_file: str, verbose: bool = False):
        """
        Initialize the parser.
        
        Args:
            markdown_file: Path to the markdown file
            verbose: Enable verbose logging
        """
        self.markdown_file = markdown_file
        self.verbose = verbose
        self.warnings = []
    
    def _log(self, message: str):
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(f"[Parser] {message}")
    
    def _warn(self, message: str):
        """Log a warning."""
        self.warnings.append(message)
        if self.verbose:
            print(f"[Warning] {message}")
    
    def _render_span_token(self, token) -> str:
        """
        Render a span token to text with Workflowy formatting.
        
        Args:
            token: The span token to render
            
        Returns:
            Rendered text
        """
        if isinstance(token, RawText):
            return token.content
        elif isinstance(token, Strong):
            # Bold: **text**
            content = ''.join(self._render_span_token(child) for child in token.children)
            return f"**{content}**"
        elif isinstance(token, Emphasis):
            # Italic: *text*
            content = ''.join(self._render_span_token(child) for child in token.children)
            return f"*{content}*"
        elif isinstance(token, Strikethrough):
            # Strikethrough: ~~text~~
            content = ''.join(self._render_span_token(child) for child in token.children)
            return f"~~{content}~~"
        elif isinstance(token, InlineCode):
            # Inline code: `code`
            return f"`{token.children[0].content}`"
        elif isinstance(token, Link):
            # Link: [text](url)
            text = ''.join(self._render_span_token(child) for child in token.children)
            return f"[{text}]({token.target})"
        elif isinstance(token, Image):
            # Image: convert to text link
            alt_text = ''.join(self._render_span_token(child) for child in token.children)
            self._warn(f"Image converted to text: {alt_text}")
            return f"[Image: {alt_text}]({token.target})"
        elif isinstance(token, LineBreak):
            return " "
        else:
            # Fallback: try to get children
            if hasattr(token, 'children'):
                return ''.join(self._render_span_token(child) for child in token.children)
            elif hasattr(token, 'content'):
                return token.content
            return str(token)
    
    def _render_inline_content(self, token) -> str:
        """
        Render the inline content of a token.
        
        Args:
            token: The token to render
            
        Returns:
            Rendered text
        """
        if hasattr(token, 'children'):
            return ''.join(self._render_span_token(child) for child in token.children)
        return str(token)
    
    def _parse_list_item(self, item: ListItem) -> WorkflowyNode:
        """
        Parse a list item into a Workflowy node.
        
        Args:
            item: The list item to parse
            
        Returns:
            A WorkflowyNode
        """
        content_parts = []
        child_nodes = []
        
        for child in item.children:
            if isinstance(child, Paragraph):
                text = self._render_inline_content(child)
                content_parts.append(text)
            elif isinstance(child, MarkdownList):
                # Nested list becomes child nodes
                for nested_item in child.children:
                    child_node = self._parse_list_item(nested_item)
                    child_nodes.append(child_node)
            else:
                # Other block elements
                text = self._render_inline_content(child)
                if text.strip():
                    content_parts.append(text)
        
        name = ' '.join(content_parts).strip()
        if not name:
            name = "(empty)"
        
        node = WorkflowyNode(name=name, children=child_nodes)
        return node
    
    def _handle_table(self, table: Table) -> WorkflowyNode:
        """
        Convert a table to nested bullet lists.
        
        Args:
            table: The table token
            
        Returns:
            A WorkflowyNode representing the table
        """
        self._warn("Table converted to nested lists")
        
        table_node = WorkflowyNode(name="[Table]")
        
        # Process header
        if hasattr(table, 'header') and table.header:
            header_node = WorkflowyNode(name="Headers")
            for cell in table.header.children:
                cell_text = self._render_inline_content(cell)
                header_node.add_child(WorkflowyNode(name=cell_text))
            table_node.add_child(header_node)
        
        # Process rows
        if hasattr(table, 'children'):
            for i, row in enumerate(table.children):
                if hasattr(row, 'children'):
                    row_node = WorkflowyNode(name=f"Row {i + 1}")
                    for cell in row.children:
                        cell_text = self._render_inline_content(cell)
                        row_node.add_child(WorkflowyNode(name=cell_text))
                    table_node.add_child(row_node)
        
        return table_node
    
    def _handle_code_block(self, code: BlockCode) -> WorkflowyNode:
        """
        Convert a code block to a Workflowy node.
        
        Args:
            code: The code block token
            
        Returns:
            A WorkflowyNode representing the code block
        """
        language = code.language if hasattr(code, 'language') and code.language else "code"
        code_text = code.children[0].content if code.children else ""
        
        # Create parent node with language
        code_node = WorkflowyNode(name=f"[Code: {language}]")
        
        # Add each line as a child for better readability
        lines = code_text.strip().split('\n')
        if len(lines) <= 3:
            # Short code: put it all in the name
            code_node.name = f"[Code: {language}] {code_text.strip()}"
        else:
            # Long code: use note or split into lines
            for line in lines:
                if line.strip():
                    code_node.add_child(WorkflowyNode(name=line))
        
        return code_node
    
    def _parse_block_token(self, token, current_level: int = 0) -> List[WorkflowyNode]:
        """
        Parse a block token into Workflowy nodes.
        
        Args:
            token: The block token to parse
            current_level: Current heading level for context
            
        Returns:
            List of WorkflowyNode objects
        """
        nodes = []
        
        if isinstance(token, Heading):
            # Headings become parent nodes with h1/h2/h3 layout
            text = self._render_inline_content(token)
            layout_mode = f"h{token.level}" if token.level <= 3 else "bullets"
            node = WorkflowyNode(name=text, layout_mode=layout_mode)
            nodes.append(node)
            
        elif isinstance(token, Paragraph):
            # Paragraphs become single nodes
            text = self._render_inline_content(token)
            if text.strip():
                node = WorkflowyNode(name=text)
                nodes.append(node)
        
        elif isinstance(token, MarkdownList):
            # Lists map directly to Workflowy bullets
            for item in token.children:
                node = self._parse_list_item(item)
                nodes.append(node)
        
        elif isinstance(token, BlockCode):
            # Code blocks
            node = self._handle_code_block(token)
            nodes.append(node)
        
        elif isinstance(token, Table):
            # Tables
            node = self._handle_table(token)
            nodes.append(node)
        
        elif isinstance(token, Quote):
            # Blockquotes
            quote_node = WorkflowyNode(name="[Quote]")
            for child in token.children:
                child_nodes = self._parse_block_token(child, current_level)
                quote_node.children.extend(child_nodes)
            nodes.append(quote_node)
        
        elif isinstance(token, ThematicBreak):
            # Horizontal rules
            nodes.append(WorkflowyNode(name="---"))
        
        return nodes
    
    def parse(self) -> WorkflowyNode:
        """
        Parse the markdown file and return the root node.
        
        Returns:
            The root WorkflowyNode containing the document structure
        """
        self._log(f"Parsing markdown file: {self.markdown_file}")
        
        # Read the markdown file
        with open(self.markdown_file, 'r', encoding='utf-8') as f:
            markdown_content = f.read()
        
        # Parse with mistletoe
        doc = Document(markdown_content)
        
        # Use the filename (without extension) as the root node name
        root_name = os.path.splitext(os.path.basename(self.markdown_file))[0]
        
        # Parse all content from the markdown file (including any H1 headings)
        children_to_parse = doc.children
        
        self._log(f"Root node: {root_name}")
        
        # Create the root node
        root = WorkflowyNode(name=root_name)
        
        # Parse all children as flat siblings under the root
        # Only explicitly nested content (like list items) will be indented
        for token in children_to_parse:
            if isinstance(token, Heading):
                # Headings become regular nodes with layout mode
                text = self._render_inline_content(token)
                layout_mode = f"h{token.level}" if token.level <= 3 else "bullets"
                heading_node = WorkflowyNode(name=text, layout_mode=layout_mode)
                root.add_child(heading_node)
            else:
                # All other content becomes sibling nodes under root
                nodes = self._parse_block_token(token)
                for node in nodes:
                    root.add_child(node)
        
        if self.warnings:
            self._log(f"Parsing complete with {len(self.warnings)} warnings")
        else:
            self._log("Parsing complete")
        
        return root

