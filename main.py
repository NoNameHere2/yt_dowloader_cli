import os
import shutil
import urllib.request
import zipfile
import time
from tkinter import filedialog, Tk
import yt_dlp
import arabic_reshaper
from bidi.algorithm import get_display

# Define a hidden production home for background dependencies
APP_DATA_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'YTDownloader CLI')
FFMPEG_DIR = os.path.join(APP_DATA_DIR, 'ffmpeg')

class CleanLogger:
    """Mutes all raw yt-dlp console logs for a clean production UI."""
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): print(f"\n[Error] {msg}")

def fix_text(text):
    """Reshapes and corrects the display direction of Arabic text in Windows console."""
    if not text:
        return ""
    try:
        reshaped = arabic_reshaper.reshape(text)
        return get_display(reshaped)
    except Exception:
        return text

def progress_hook(d):
    """Outputs a clean, user-friendly progress bar on a single line."""
    if d['status'] == 'downloading':
        percent = d.get('_percent_str', '0.0%').strip()
        speed = d.get('_speed_str', 'Unknown speed').strip()
        eta = d.get('_eta_str', 'Unknown ETA').strip()
        print(f"Downloading... Progress: {percent} | Speed: {speed} | ETA: {eta}        ", end='\r', flush=True)
    elif d['status'] == 'finished':
        print("\nDownload complete! Finalizing and saving file...")

def download_reporthook(count, block_size, total_size):
    """Progress indicator for the internal FFmpeg download setup."""
    progress = int(count * block_size)
    percent = min(100, int(progress * 100 / total_size)) if total_size > 0 else 0
    print(f"Setting up environment... Downloading components: {percent}%", end='\r', flush=True)

def ensure_ffmpeg():
    """Checks if FFmpeg exists globally or locally. Downloads it automatically if missing."""
    if shutil.which('ffmpeg'):
        return

    ffmpeg_exe_path = os.path.join(FFMPEG_DIR, 'ffmpeg.exe')
    if os.path.exists(ffmpeg_exe_path):
        if FFMPEG_DIR not in os.environ['PATH']:
            os.environ['PATH'] = FFMPEG_DIR + os.path.pathsep + os.environ['PATH']
        return

    print("First-time run: Configuring application components...")
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    os.makedirs(FFMPEG_DIR, exist_ok=True)

    url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
    zip_path = os.path.join(APP_DATA_DIR, 'ffmpeg.zip')

    try:
        urllib.request.urlretrieve(url, zip_path, reporthook=download_reporthook)
        print("\nExtracting components, please wait...")

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.namelist():
                if member.endswith('ffmpeg.exe') or member.endswith('ffprobe.exe'):
                    filename = os.path.basename(member)
                    source = zip_ref.open(member)
                    target = open(os.path.join(FFMPEG_DIR, filename), "wb")
                    with source, target:
                        shutil.copyfileobj(source, target)

        if os.path.exists(zip_path):
            os.remove(zip_path)

        os.environ['PATH'] = FFMPEG_DIR + os.path.pathsep + os.environ['PATH']
        print("Environment configuration completed successfully!\n")

    except Exception as e:
        print(f"\n[Environment Setup Error] Failed to configure dependencies: {e}")

def get_user_download_path():
    """Opens a native Windows File Explorer dialog to let the user select a folder."""
    print("\nOpening File Explorer... Please select your download destination folder.")
    
    root = Tk()
    root.withdraw()               
    root.attributes('-topmost', True)  
    
    selected_dir = filedialog.askdirectory(title="Select Destination Download Folder")
    root.destroy()                
    
    if not selected_dir:
        print("No folder selected. Defaulting destination to Windows Downloads directory.")
        return os.path.join(os.path.expanduser('~'), 'Downloads')
        
    return os.path.normpath(selected_dir)

def format_size(bytes_size):
    if not bytes_size:
        return "Unknown Size"
    return f"{bytes_size / (1024 * 1024):.2f} MB"

def format_duration(seconds):
    if not seconds:
        return "Unknown"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"

def extract_formats(info, is_audio):
    available_formats = {}
    formats_list = info.get('formats', [])
    
    best_audio_size = 0
    for f in formats_list:
        if f.get('vcodec') == 'none' and f.get('acodec') != 'none':
            size = f.get('filesize') or f.get('filesize_approx') or 0
            if size > best_audio_size:
                best_audio_size = size

    for f in formats_list:
        size = f.get('filesize') or f.get('filesize_approx') or 0
        
        if is_audio:
            if f.get('vcodec') == 'none' and f.get('acodec') != 'none':
                quality = f"{f.get('abr', 'Unknown')}kbps"
                if quality != "Unknownkbps" and size:
                    available_formats[quality] = {'format_id': f['format_id'], 'size': size}
        else:
            if f.get('vcodec') != 'none':
                quality = f.get('format_note') or f"{f.get('height', 'Unknown')}p"
                if "p" in quality and size:
                    total_size = size
                    if f.get('acodec') == 'none':
                        total_size += best_audio_size
                    available_formats[quality] = {'format_id': f['format_id'], 'size': total_size}
    
    return available_formats

def download_media(url, format_id, is_audio, title, download_path):
    print(f"\nTarget: {fix_text(title)}")
    print(f"Output Directory: {download_path}")
    
    ydl_opts = {
        'format': format_id if not is_audio else f"{format_id}/bestaudio",
        'outtmpl': os.path.join(download_path, '%(title)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'logger': CleanLogger(),
        'progress_hooks': [progress_hook],
    }
    
    if is_audio:
        ydl_opts['postprocessors'] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }]

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        print("Success: Download complete!")
    except Exception as e:
        print(f"\nAn error occurred during download: {e}")

