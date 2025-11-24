import os
import re
import uvicorn
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from bs4 import BeautifulSoup
from pathlib import Path

# --- CONFIGURATION ---
BACKEND_BASE = "https://wav-helper.com"
HANDLE_YT_URL = f"{BACKEND_BASE}/handle_yt"
CLEANUP_URL = f"{BACKEND_BASE}/cleanup"
FRONTEND_URL = "https://wav.ninja"

app = FastAPI(title="Wav.Ninja Automation")

# --- CORS MIDDLEWARE ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class DownloadRequest(BaseModel):
    youtube_url: str
    output_directory: str
    filename: str = "downloaded_audio.wav"

def extract_video_id(url: str) -> str:
    """
    Extracts the 11-character YouTube video ID.
    """
    match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11})", url)
    if match:
        return match.group(1)
    if len(url) == 11 and "http" not in url:
        return url
    return ""

def sanitize_title(text: str) -> str:
    """
    Strict sanitization to match Wav.Ninja's backend logic:
    1. Lowercase everything.
    2. Replace spaces with underscores.
    3. Remove hyphens completely (turning '_-_' into '__').
    4. Remove any non-letter characters (numbers, symbols), keeping only 'a-z' and '_'.
    """
    # 1. Lowercase
    clean = text.lower()
    
    # 2. Replace spaces with underscores
    clean = clean.replace(" ", "_")
    
    # 3. Explicitly remove hyphens
    clean = clean.replace("-", "")
    
    # 4. Remove anything that isn't a lowercase letter or underscore
    clean = re.sub(r'[^a-z_]', '', clean)
    
    if not clean:
        clean = "audio"
        
    return clean

@app.post("/process_video")
async def process_video(request: DownloadRequest):
    """
    1. Extracts YT ID.
    2. POST /handle_yt -> Gets conversion URL.
    3. GET /audio/... -> Downloads the file.
    4. POST /cleanup -> Deletes file using strictly sanitized title.
    """
    
    # 1. Frontend Check
    try:
        async with httpx.AsyncClient() as client:
            await client.get(FRONTEND_URL, headers={"User-Agent": "Mozilla/5.0"})
    except Exception:
        pass 

    # 2. Extract Video ID
    yt_id = extract_video_id(request.youtube_url)
    if not yt_id:
        raise HTTPException(status_code=400, detail="Could not extract valid YouTube ID from URL.")

    # 3. Headers
    api_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Origin": "https://wav.ninja",
        "Referer": "https://wav.ninja/",
        "Content-Type": "application/json"
    }

    payload_handle = {
        "yt_id": yt_id,
        "is_cut": False,
        "download_mp3": False
    }

    save_path = Path(request.output_directory)
    if not save_path.exists():
        try:
            os.makedirs(save_path)
        except OSError:
            raise HTTPException(status_code=400, detail="Invalid output directory path.")

    print(f"[Log] Step 1: Processing ID {yt_id} on {HANDLE_YT_URL}...")
    
    async with httpx.AsyncClient(timeout=300.0) as client:
        try:
            # --- STEP 1: CONVERSION REQUEST ---
            resp = await client.post(HANDLE_YT_URL, json=payload_handle, headers=api_headers)
            
            if resp.status_code != 200:
                print(f"[Error] Backend returned {resp.status_code}: {resp.text}")
                raise HTTPException(status_code=resp.status_code, detail=f"Backend Error: {resp.text}")

            data = resp.json()
            server_url_path = data.get("url")
            
            if not server_url_path:
                raise HTTPException(status_code=500, detail=f"No download URL in response: {data}")

            if server_url_path.startswith("http"):
                download_url = server_url_path
            else:
                download_url = f"{BACKEND_BASE}{server_url_path}"

            print(f"[Log] Step 2: Downloading from {download_url}")

            # --- STEP 2: DOWNLOAD ---
            file_resp = await client.get(download_url)
            
            if file_resp.status_code != 200:
                raise HTTPException(status_code=file_resp.status_code, detail="Failed to download generated file.")

            # --- DETERMINE FILENAME ---
            # 1. Try to get filename from Content-Disposition header (Most Reliable)
            content_disp = file_resp.headers.get("content-disposition", "")
            raw_filename = None

            if "filename=" in content_disp:
                match = re.search(r'filename="?([^";]+)"?', content_disp)
                if match:
                    raw_filename = match.group(1)
            
            # 2. Fallback to URL
            if not raw_filename:
                raw_filename = server_url_path.split("/")[-1]

            print(f"[Log] Raw server filename: {raw_filename}")

            # Strip extension to get the title base
            base_name_raw = os.path.splitext(raw_filename)[0]
            
            # Apply STRICT sanitization (removes hyphens, etc.)
            # This is critical: The server's cleanup ID is the strictly sanitized version of the title.
            sanitized_base = sanitize_title(base_name_raw)
            
            print(f"[Log] Sanitized ID for cleanup: {sanitized_base}")

            # Save File Locally
            final_local_filename = f"{sanitized_base}.wav"
            full_file_path = save_path / final_local_filename
            
            with open(full_file_path, "wb") as f:
                f.write(file_resp.content)

            # --- STEP 3: CLEANUP ---
            # Send the STRICTLY sanitized title to the cleanup endpoint
            print(f"[Log] Step 3: Cleaning up '{sanitized_base}'")
            try:
                payload_cleanup = {"yt_title": sanitized_base}
                await client.post(CLEANUP_URL, json=payload_cleanup, headers=api_headers)
            except Exception as e:
                print(f"[Warning] Cleanup failed: {e}")

        except httpx.RequestError as exc:
             raise HTTPException(status_code=500, detail=f"Connection error: {exc}")

    return {
        "status": "success",
        "message": "File downloaded and cleaned up",
        "location": str(full_file_path)
    }

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)