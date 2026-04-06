import static_ffmpeg.run, sys, shutil, os
ffmpeg_path, ffprobe_path = static_ffmpeg.run.get_or_fetch_platform_executables_else_raise()

t1 = os.path.join(os.path.dirname(sys.executable), 'ffmpeg.exe')
t2 = os.path.join(os.path.dirname(sys.executable), 'ffprobe.exe')

print(f"Copying FFmpeg from {ffmpeg_path} to {t1}")
shutil.copy(ffmpeg_path, t1)

print(f"Copying FFprobe from {ffprobe_path} to {t2}")
shutil.copy(ffprobe_path, t2)

print("FFmpeg and FFprobe binaries globally installed in venv!")
