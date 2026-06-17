import requests
import os
import json
from typing import Dict, Any, Optional, List
import time # Import time for sleep

class KinchiAPIClient:
    """
    A production-ready client for the KINCHI PROCESS API.
    Handles OIDC authentication via Keycloak and provides access to API resources.
    """
    def __init__(self, base_url: str = "https://api.dev.kinchi.actihosting.de/api"):
        self.base_url = base_url.rstrip('/')        
        self.auth_url = "https://keycloak.dev.kinchi.actihosting.de/realms/kinchi/protocol/openid-connect/token"
        self.session = requests.Session()

    def login(self, identifier: str, password: str, timeout: int = 30) -> str:
        """Exchanges credentials for an OIDC Access Token."""
        print(f"\n--- AUTHENTICATION REQUEST ---")
        payload = {
            "grant_type": "password",
            "client_id": "idm",
            "username": identifier,
            "password": password,
            "scope": "openid"
        }
        print(f"URL: {self.auth_url}")
        print(f"Payload: {{'grant_type': 'password', 'client_id': 'idm', 'username': '{identifier}', 'password': '***', 'scope': 'openid'}}")

        try:
            response = self.session.post(self.auth_url, data=payload, timeout=timeout)
        except requests.exceptions.RequestException as e:
            print(f"❌ Authentication Request Failed: {e}")
            raise

        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text}")
        response.raise_for_status()
        
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        return token

    def _request(self, method: str, endpoint: str, timeout: int = 30, params: Optional[Dict] = None, **kwargs) -> Any:
        """Internal helper for all API requests."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        
        print(f"\n--- API REQUEST: {method} ---")
        print(f"URL: {url}")
        if params:
            print(f"Params: {params}")
        if 'json' in kwargs:
            print(f"Body: {json.dumps(kwargs['json'], indent=2)}")
        if 'files' in kwargs:
            print(f"Files: {list(kwargs['files'].keys())}")
        
        # Show masked Authorization header for debugging
        auth_header = self.session.headers.get("Authorization", "No Token Found")
        masked_auth = f"{auth_header[:15]}..." if auth_header != "No Token Found" else auth_header
        print(f"Headers: {{'Authorization': '{masked_auth}'}}")

        try:
            response = self.session.request(method, url, timeout=timeout, params=params, **kwargs)
        except requests.exceptions.Timeout:
            print(f"❌ Request Timed Out after {timeout}s: {method} {url}")
            raise
        except requests.exceptions.RequestException as e:
            print(f"❌ Connection Error: {e}")
            raise
        
        print(f"Status Code: {response.status_code}")
        # We don't print binary response content to avoid cluttering the log
        if "application/json" in response.headers.get("Content-Type", ""):
            print(f"Response Body: {response.text}")

        if response.status_code >= 400:
            print(f"❌ API Error Response ({response.status_code}): {response.text}")

        response.raise_for_status()
        return self._extract_data(response.json())

    def _extract_data(self, response_json: Any) -> Any:
        """
        Recursively flattens Strapi v4 'data' and 'attributes' envelopes.
        This makes the API feel like a standard REST API.
        """
        if isinstance(response_json, list):
            return [self._extract_data(item) for item in response_json]
        
        if isinstance(response_json, dict) and "attributes" in response_json:
            # Merge attributes into the top level
            attrs = response_json.pop("attributes")
            response_json.update(attrs)
            # Recursively clean the new top-level keys
            for key, value in response_json.items():
                response_json[key] = self._extract_data(value)
            return response_json

        if isinstance(response_json, dict) and "data" in response_json:
            return self._extract_data(response_json["data"])
            
        return response_json

    def upload_file(self, file_path: str) -> int:
        """
        Uploads a raw file to the Strapi Media Library.
        Returns the ID of the uploaded file.
        """
        with open(file_path, 'rb') as f:
            files = {'files': f}
            # Using _request ensures centralized logging and unified data extraction
            result = self._request("POST", "upload", files=files)
            return result[0]['id']

    def create_document_record(self, file_id: int, directory_id: int) -> Any:
        """Links an uploaded file ID to a Directory in the documents collection."""
        payload = {
            "data": {
                "file": [file_id],
                "directory": directory_id
            }
        }
        return self._request("POST", "documents", json=payload)

    def update_resource(self, collection: str, resource_id: int, data: Dict[str, Any]) -> Any:
        """Generic PUT update for any collection (tasks, projects, etc)."""
        payload = {"data": data}
        return self._request("PUT", f"{collection}/{resource_id}", json=payload)

    def upload_and_create_document(self, file_path: str, directory_id: int) -> int:
        """
        High-level routine to:
        1. Upload a physical file to the Media Library.
        2. Create a Document record linking that file to a specific Directory.
        Returns the ID of the new Document record.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        media_id = self.upload_file(file_path)
        doc_record = self.create_document_record(media_id, directory_id)
        return doc_record.get('id')

    def verify_and_push_to_directory(self, file_path: str, directory_id: int) -> int:
        """Specific routine to push a file to a specific Directory ID."""
        print(f"\n--- VERIFYING DIRECTORY {directory_id} BEFORE UPLOAD ---")
        # Step 1 & 2: Get directories and find ID
        directories = self.get_directories()
        if not any(d.get('id') == directory_id for d in directories):
            raise ValueError(f"Target Directory ID {directory_id} was not found in the directory list.")
        
        print(f"✅ Directory {directory_id} found. Proceeding with upload and linking...")
        return self.upload_and_create_document(file_path, directory_id)

    def delete_document_record(self, document_id: int, timeout: int = 30) -> Any:
        """Deletes a document record from the documents collection."""
        return self._request("DELETE", f"documents/{document_id}", timeout=timeout)

    def delete_file(self, file_id: int, timeout: int = 30) -> Any:
        """Deletes a physical file from the Strapi Media Library."""
        return self._request("DELETE", f"upload/files/{file_id}", timeout=timeout)

    def delete_uploaded_document(self, document_id: int) -> None:
        """
        Orchestrates a full deletion:
        1. Fetches the document to identify associated file IDs.
        2. Deletes the Document Record.
        3. Deletes the associated physical files from the Media Library.
        """
        # Fetch with 'file' populated to find IDs before the record is gone
        doc = self.get_document(document_id, params={"populate": "file"})
        
        files = doc.get('file', [])
        if not isinstance(files, list):
            files = [files]
            
        file_ids = [f.get('id') for f in files if isinstance(f, dict) and f.get('id')]

        self.delete_document_record(document_id)
        for f_id in file_ids:
            self.delete_file(f_id)

    def get_document(self, document_id: int, params: Optional[Dict] = None) -> Dict:
        """Fetch a specific document record."""
        # Use a longer timeout as this involves a DB join (populate)
        return self._request("GET", f"documents/{document_id}", timeout=60, params=params)

    def get_file_metadata(self, file_id: int, timeout: int = 30) -> Dict:
        """Fetch metadata for an uploaded file directly from the media library."""
        # Strapi v4 upload plugin endpoint
        return self._request("GET", f"upload/files/{file_id}", timeout=timeout)

    def download_file(self, file_url: str, timeout: int = 30) -> bytes:
        """Downloads raw bytes from a relative or absolute Strapi URL."""
        if file_url.startswith('/'):
            # Strip '/api' from base_url to get the host
            host = self.base_url.rsplit('/api', 1)[0]
            file_url = f"{host}{file_url}"
        
        response = self.session.get(file_url, timeout=timeout)
        response.raise_for_status()
        return response.content

    def get_projects(self, params: Optional[Dict] = None, timeout: int = 30) -> List[Dict]:
        """Fetch all project flows."""
        return self._request("GET", "project-flows", params=params, timeout=timeout)

    def get_tasks(self, params: Optional[Dict] = None, timeout: int = 60) -> List[Dict]:
        """
        Fetch all tasks. 
        Uses a longer timeout (60s) as suggested for heavy DB queries.
        """
        return self._request("GET", "tasks", timeout=timeout, params=params)

    def get_directories(self, params: Optional[Dict] = None, timeout: int = 30) -> List[Dict]:
        """Fetch available directories."""
        return self._request("GET", "directories", params=params, timeout=timeout)

    def get_clients(self, params: Optional[Dict] = None, timeout: int = 30) -> List[Dict]:
        """Fetch all clients."""
        return self._request("GET", "clients", params=params, timeout=timeout)

    def get_companies(self, params: Optional[Dict] = None, timeout: int = 30) -> List[Dict]:
        """Fetch all companies."""
        return self._request("GET", "companies", params=params, timeout=timeout)

    def get_equipments(self, params: Optional[Dict] = None, timeout: int = 30) -> Dict:
        """Fetch equipment data."""
        return self._request("GET", "equipments", params=params, timeout=timeout)

