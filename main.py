import os
import sys

# Fix Windows console encoding — prevents UnicodeEncodeError with non-Latin scripts
# Must be set BEFORE any I/O happens
os.environ["PYTHONIOENCODING"] = "utf-8"
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Auto-accept Coqui XTTS v2 CPML license (non-commercial)
# This prevents the interactive prompt from blocking the server
os.environ["COQUI_TOS_AGREED"] = "1"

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
from fastapi.middleware.cors import CORSMiddleware
import shutil
import urllib.request
import urllib.parse

app = FastAPI()

def chunked_translate(text: str, target_lang: str) -> str:
    if not text.strip() or target_lang == 'en':
        return text

    chunk_size = 3000
    chunks = []
    current_idx = 0
    while current_idx < len(text):
        end_idx = current_idx + chunk_size
        if end_idx < len(text):
            safe_end = text.rfind(' ', current_idx, end_idx)
            if safe_end != -1 and safe_end > current_idx:
                end_idx = safe_end
        chunks.append(text[current_idx:end_idx])
        current_idx = end_idx

    translated_text = ""
    for chunk in chunks:
        if not chunk.strip():
            continue
        try:
            encoded_text = urllib.parse.quote(chunk)
            url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl={target_lang}&dt=t&q={encoded_text}"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            response = urllib.request.urlopen(req)
            data = json.loads(response.read().decode('utf-8'))
            for item in data[0]:
                translated_text += item[0]
        except Exception as e:
            print("Translation chunk error:", e)
            translated_text += chunk
            
    return translated_text


# Explicitly inject venv/Scripts into PATH so all nested ML packages find ffmpeg automatically
import sys, os
os.environ["PATH"] = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")

# Directory for saving generated audio files
os.makedirs("temp", exist_ok=True)

# Mount static files correctly
app.mount("/static", StaticFiles(directory="static"), name="static")

# Dictionary to hold loaded VOSK models
loaded_vosk_models = {}
BASE_MODEL_DIR = "models"

def get_vosk_model(lang: str):
    # Support Marathi and Sanskrit by falling back to the related Hindi model
    if lang in ["mr", "sa"]:
        lang = "hi"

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

from fastapi import UploadFile, File, Form, HTTPException

# Global XTTS v2 model instance (loaded once)
xtts_model = None

# XTTS v2 natively supported language codes
XTTS_SUPPORTED_LANGS = {
    "en", "hi", "pt", "fr", "de", "es", "it", "pl", "tr",
    "ru", "nl", "cs", "ar", "zh-cn", "ja", "ko", "hu"
}

# Fallback mapping for languages not directly supported by XTTS v2
XTTS_LANG_FALLBACK = {
    "gu": "hi",     # Gujarati → Hindi (closest)
    "te": "hi",     # Telugu → Hindi
    "mr": "hi",     # Marathi → Hindi
    "sa": "hi",     # Sanskrit → Hindi
    "en-in": "en",  # English India → English
    "ta": "hi",     # Tamil → Hindi fallback
    "ta-in": "hi",  # Tamil India
    "kn": "hi",     # Kannada → Hindi fallback
    "bn": "hi",     # Bengali → Hindi fallback
    "ml": "hi",     # Malayalam → Hindi fallback
    "pa": "hi",     # Punjabi → Hindi fallback
    "or": "hi",     # Odia → Hindi fallback
    "as": "hi",     # Assamese → Hindi fallback
    "zh": "zh-cn",  # Chinese → zh-cn
    "pl": "pl",     # Polish (directly supported)
    "tr": "tr",     # Turkish (directly supported)
    "ru": "ru",     # Russian (directly supported)
    "nl": "nl",     # Dutch (directly supported)
    "cs": "cs",     # Czech (directly supported)
    "ar": "ar",     # Arabic (directly supported)
    "ja": "ja",     # Japanese (directly supported)
    "ko": "ko",     # Korean (directly supported)
    "hu": "hu",     # Hungarian (directly supported)
}

