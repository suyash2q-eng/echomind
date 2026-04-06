from huggingface_hub import snapshot_download

def download():
    print("Downloading OpenVoice V2 checkpoints from Hugging Face...")
    try:
        snapshot_download(
            repo_id="myshell-ai/OpenVoiceV2",
            local_dir="checkpoints_v2"
        )
        print("Download complete!")
    except Exception as e:
        print(f"Failed to download: {e}")

if __name__ == "__main__":
    download()