if __name__ == "__main__":
    # --- CONFIGURATION ---
    print("Select Credentials:")
    print("1: Old (cabarcas@gottsberg.de)")
    print("2: New (s.bluemel@konzschaefer.de)")
    choice = input("Enter choice (1/2): ")
    if choice == '1':
        USER, PWD = "cabarcas@gottsberg.de", "KINCHI_HiLdE21042017!"
    else:
        USER, PWD = "s.bluemel@konzschaefer.de", "Konz2006"

    client = KinchiAPIClient()

    try:
        print("\n--- KINCHI DOCUMENT OPERATIONS ---")
        
        # 1. AUTHENTICATION
        client.login(USER, PWD)
        print(f"✅ Authentication successful for {USER}.")

        # 2. FILE PREPARATION for verification
        test_file_name = "test_upload_document.txt"
        with open(test_file_name, "w") as f:
            f.write("This document is being pushed for dynamic directory testing.")
        
        # 3. DISCOVERY & DYNAMIC UPLOAD ROUTINE
        directories = client.get_directories()
        
        target_id_input = input("\nEnter Directory ID to push to: ")
        target_directory_id = int(target_id_input) if target_id_input.isdigit() else None
        
        # If directory not found or ID not provided, show possible IDs and allow second attempt
        if not any(d.get('id') == target_directory_id for d in directories):
            if target_directory_id is not None:
                print(f"❌ Directory ID {target_directory_id} not found.")
            
            print("\nAvailable Directories:")
            for d in directories:
                print(f"  📂 ID: {d.get('id')} -> {d.get('name')}")
            
            target_directory_id = int(input("\nEnter a valid Directory ID to perform the API call: "))

        print(f"\n🚀 Initiating push for file: {test_file_name} to Directory {target_directory_id}.")
        uploaded_doc_id = client.verify_and_push_to_directory(test_file_name, target_directory_id)
        
        print(f"\n✅ SUCCESS: Created Document Record ID {uploaded_doc_id} linked to Directory {target_directory_id}.")

        # --- VERIFICATION STEP ---
        print("\n--- VERIFYING UPLOADED FILE IN DIRECTORY 542 ---")
        # Give the system a few seconds to update and propagate changes
        print("Waiting 5 seconds for system update before verification...")
        time.sleep(5) 

        # Verify the document record directly (more reliable than directory listing)
        print(f"\n🔍 Direct Verification of Document ID: {uploaded_doc_id}")
        # Using populate='*' to see all relations including 'directory' and 'file'
        doc_verification = client.get_document(uploaded_doc_id, params={"populate": "*"})
        
        # Check if linked to the correct directory
        linked_dir = doc_verification.get('directory')
        # Handle case where directory might be an ID or an object depending on API flattening
        linked_dir_id = linked_dir.get('id') if isinstance(linked_dir, dict) else linked_dir
        
        if str(linked_dir_id) == "542":
            file_data = doc_verification.get('file')
            if isinstance(file_data, list) and file_data: file_data = file_data[0]
            
            uploaded_name = file_data.get('name') if file_data else "Unknown"
            print(f"   ✅ VERIFIED: Document {uploaded_doc_id} is correctly stored in Directory {linked_dir_id}.")
            print(f"   ✅ API Metadata confirms filename: {uploaded_name}")
        else:
            print(f"   ❌ VERIFICATION FAILED: Document {uploaded_doc_id} is linked to Directory {linked_dir_id}, expected 542.")

        # 5. Cleanup
        # This removes the file from YOUR computer. The file on the SERVER stays there.
        if os.path.exists(test_file_name):
            os.remove(test_file_name)
            print(f"\n🗑️ Cleaned up local test file: {test_file_name}")

    except requests.exceptions.HTTPError as e:
        print(f"❌ API Error: {e.response.status_code} - {e.response.text}")
    except Exception as e:
        print(f"❌ Unexpected Error: {e}")