def transliterate_to_devanagari(text: str, source_lang: str) -> str:
    """Transliterate Indian language scripts to Devanagari so XTTS v2 Hindi model can read them."""
    try:
        from indic_transliteration import sanscript
        from indic_transliteration.sanscript import transliterate

        SCRIPT_MAP = {
            "gu": sanscript.GUJARATI,
            "te": sanscript.TELUGU,
            "mr": sanscript.DEVANAGARI,  # Marathi already uses Devanagari
            "sa": sanscript.DEVANAGARI,  # Sanskrit already uses Devanagari
            "ta": sanscript.TAMIL,
            "kn": sanscript.KANNADA,
            "bn": sanscript.BENGALI,
            "ml": sanscript.MALAYALAM,
            "pa": sanscript.GURMUKHI,
            "or": sanscript.ORIYA,
            "as": sanscript.BENGALI,     # Assamese uses Bengali script
        }

        source_script = SCRIPT_MAP.get(source_lang)
        if source_script and source_script != sanscript.DEVANAGARI:
            result = transliterate(text, source_script, sanscript.DEVANAGARI)
            print(f"[Transliterate] {source_lang}: {repr(text[:40])} → {repr(result[:40])}")
            return result
    except Exception as e:
        print(f"[Transliterate] Warning: {e}, using original text")
    return text

def get_xtts_lang(lang: str) -> str:
    """Resolve language code to one XTTS v2 supports."""
    lang = lang.strip().lower()
    
    # Handle Hinglish (mixed Hindi + English) - use Hindi
    if lang == "hinglish" or "hinglish" in lang:
        return "hi"
    
    # Direct support
    if lang in XTTS_SUPPORTED_LANGS:
        return lang
    
    # Check fallback mapping
    if lang in XTTS_LANG_FALLBACK:
        return XTTS_LANG_FALLBACK[lang]
    
    # Default to English if not recognized
    return "en"

def get_xtts_model():
    global xtts_model
    if xtts_model is None:
        import torch
        from TTS.api import TTS
        device = "cuda" if torch.cuda.is_available() else "cpu"
        # Download and load XTTS v2 automatically
        xtts_model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
    return xtts_model

@app.post("/api/voice-clone")
async def generate_voice_clone(
    text: str = Form(...),
    speed: float = Form(1.0),
    lang: str = Form("en"),
    audio_file: UploadFile = File(...)
):
    import uuid, os
    base_uuid = uuid.uuid4()
    upload_path = f"temp/{base_uuid}_upload.wav"
    output_path = f"temp/{base_uuid}_out.wav"

    raw_bytes = await audio_file.read()
    with open(upload_path, "wb") as f:
        f.write(raw_bytes)

    # Convert to standard WAV format (16kHz mono) for XTTS processing
    import subprocess
    import imageio_ffmpeg
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    clean_upload_path = f"temp/{base_uuid}_clean.wav"
    subprocess.run([
        ffmpeg_exe, "-y", "-i", upload_path,
        "-ac", "1", "-ar", "22050",
        clean_upload_path
    ], capture_output=True)
    if os.path.exists(upload_path): os.remove(upload_path)
    upload_path = clean_upload_path

    try:
        model = get_xtts_model()
        resolved_lang = get_xtts_lang(lang)
        
        # Transliterate non-Devanagari Indian scripts so XTTS v2 Hindi model can read them
        synth_text = text
        if resolved_lang == "hi" and lang not in ("hi", "hinglish"):
            synth_text = transliterate_to_devanagari(text, lang)
        
        # Safe logging: use repr() to avoid Windows cp1252 encoding crashes with non-Latin text
        safe_text = repr(synth_text[:60])
        print(f"[XTTS v2] Cloning voice: lang={lang}->{resolved_lang}, text={safe_text}...")
        model.tts_to_file(
            text=synth_text,
            speaker_wav=upload_path,
            language=resolved_lang,
            file_path=output_path
        )
        
    except Exception as e:
        import traceback
        with open("error.log", "w", encoding="utf-8") as errf:
            traceback.print_exc(file=errf)
        print(f"[XTTS v2] ERROR: {e}")
        if os.path.exists(upload_path): os.remove(upload_path)
        raise HTTPException(status_code=500, detail=f"Voice cloning failed: {e}")

    def iterfile():
        try:
            with open(output_path, "rb") as f:
                yield from f
        except Exception as e:
            print("Error yielding audio:", e)
        finally:
            if os.path.exists(upload_path): os.remove(upload_path)
            if os.path.exists(output_path): os.remove(output_path)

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


