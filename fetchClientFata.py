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

        # Using populate=* to get nested relations (e.g., subdirectories, documents, files)
        fetch_params = {"populate": "*"}
        # Deep population to specifically look for files in the Company Inbox
        # path: inbox (Directory) -> documents (Collection) -> file (Media)
        company_params = {"populate": "inbox.documents.file"}
        
        # Generic population for others to see documents
        fetch_params = {"populate": "documents.file"}

        # 0. Specialized Check: Company Level Inboxes
        print(f"{'='*20} COMPANY INBOX INSPECTION {'='*20}")
        companies_detailed = client.get_companies(params=company_params)
        for company in companies_detailed:
            comp_name = company.get('name', 'N/A')
            inbox = company.get('inbox')
            print(f"\n🏢 Company: {comp_name}")
            if inbox:
                docs = inbox.get('documents', [])
                if not docs:
                    print("   ℹ️ No files currently in this inbox.")
                else:
                    for doc in docs:
                        f_data = doc.get('file', {})
                        # Handle Strapi v4 potential array vs object based on relation config
                        if isinstance(f_data, list) and f_data: f_data = f_data[0]
                        print(f"   📄 File Found: {f_data.get('name', 'Unknown')}")
                        print(f"      🔗 Download URL: {f_data.get('url', 'N/A')}")
                        print(f"      🆔 Document ID: {doc.get('id')}")
            else:
                print("   ⚠️ No inbox assigned to this company.")
        print(f"\n{'='*40}\n")

        # 1. Fetch Directories
        # This will show the folder structure and documents inside them
        directories = client.get_directories(params=fetch_params)
        dump_info("DIRECTORY STRUCTURE", directories)

        # 2. Fetch Project Flows
        # Shows status, associated clients, and the directories linked to projects
        projects = client.get_projects(params=fetch_params)
        dump_info("PROJECT FLOWS", projects)

        # 3. Fetch Clients
        # Shows client details and contact information
        clients = client.get_clients(params=fetch_params)
        dump_info("CLIENT DATA", clients)

        # 4. Fetch Companies (Company-level Inboxes)
        # Shows the dedicated inbox directory for each company
        companies = client.get_companies(params=fetch_params)
        dump_info("COMPANY INBOXES", companies)

        # 5. Fetch Tasks
        # Shows operational tasks and attached documents
        tasks = client.get_tasks(params=fetch_params)
        dump_info("OPERATIONAL TASKS", tasks)

        # 6. Fetch Equipment
        # Shows technical asset locations and types
        equipment = client.get_equipments(params=fetch_params)
        dump_info("EQUIPMENT ASSETS", equipment)

        print("\n🚀 Data extraction complete.")

    except Exception as e:
        print(f"❌ Error during data fetch: {e}")

if __name__ == "__main__":
    main()