def process_single_video(url, is_audio):
    print("\nFetching video data, please wait...")
    ydl_opts = {'quiet': True, 'no_warnings': True, 'logger': CleanLogger()}
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
        print(f"\n--- Video Information ---")
        print(f"Title: {fix_text(info.get('title'))}")
        print(f"Duration: {format_duration(info.get('duration'))}")
        print(f"-------------------------")
        
        formats = extract_formats(info, is_audio)
        if not formats:
            print("No suitable formats found.")
            return

        print("\nAvailable Qualities (Estimated Total Size):")
        qualities_list = list(formats.keys())
        for i, q in enumerate(qualities_list):
            print(f"[{i + 1}] {q} (~{format_size(formats[q]['size'])})")

        choice = int(input("\nChoose the quality number to download: ")) - 1
        if 0 <= choice < len(qualities_list):
            selected_quality = qualities_list[choice]
            format_id = formats[selected_quality]['format_id']
            
            if not is_audio:
                format_id = f"{format_id}+bestaudio/best"
            
            download_path = get_user_download_path()
            download_media(url, format_id, is_audio, info.get('title'), download_path)
        else:
            print("Invalid choice.")
    except Exception as e:
        print(f"Failed to fetch video: {e}")

def process_playlist(url, is_audio):
    print("\nAnalyzing playlist data, please wait...")
    ydl_opts = {'quiet': True, 'no_warnings': True, 'extract_flat': False, 'logger': CleanLogger()}
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            playlist_info = ydl.extract_info(url, download=False)
            
        entries = playlist_info.get('entries', [])
        if not entries:
            print("No videos found in the playlist.")
            return

        print(f"\nFound {len(entries)} videos. Calculating synchronized qualities...")
        
        all_video_formats = []
        for entry in entries:
            if entry:
                all_video_formats.append({
                    'title': entry.get('title'),
                    'duration': entry.get('duration'),
                    'formats': extract_formats(entry, is_audio)
                })

        if not all_video_formats:
            print("No valid videos could be processed.")
            return

        common_qualities = set(all_video_formats[0]['formats'].keys())
        for video in all_video_formats[1:]:
            common_qualities.intersection_update(set(video['formats'].keys()))

        if not common_qualities:
            print("\nNo uniform quality found across all videos.")
            print("Defaulting to the best available individual qualities.")
            format_str = "bestaudio/best" if is_audio else "bestvideo+bestaudio/best"
            
            confirm = input("Proceed with best available configuration? (y/n): ")
            if confirm.lower() == 'y':
                download_path = get_user_download_path()
                download_media(url, format_str, is_audio, playlist_info.get('title'), download_path)
            return

        while True:
            print("\nCommon Qualities Available:")
            qualities_list = list(common_qualities)
            for i, q in enumerate(qualities_list):
                print(f"[{i + 1}] {q}")

            try:
                choice = int(input("\nChoose the quality number for the playlist: ")) - 1
                if not (0 <= choice < len(qualities_list)):
                    print("Invalid choice number. Try again.")
                    continue
            except ValueError:
                print("Please enter a valid choice number.")
                continue

            selected_quality = qualities_list[choice]
            print(f"\n--- Playlist Download Summary ({selected_quality}) ---")
            
            total_size = 0
            for video in all_video_formats:
                size_bytes = video['formats'][selected_quality]['size']
                total_size += size_bytes
                display_title = fix_text(video['title'][:50])
                print(f"- {display_title}... | {format_duration(video['duration'])} | ~{format_size(size_bytes)}")
                
            print(f"--------------------------------------------------")
            print(f"Total Combined Size: ~{format_size(total_size)}")
            
            confirm = input("\nProceed with download? Options -> Yes [y] / Cancel [n] / Change Quality [change]: ").strip().lower()
            
            if confirm == 'change':
                print("\nLooping back to quality selection...")
                continue
            elif confirm == 'y':
                if is_audio:
                    bitrate = selected_quality.replace('kbps', '')
                    format_str = f"bestaudio[abr<={bitrate}]"
                else:
                    res = selected_quality.replace('p', '')
                    format_str = f"bestvideo[height<={res}]+bestaudio/best"
                
                download_path = get_user_download_path()
                download_media(url, format_str, is_audio, playlist_info.get('title'), download_path)
                break
            else:
                print("Playlist download operation aborted.")
                break

    except Exception as e:
        print(f"Failed to fetch playlist: {e}")

def main():
    ensure_ffmpeg()

    print("========================================")
    print("      YouTube Downloader Production     ")
    print("========================================")
    
    while True:
        media_type = input("Do you want to download Audio or Video? (a/v): ").strip().lower()
        if media_type in ['a', 'v']:
            is_audio = (media_type == 'a')
            break
        print("Invalid input. Use 'a' or 'v'.")

    url = input("Paste YouTube URL: ").strip()

    if "playlist" in url.lower() or "&list=" in url.lower():
        process_playlist(url, is_audio)
    else:
        process_single_video(url, is_audio)
        
    # --- The Animated Signature Outro ---
    input("\nPress Enter to exit...")
    
    time.sleep(1.0)
    print("\n\t         ★  DEVELOPED BY  ★")
    time.sleep(1.0)
    
    print("\t ╔═════════════════════════════════╗")
    print("\t ║   M O H A M E D   R A D W A N   ║")
    print("\t ╚═════════════════════════════════╝\n")
    time.sleep(3.5)

if __name__ == "__main__":
    main()