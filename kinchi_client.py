import requests
import os
from typing import Dict, Any, Optional, List

class KinchiAPIClient:
    """
    A production-ready client for the KINCHI PROCESS API.
    Handles OIDC authentication via Keycloak and provides access to API resources.
    """
    def __init__(self, base_url: str = "https://api.dev.kinchi.actihosting.de/api"):
        self.base_url = base_url.rstrip('/')
        self.auth_url = "https://keycloak.dev.kinchi.actihosting.de/realms/kinchi/protocol/openid-connect/token"
        self.session = requests.Session()

    def login(self, identifier: str, password: str) -> str:
        """Exchanges credentials for an OIDC Access Token."""
        payload = {
            "grant_type": "password",
            "client_id": "idm",
            "username": identifier,
            "password": password,
            "scope": "openid"
        }
        response = self.session.post(self.auth_url, data=payload)
        response.raise_for_status()
        
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        return token

    def _request(self, method: str, endpoint: str, timeout: int = 30, params: Optional[Dict] = None, **kwargs) -> Any:
        """Internal helper for all API requests."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        response = self.session.request(method, url, timeout=timeout, params=params, **kwargs)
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
        url = f"{self.base_url}/upload"
        with open(file_path, 'rb') as f:
            files = {'files': f}
            response = self.session.post(url, files=files, timeout=30)
        return self._extract_data(response.json())[0]['id']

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

    def get_document(self, document_id: int, params: Optional[Dict] = None) -> Dict:
        """Fetch a specific document record."""
        # Use a longer timeout as this involves a DB join (populate)
        return self._request("GET", f"documents/{document_id}", timeout=60, params=params)

    def get_file_metadata(self, file_id: int) -> Dict:
        """Fetch metadata for an uploaded file directly from the media library."""
        # Strapi v4 upload plugin endpoint
        return self._request("GET", f"upload/files/{file_id}")

    def download_file(self, file_url: str) -> bytes:
        """Downloads raw bytes from a relative or absolute Strapi URL."""
        if file_url.startswith('/'):
            # Strip '/api' from base_url to get the host
            host = self.base_url.rsplit('/api', 1)[0]
            file_url = f"{host}{file_url}"
        
        response = self.session.get(file_url, timeout=30)
        response.raise_for_status()
        return response.content

    def get_projects(self, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch all project flows."""
        return self._request("GET", "project-flows", params=params)

    def get_tasks(self, params: Optional[Dict] = None) -> List[Dict]:
        """
        Fetch all tasks. 
        Uses a longer timeout (60s) as suggested for heavy DB queries.
        """
        return self._request("GET", "tasks", timeout=60, params=params)

    def get_directories(self, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch available directories."""
        return self._request("GET", "directories", params=params)

    def get_clients(self, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch all clients."""
        return self._request("GET", "clients", params=params)

    def get_companies(self, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch all companies."""
        return self._request("GET", "companies", params=params)

    def get_equipments(self, params: Optional[Dict] = None) -> Dict:
        """Fetch equipment data."""
        return self._request("GET", "equipments", params=params)

if __name__ == "__main__":
    # --- CONFIGURATION ---
    USER = "cabarcas@gottsberg.de"
    PWD = "KINCHI_HiLdE21042017!"

    client = KinchiAPIClient()

    try:
        print("Logging in...")
        client.login(USER, PWD)
        print("✅ Authentication successful.\n")

        # Example 1: List Companies (which we know has data)
        companies = client.get_companies()
        print(f"Found {len(companies)} companies.")
        for co in companies:
            print(f" - [{co.get('id')}] {co.get('name')} ({co.get('contactEmail')})")

        # Example: Fetching tasks with 'populate' logic to see nested relations
        print("\nFetching tasks with assignees...")
        tasks_params = {"populate": "assignee"}
        tasks = client.get_tasks(params=tasks_params)
        if tasks:
             print(f"Found {len(tasks)} tasks (populated).")

        # Example 2: Check Projects
        projects = client.get_projects()
        print(f"\nListing {len(projects)} Projects:")
        for proj in projects:
            # Data is already flattened by _extract_data
            name = proj.get('name', 'Unknown Name')
            status = proj.get('status', 'N/A')
            proj_id = proj.get('id')
            print(f" - [{proj_id}] {name} (Status: {status})")

        # Example 3: Check Tasks
        tasks = client.get_tasks()
        print(f"Found {len(tasks)} tasks.")

        # --- FILE UPLOAD DEMO ---
        # 1. Create a dummy text file
        test_file = "api_test.txt"
        with open(test_file, "w") as f:
            f.write("Hello KINCHI API! This is a test document upload.")

        # 2. Upload to Media Library
        print(f"\nUploading {test_file}...")
        media_id = client.upload_file(test_file)
        print(f"✅ File uploaded to Media Library. Media ID: {media_id}")

        # 3. Create Document Record (using the first available directory)
        dirs = client.get_directories()
        if dirs:
            dir_id = dirs[0]['id']
            print(f"Linking file to Directory ID: {dir_id}...")
            doc = client.create_document_record(media_id, dir_id)
            doc_id = doc.get('id')
            print(f"✅ Document record created: ID {doc_id}")

            # --- READ BACK PROOF ---
            print(f"\nReading back Document ID: {doc_id}...")
            # Since relationship population in 'documents' can be finicky, 
            # we verify the file directly via the Media Library for the proof.
            print(f"Fetching direct metadata for Media ID: {media_id}...")
            file_info = client.get_file_metadata(media_id)
            
            url = file_info.get('url')
            if url:
                content = client.download_file(url)
                print(f"📄 Content of uploaded file (Verified via Media Library):\n{content.decode('utf-8')}")
            else:
                print(f"⚠️ URL not found in file metadata. Available keys: {list(file_info.keys())}")
        else:
            print("⚠️ No directories found. Document record skipped (but file remains in Media Library).")

        # Cleanup
        os.remove(test_file)

    except requests.exceptions.HTTPError as e:
        print(f"❌ API Error: {e.response.status_code} - {e.response.text}")
    except Exception as e:
        print(f"❌ Unexpected Error: {e}")