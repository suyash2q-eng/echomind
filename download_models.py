import os
import urllib.request
import zipfile

def download_and_extract():
    url = "https://myshell-public-repo-hosting.s3.amazonaws.com/openvoice/checkpoints_v2_0417.zip"
    zip_path = "checkpoints_v2_0417.zip"
    extract_folder = "checkpoints_v2"
    
    if not os.path.exists(extract_folder):
        print(f"Downloading {url}...")
        
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        
        try:
            with urllib.request.urlopen(req) as response, open(zip_path, 'wb') as out_file:
                totalsize = int(response.info().get('Content-Length', -1))
                readsofar = 0
                blocksize = 8192 * 4
                
                while True:
                    buffer = response.read(blocksize)
                    if not buffer:
                        break
                    out_file.write(buffer)
                    readsofar += len(buffer)
                    if totalsize > 0:
                        percent = readsofar * 1e2 / totalsize
                        s = f"\r{percent:5.1f}% {readsofar} / {totalsize}"
                        print(s, end='')
            
            print("\nDownload complete. Extracting...")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(".")
            print("Extraction complete.")
            os.remove(zip_path)
            
        except Exception as e:
            print(f"Download failed: {e}")
            if os.path.exists(zip_path):
                os.remove(zip_path)
    else:
        print("Checkpoints already exist.")

if __name__ == "__main__":
    download_and_extract()
