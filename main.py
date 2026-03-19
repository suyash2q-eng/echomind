import os
import json
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import edge_tts
from vosk import Model, KaldiRecognizer
import imageio_ffmpeg
import subprocess

app = FastAPI()

# Make sure temp directory exists for TTS audio files
os.makedirs("temp", exist_ok=True)

# Mount static files correctly
app.mount("/static", StaticFiles(directory="static"), name="static")

# Dictionary to hold loaded VOSK models
loaded_vosk_models = {}
BASE_MODEL_DIR = "models"

def get_vosk_model(lang: str):
    if lang in loaded_vosk_models:
        return loaded_vosk_models[lang]
    
    model_path = os.path.join(BASE_MODEL_DIR, lang)
    if os.path.exists(model_path):
        print(f"Loading Vosk model for {lang}...")
        model = Model(model_path)
        loaded_vosk_models[lang] = model
        return model
    else:
        print(f"WARNING: Vosk model for {lang} not found at {model_path}!")
        return None

@app.get("/")
async def get_index():
    return FileResponse("static/index.html")

class TTSRequest(BaseModel):
    text: str
    voice: str
    lang: str
    speed: str = "+0%"
    pitch: str = "+0Hz"
    volume: str = "+0%"
    stability: int = 75
    clarity: int = 88
    style: str = ""

@app.post("/api/tts")
async def generate_tts(req: TTSRequest):
    import uuid
    base_uuid = uuid.uuid4()
    mp3_output_path = f"temp/{base_uuid}.mp3"
    wav_output_path = f"temp/{base_uuid}.wav"

    # Handle Sanskrit gTTS fallback vs normal edge-tts
    if req.voice == "gTTS-Sanskrit":
        from gtts import gTTS
        tts = gTTS(text=req.text, lang='hi')  # Sanskrit uses Hindi voice
        tts.save(mp3_output_path)
    else:
        communicate = edge_tts.Communicate(req.text, req.voice, rate=req.speed, pitch=req.pitch, volume=req.volume)
        await communicate.save(mp3_output_path)

    # Convert MP3 to WAV with optional style filters
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    audio_filters = []
    if req.style == "Whispery":
        audio_filters = ["-af", "aecho=0.8:0.88:6:0.4"]
    elif req.style == "Dramatic":
        audio_filters = ["-af", "aecho=0.8:0.9:1000:0.3,highpass=f=200,lowpass=f=3000"]
    elif req.style == "Suspenseful":
        audio_filters = ["-af", "aecho=0.8:0.9:500:0.5"]

    cmd = [ffmpeg_exe, "-y", "-i", mp3_output_path] + audio_filters + [wav_output_path]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    os.remove(mp3_output_path)

    def iterfile():
        try:
            with open(wav_output_path, "rb") as f:
                yield from f
        finally:
            if os.path.exists(wav_output_path):
                os.remove(wav_output_path)

    return StreamingResponse(iterfile(), media_type="audio/wav")


@app.websocket("/api/stt/stream")
async def websocket_stt_endpoint(websocket: WebSocket, lang: str = "en"):
    await websocket.accept()
    
    # Get the requested language model
    model = get_vosk_model(lang)
    
    if not model:
        await websocket.send_json({"text": f"[Server Error: STT model for '{lang}' absent]"})
        await websocket.close()
        return

    # Browser sends 16000 Hz PCM via AudioContext
    recognizer = KaldiRecognizer(model, 16000)

    try:
        while True:
            # Receive raw PCM data from the browser's AudioContext
            data = await websocket.receive_bytes()
            
            if recognizer.AcceptWaveform(data):
                result = json.loads(recognizer.Result())
                if "text" in result and result["text"].strip():
                    await websocket.send_json({"text": result["text"]})
            else:
                partial = json.loads(recognizer.PartialResult())
                if "partial" in partial and partial["partial"].strip():
                    await websocket.send_json({"partial": partial["partial"]})
                    
    except WebSocketDisconnect:
        print("Client disconnected from STT stream")
    except Exception as e:
        print(f"STT Error: {e}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
