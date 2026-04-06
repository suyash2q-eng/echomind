import imageio_ffmpeg, shutil, os, sys
p = imageio_ffmpeg.get_ffmpeg_exe()
t = os.path.join(os.path.dirname(sys.executable), 'ffmpeg.exe')
if not os.path.exists(t):
    shutil.copy(p, t)
    print('Copied FFmpeg to', t)
else:
    print('Already exists')
