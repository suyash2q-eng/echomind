import os
import urllib.request
import zipfile
import sys
import shutil

# Dictionary mapping language codes to Vosk model URLs
# Note: Marathi (mr) and Sanskrit (sa) do not have official Vosk models.
#       The backend will fall back to the Hindi (hi) model for these languages.
MODELS = {
    "en": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "zip_name": "vosk-model-small-en.zip",
        "folder_name": "vosk-model-small-en-us-0.15"
    },
    "en-in": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip",
        "zip_name": "vosk-model-small-en-in.zip",
        "folder_name": "vosk-model-small-en-in-0.4"
    },
    "hi": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip",
        "zip_name": "vosk-model-small-hi.zip",
        "folder_name": "vosk-model-small-hi-0.22"
    },
    "gu": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-gu-0.42.zip",
        "zip_name": "vosk-model-small-gu.zip",
        "folder_name": "vosk-model-small-gu-0.42"
    },
    "te": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-te-0.42.zip",
        "zip_name": "vosk-model-small-te.zip",
        "folder_name": "vosk-model-small-te-0.42"
    },
    "es": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip",
        "zip_name": "vosk-model-small-es.zip",
        "folder_name": "vosk-model-small-es-0.42"
    },
    "fr": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip",
        "zip_name": "vosk-model-small-fr.zip",
        "folder_name": "vosk-model-small-fr-0.22"
    },
    "de": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
        "zip_name": "vosk-model-small-de.zip",
        "folder_name": "vosk-model-small-de-0.15"
    },
    "it": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-it-0.22.zip",
        "zip_name": "vosk-model-small-it.zip",
        "folder_name": "vosk-model-small-it-0.22"
    },
    "pt": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip",
        "zip_name": "vosk-model-small-pt.zip",
        "folder_name": "vosk-model-small-pt-0.3"
    },
    "ru": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip",
        "zip_name": "vosk-model-small-ru.zip",
        "folder_name": "vosk-model-small-ru-0.22"
    },
    "cn": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip",
        "zip_name": "vosk-model-small-cn.zip",
        "folder_name": "vosk-model-small-cn-0.22"
    },
    "ja": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ja-0.22.zip",
        "zip_name": "vosk-model-small-ja.zip",
        "folder_name": "vosk-model-small-ja-0.22"
    },
    "ko": {
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ko-0.22.zip",
        "zip_name": "vosk-model-small-ko.zip",
        "folder_name": "vosk-model-small-ko-0.22"
    }
    # Marathi (mr) and Sanskrit (sa): No official Vosk models available.
    # The backend (main.py) will use the Hindi model as a fallback for these.
}

BASE_MODEL_DIR = "models"
os.makedirs(BASE_MODEL_DIR, exist_ok=True)

def download_progress(count, block_size, total_size):
    percent = int(count * block_size * 100 / total_size)
    percent = min(percent, 100)
    sys.stdout.write(f"\rDownloading... {percent}%")
    sys.stdout.flush()

for lang_code, model_info in MODELS.items():
    model_path = os.path.join(BASE_MODEL_DIR, lang_code)
    
    if not os.path.exists(model_path):
        print(f"\n--- Downloading Vosk model for: {lang_code.upper()} ---")
        zip_path = model_info["zip_name"]
        
        try:
            urllib.request.urlretrieve(model_info["url"], zip_path, reporthook=download_progress)
            
            print("\nExtracting model...")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(".")
            
            # Rename extracted folder to the simple language code
            extracted_folder = model_info["folder_name"]
            if os.path.exists(extracted_folder):
                os.rename(extracted_folder, model_path)
            
            os.remove(zip_path)
            print(f"Successfully installed {lang_code.upper()} model!")
            
        except Exception as e:
            print(f"\nError downloading {lang_code} model: {e}")
            if os.path.exists(zip_path):
                os.remove(zip_path)
    else:
        print(f"Model for {lang_code.upper()} already exists. Skipping.")

print("\nAll downloads complete!")
print("\nNote: Marathi (mr) and Sanskrit (sa) use the Hindi (hi) model as a fallback.")
