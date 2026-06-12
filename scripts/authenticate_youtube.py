import os
import glob
from google_auth_oauthlib.flow import InstalledAppFlow

# SCOPES needed to upload video and manage YouTube account
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]

def main():
    print("====================================================")
    print("      youtesteub YouTube API Authentication Setup   ")
    print("====================================================")
    
    # Try to find any client secret json files in the root dir
    client_secrets_file = "client_secrets.json"
    if not os.path.exists(client_secrets_file):
        # Look for files matching client_secret_*.json
        matches = glob.glob("client_secret_*.json")
        if matches:
            client_secrets_file = matches[0]
            print(f"Found client secrets file: {client_secrets_file}")
        else:
            print("ERROR: client_secrets.json file not found in the root directory.")
            print("Please download your client secrets JSON from Google Cloud Console")
            print("and rename it to client_secrets.json in the project root directory.")
            return

    try:
        flow = InstalledAppFlow.from_client_secrets_file(client_secrets_file, SCOPES)
        # Run a local webserver on a dynamic port to authorize the app
        print("Starting local authentication server...")
        print("Your browser should open automatically. If not, open the link printed below.")
        credentials = flow.run_local_server(port=0)
        
        # Save the credentials to token.json
        token_file = "token.json"
        with open(token_file, "w") as token:
            token.write(credentials.to_json())
            
        print("----------------------------------------------------")
        print(" SUCCESS: Authentication Successful!")
        print(f" Credentials saved to: {os.path.abspath(token_file)}")
        print(" Make sure to copy the content of token.json to your")
        print(" GitHub Secrets as YOUTUBE_TOKEN for cloud automation!")
        print("----------------------------------------------------")
        
    except Exception as e:
        print(f"\nERROR: Authentication failed: {e}")

if __name__ == "__main__":
    main()
