"""Workflowy API client with retry logic."""

import time
import requests
from typing import Optional, Dict, Any, List


BASE_URL = "https://workflowy.com/api/v1"


class WorkflowyAPIError(Exception):
    """Exception raised for Workflowy API errors."""
    pass


class WorkflowyClient:
    """Client for interacting with the Workflowy API."""
    
    def __init__(self, api_key: str, verbose: bool = False):
        """
        Initialize the Workflowy API client.
        
        Args:
            api_key: The Workflowy API key
            verbose: Enable verbose logging
        """
        self.api_key = api_key
        self.verbose = verbose
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        })
        self.last_request_time = 0  # Track last request time for rate limiting
    
    def _log(self, message: str):
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(f"[API] {message}")
    
    def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """
        Make an API request with retry logic and rate limiting.
        
        Rate limit: Maximum 1 request per second (enforced automatically).
        
        Args:
            method: HTTP method (GET, POST, DELETE)
            endpoint: API endpoint
            data: JSON data for the request body
            params: Query parameters
            max_retries: Maximum number of retry attempts
            
        Returns:
            The JSON response from the API
            
        Raises:
            WorkflowyAPIError: If the request fails after all retries
        """
        url = f"{BASE_URL}/{endpoint}"
        
        # Rate limiting: ensure at least 1 second between requests
        current_time = time.time()
        time_since_last_request = current_time - self.last_request_time
        if time_since_last_request < 1.0:
            sleep_time = 1.0 - time_since_last_request
            self._log(f"Rate limiting: sleeping {sleep_time:.2f}s")
            time.sleep(sleep_time)
        
        # Update last request time
        self.last_request_time = time.time()
        
        for attempt in range(max_retries):
            try:
                self._log(f"{method} {url} (attempt {attempt + 1}/{max_retries})")
                
                if method == "GET":
                    response = self.session.get(url, params=params)
                elif method == "POST":
                    response = self.session.post(url, json=data)
                elif method == "DELETE":
                    response = self.session.delete(url)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")
                
                # Check if the request was successful
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 201:
                    return response.json()
                elif response.status_code == 401:
                    raise WorkflowyAPIError(
                        "Authentication failed. Please check your API key."
                    )
                elif response.status_code == 429:
                    # Rate limit exceeded
                    self._log("Rate limit exceeded, waiting before retry...")
                    if attempt < max_retries - 1:
                        time.sleep(2 ** attempt)  # Exponential backoff
                        continue
                    else:
                        raise WorkflowyAPIError(
                            "Rate limit exceeded. Please try again later."
                        )
                else:
                    # Other error
                    error_msg = f"API request failed with status {response.status_code}"
                    try:
                        error_data = response.json()
                        error_msg += f": {error_data}"
                    except:
                        error_msg += f": {response.text}"
                    
                    if attempt < max_retries - 1:
                        self._log(f"{error_msg}, retrying...")
                        time.sleep(2 ** attempt)  # Exponential backoff: 1s, 2s, 4s
                        continue
                    else:
                        raise WorkflowyAPIError(error_msg)
                        
            except requests.RequestException as e:
                if attempt < max_retries - 1:
                    self._log(f"Network error: {e}, retrying...")
                    time.sleep(2 ** attempt)
                    continue
                else:
                    raise WorkflowyAPIError(f"Network error: {e}")
        
        raise WorkflowyAPIError("Request failed after all retries")
    
    def create_node(
        self,
        parent_id: str,
        name: str,
        note: Optional[str] = None,
        layout_mode: str = "bullets",
        position: str = "bottom"
    ) -> str:
        """
        Create a new node in Workflowy.
        
        Args:
            parent_id: Parent node ID, target key (e.g., "inbox"), or "None"
            name: The text content of the node (required)
            note: Optional note content
            layout_mode: Display mode ("bullets", "todo", "h1", "h2", "h3")
            position: Where to place the node ("top" or "bottom")
            
        Returns:
            The ID of the created node
            
        Raises:
            WorkflowyAPIError: If the node creation fails
        """
        data = {
            "parent_id": parent_id,
            "name": name,
            "position": position
        }
        
        if note:
            data["note"] = note
        
        if layout_mode != "bullets":
            data["layoutMode"] = layout_mode
        
        self._log(f"Creating node: {name[:50]}...")
        
        response = self._make_request("POST", "nodes", data=data)
        
        if "item_id" not in response:
            raise WorkflowyAPIError("No item_id in create node response")
        
        return response["item_id"]
    
    def get_node(self, node_id: str) -> Dict[str, Any]:
        """
        Retrieve a node from Workflowy.
        
        Args:
            node_id: The ID of the node to retrieve
            
        Returns:
            The node data
            
        Raises:
            WorkflowyAPIError: If the node retrieval fails
        """
        self._log(f"Retrieving node: {node_id}")
        response = self._make_request("GET", f"nodes/{node_id}")
        
        if "node" not in response:
            raise WorkflowyAPIError("No node in get node response")
        
        return response["node"]
    
    def list_nodes(self, parent_id: str) -> list:
        """
        List child nodes of a parent.
        
        Args:
            parent_id: Parent node ID or target key
            
        Returns:
            List of child nodes
            
        Raises:
            WorkflowyAPIError: If the listing fails
        """
        self._log(f"Listing nodes for parent: {parent_id}")
        response = self._make_request("GET", "nodes", params={"parent_id": parent_id})
        
        if "nodes" not in response:
            raise WorkflowyAPIError("No nodes in list nodes response")
        
        return response["nodes"]
    
    def get_targets(self) -> list:
        """
        Get available targets (shortcuts and system targets).
        
        Returns:
            List of available targets
            
        Raises:
            WorkflowyAPIError: If the request fails
        """
        self._log("Retrieving targets")
        response = self._make_request("GET", "targets")
        
        if "targets" not in response:
            raise WorkflowyAPIError("No targets in response")
        
        return response["targets"]
    
    def export_all_nodes(self) -> list:
        """
        Export all user's nodes as a flat list.
        
        WARNING: This endpoint has a rate limit of 1 request per minute.
        
        Returns:
            List of all nodes with parent_id information
            
        Raises:
            WorkflowyAPIError: If the export fails
        """
        self._log("Exporting all nodes (rate limited: 1/minute)")
        response = self._make_request("GET", "nodes-export")
        
        if "nodes" not in response:
            raise WorkflowyAPIError("No nodes in export response")
        
        return response["nodes"]
    
    def verify_node_exists(self, node_id: str) -> bool:
        """
        Verify if a node ID exists and is accessible.
        
        Args:
            node_id: The node ID to verify
            
        Returns:
            True if the node exists, False otherwise
        """
        try:
            self.get_node(node_id)
            return True
        except WorkflowyAPIError:
            return False
    
    def create_node_with_children(
        self,
        node_data: Dict[str, Any],
        parent_id: str,
        position: str = "bottom"
    ) -> str:
        """
        Create a node with all its children in a SINGLE API request.
        
        Sends the entire node tree structure (including all nested children)
        in one POST request to the Workflowy API.
        
        Args:
            node_data: Dictionary containing node data with structure:
                {
                    "name": "Node name",
                    "note": "Optional note",  
                    "layoutMode": "bullets",  # or "h1", "h2", "h3", "todo"
                    "children": [...]  # Optional list of child node data (nested)
                }
            parent_id: Parent node ID
            position: Where to place the node ("top" or "bottom")
            
        Returns:
            The created node ID
            
        Raises:
            WorkflowyAPIError: If the creation fails
        """
        # Build the request data with the entire tree structure
        data = {
            "parent_id": parent_id,
            "position": position,
            **node_data  # This includes name, note, layoutMode, and children (nested)
        }
        
        node_name = node_data.get("name", "")
        child_count = len(node_data.get("children", []))
        self._log(f"Creating node with {child_count} children in single request: {node_name[:50]}...")
        
        response = self._make_request("POST", "nodes", data=data)
        
        if "item_id" not in response:
            raise WorkflowyAPIError("No item_id in create node response")
        
        return response["item_id"]