@app.post("/api/pdf-to-audio")
async def generate_pdf_audiobook(
    file: UploadFile = File(...),
    voice: str = Form(...)
):
    import uuid, os
    import edge_tts
    import asyncio
    try:
        import pypdf
    except ImportError:
        raise HTTPException(status_code=500, detail="The 'pypdf' library is missing. Please run 'pip install pypdf' in your terminal.")

    base_uuid = uuid.uuid4()
    pdf_path = f"temp/{base_uuid}.pdf"
    mp3_path = f"temp/{base_uuid}.mp3"

    # Save uploaded PDF
    raw_bytes = await file.read()
    with open(pdf_path, "wb") as f:
        f.write(raw_bytes)

    # Extract text from PDF
    try:
        reader = pypdf.PdfReader(pdf_path)
        extracted_text = ""
        for i in range(len(reader.pages)):
            page_text = reader.pages[i].extract_text()
            if page_text:
                extracted_text += page_text + "\n"
    except Exception as e:
        if os.path.exists(pdf_path): os.remove(pdf_path)
        raise HTTPException(status_code=400, detail=f"Failed to read PDF file: {e}")

    # Clean up PDF string
    extracted_text = extracted_text.replace("\n", " ").strip()
    if not extracted_text:
        if os.path.exists(pdf_path): os.remove(pdf_path)
        raise HTTPException(status_code=400, detail="No readable text found in PDF.")

    # Max length guard (e.g. 100,000 characters to prevent memory blowout)
    if len(extracted_text) > 100000:
        extracted_text = extracted_text[:100000]

    # Translate text if target language is not English
    target_lang = "en"
    edge_voice = voice  # resolved edge-tts voice name

    if voice == "gTTS-Sanskrit" or "Sanskrit" in voice:
        target_lang = "sa"
        edge_voice = "hi-IN-SwaraNeural"  # Hindi female — best match for Sanskrit
    elif ":" in voice:
        # Format  "lang:VoiceName"
        target_lang = "sa" if "Sanskrit" in voice else voice.split(":")[0]
        edge_voice = voice.split(":")[1]
    elif "-" in voice:
        # Standard edge-tts voices like "hi-IN-MadhurNeural"
        target_lang = voice.split("-")[0]
        edge_voice = voice

    print(f"[PDF-to-Audio] voice={voice} -> edge_voice={edge_voice}, target_lang={target_lang}")
    extracted_text = chunked_translate(extracted_text, target_lang)

    try:
        communicate = edge_tts.Communicate(extracted_text, edge_voice)
        await communicate.save(mp3_path)
    except Exception as e:
        if os.path.exists(pdf_path): os.remove(pdf_path)
        if os.path.exists(mp3_path): os.remove(mp3_path)
        raise HTTPException(status_code=500, detail=f"TTS Generation failed: {e}")

    def iterfile():
        try:
            with open(mp3_path, "rb") as f:
                yield from f
        finally:
            for p in [pdf_path, mp3_path]:
                if os.path.exists(p):
                    os.remove(p)

    return StreamingResponse(iterfile(), media_type="audio/mpeg")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
