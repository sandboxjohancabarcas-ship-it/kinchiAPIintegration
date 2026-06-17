import json
from kinchi_client import KinchiAPIClient

def dump_info(title, data):
    """Helper to print JSON data nicely."""
    print(f"\n{'='*20} {title} {'='*20}")
    if not data:
        print("No data found.")
        return
    print(json.dumps(data, indent=2, ensure_ascii=False))

def main():
    # Credentials from context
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
        print("Logging into KINCHI API...")
        client.login(USER, PWD)
        print("✅ Authentication successful.\n")

        # Using deep population to see the actual files inside documents within directories
        # We populate 'documents.file' to get the actual download URLs and metadata
        fetch_params = {"populate": "documents.file,subdirectories"}

        # 1. Fetch Directories
        directories = client.get_directories(params=fetch_params)
        print(f"\n{'='*20} DIRECTORY & DOCUMENT BROWSER {'='*20}")
        for folder in directories:
            folder_name = folder.get('name', 'Unnamed Folder')
            folder_id = folder.get('id')
            docs = folder.get('documents', [])
            
            print(f"\n📁 Directory: {folder_name} (ID: {folder_id})")
            if not docs:
                print("   (No documents found in this directory)")
            
            for doc in docs:
                # Because of _extract_data, the 'file' attribute is available in the doc dict
                f_data = doc.get('file', {})
                # If 'file' is a list, take the first entry
                if isinstance(f_data, list) and f_data: f_data = f_data[0]
                
                doc_name = f_data.get('name', 'Unknown File')
                doc_url = f_data.get('url', 'No URL available')
                print(f"   📄 Document Record: {doc.get('id')} -> File: {doc_name}")
                print(f"      🔗 Link: {doc_url}")

        # 2. Fetch Project Flows
        # Shows status, associated clients, and the directories linked to projects
        projects = client.get_projects(params=fetch_params)
        dump_info("PROJECT FLOWS", projects)

        # 3. Fetch Clients
        # Shows client details and contact information
        clients = client.get_clients(params=fetch_params)
        dump_info("CLIENT DATA", clients)

        # 4. Fetch Tasks
        # Shows operational tasks and attached documents
        tasks = client.get_tasks(params=fetch_params)
        dump_info("OPERATIONAL TASKS", tasks)

        # 5. Fetch Equipment
        # Shows technical asset locations and types
        equipment = client.get_equipments(params=fetch_params)
        dump_info("EQUIPMENT ASSETS", equipment)

        print("\n🚀 Data extraction complete.")

    except Exception as e:
        print(f"❌ Error during data fetch: {e}")

if __name__ == "__main__":
    main()