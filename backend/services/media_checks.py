"""Advisory local checks on actual delivered pixels, plus explicit manual sign-off."""
import subprocess
import numpy as np
from PIL import Image
from imageio_ffmpeg import get_ffmpeg_exe


def fingerprint(filename):
    with Image.open(filename) as photo:
        gray = np.array(photo.convert("L").resize((9,8),Image.Resampling.LANCZOS))
        return np.packbits(gray[:,1:]>gray[:,:-1]).tobytes().hex()


def inspect_frames(filename, seconds):
    # Sample beyond the opening slate and through the end of the reel.
    try:
        command = [get_ffmpeg_exe(), "-v","error","-i",str(filename),"-vf",
                   f"fps=12/{max(1,seconds)},scale=90:160,format=gray",
                   "-frames:v","12","-f","rawvideo","pipe:1"]
        data = subprocess.run(command, capture_output=True, timeout=35, check=True).stdout
        frames = np.frombuffer(data,dtype=np.uint8).reshape((-1,160,90)).astype(float)
        if len(frames)<10:
            return "Too few frames decoded. Watch the whole reel before approval."
        if any(frame.std()<5 or frame.mean()<9 or frame.mean()>246 for frame in frames):
            return "A sampled frame looks blank or severely exposed. Check playback."
        if (np.abs(np.diff(frames,axis=0)).mean(axis=(1,2))<1).sum()>=7:
            return "Most sampled frames look identical. Check for frozen footage."
        return ""
    except (OSError,ValueError,subprocess.SubprocessError):
        return "Frame sampling unavailable. Check playback manually."
