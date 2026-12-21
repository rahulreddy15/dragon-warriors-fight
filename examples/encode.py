"""Five-second synthetic H.264 test using the optional examples/ffmpeg image."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

with tempfile.TemporaryDirectory() as work:
    dest = Path(work) / "clip.mp4"
    start = time.monotonic()
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=duration=5:size=1280x720:rate=24", "-an", "-c:v", "libx264",
                    "-threads", "1", "-preset", "veryfast", "-crf", "23", str(dest)], check=True)
    elapsed = time.monotonic() - start
    meta = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,nb_frames",
        "-of", "json", str(dest)]))["streams"][0]
    if meta["codec_name"] != "h264" or int(meta["nb_frames"]) != 120:
        raise RuntimeError(f"Unexpected file: {meta}")
    print(json.dumps({"node": os.environ["NODE_NAME"], "index": int(os.environ["JOB_COMPLETION_INDEX"]),
                      "fps": round(120 / elapsed, 1), "bytes": dest.stat().st_size}))
