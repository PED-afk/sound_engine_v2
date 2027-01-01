
from pathlib import Path
import json
import math
import time
import random

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import os
#hide pygame message and warning for out of date package
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pygame.pkgdata")

import subprocess
import sys

from logPrinter import printLog
from classes.display_v1 import Display


# ============================================================
# CONFIGURATION
# ============================================================

ROOTPATH = Path(__file__).resolve().parent

DEFINITIONS_DIR = ROOTPATH / "sounds" / "sound_defs"
REDEFINITIONS_DIR = ROOTPATH / "sounds" / "sound_defs" / "old_redone"
PLAYABLES_DIR = ROOTPATH / "sounds" / "playables"


# ============================================================
# OUTPUT SETTINGS
# ============================================================

OUTPUT_LAYOUT = "5.1"    # "4.1" or "5.1"
USE_CENTER = True         # Only affects 5.1
USE_SUBWOOFER = False   # Keep disabled

SAMPLE_RATE = 48000
CHUNK_SIZE = 1024

# Distance at which attenuation becomes very strong
DISTANCE_REFERENCE = 15.0

# Around 100 units away, sound is faint (~2.2% amplitude)
# Gain = 1 / (1 + (distance / DISTANCE_REFERENCE)^2)

# Speaker positions, square layout around listener (0, 0)
# Channel order in the exported WAV:
# FL, FR, RL, RR, LFE
SPEAKERS = [
    (-1,  1),  # Front Left  (FL)
    ( 1,  1),  # Front Right (FR)
    (-1, -1),  # Rear Left  (RL)
    ( 1, -1),  # Rear Right (RR)
]

LFE_CHANNEL = 4  # Fifth channel, left empty


def get_output_channels():
    if OUTPUT_LAYOUT == "4.1":
        return ["FL", "FR", "RL", "RR", "LFE"]

    elif OUTPUT_LAYOUT == "5.1":
        if USE_CENTER:
            return ["FL", "FR", "C", "LFE", "RL", "RR"]
        else:
            return ["FL", "FR", "RL", "RR", "LFE"]

    raise ValueError(f"Unsupported output layout: {OUTPUT_LAYOUT}")


def get_spatial_gains(position):
    x, y = position

    x = float(np.clip(x / 100.0, -1.0, 1.0))
    y = float(np.clip(y / 100.0, -1.0, 1.0))

    right = (x + 1.0) / 2.0
    front = (y + 1.0) / 2.0

    # Basic quad panning
    fl = (1 - right) * front
    fr = right * front
    rl = (1 - right) * (1 - front)
    rr = right * (1 - front)

    gains = {
        "FL": fl,
        "FR": fr,
        "RL": rl,
        "RR": rr,
        "C": 0.0,
        "LFE": 0.0,
    }

    # Center speaker only exists in 5.1 with USE_CENTER enabled
    if OUTPUT_LAYOUT == "5.1" and USE_CENTER:
        center = front * (1.0 - abs(x))
        gains["C"] = center

        # Reduce front left/right contribution when center is active
        gains["FL"] *= (1.0 - center)
        gains["FR"] *= (1.0 - center)

    # Keep overall panning power reasonably consistent
    power = sum(g * g for g in gains.values())

    if power > 0:
        scale = 1.0 / math.sqrt(power)
        gains = {key: value * scale for key, value in gains.items()}

    return gains



# ============================================================
# PATH / AUDIO HELPERS
# ============================================================

def resolve_path(path_string: str) -> Path:
    """Resolve an audio path relative to ROOTPATH."""
    # Support Windows-style paths even when running on Linux.
    normalized = path_string.replace("\\", "/")
    path = Path(normalized)

    if not path.is_absolute():
        path = ROOTPATH / path

    return path.resolve()

def load_audio(path: Path) -> np.ndarray:
    """Load audio and convert to mono float32 at SAMPLE_RATE."""
    audio, sr = sf.read(path, dtype="float32", always_2d=True)

    # Convert stereo/multichannel input to mono for positional panning.
    audio = audio.mean(axis=1)

    if sr != SAMPLE_RATE:
        gcd = math.gcd(sr, SAMPLE_RATE)
        audio = resample_poly(
            audio,
            SAMPLE_RATE // gcd,
            sr // gcd
        ).astype(np.float32)

    return audio


#AUDIO_EXTENSIONS = {".wav", ".flac", ".ogg", ".aiff", ".aif", ".mp3"}
AUDIO_EXTENSIONS = {".wav", ".mp3"}

def resolve_language_path(path: Path, lang: str) -> Path:
    """Apply the existing eng-to-language folder substitution."""
    if lang == "eng":
        return path
    parts = [lang if part == "eng" else part for part in path.parts]
    return Path(*parts)

def get_audio_choices(path: Path) -> list[Path]:
    """Return the file itself, or supported audio files in a folder."""
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted(
            candidate for candidate in path.iterdir()
            if candidate.is_file() and candidate.suffix.lower() in AUDIO_EXTENSIONS
        )
    return []


# ============================================================
# POSITION / SPATIAL AUDIO
# ============================================================
def get_position(
        t,
        start,
        end,
        speed,
        move_start,
        orbit_mode=False,
        orbit_distance=0
    ):
    """
    Linear movement or circular orbit.

    Linear mode:
        SPEED = units per second

    Orbit mode:
        SPEED = degrees per second
        DIST = orbit radius
    """

    if t <= move_start:
        if orbit_mode:
            return np.array([orbit_distance, 0.0])

        return np.asarray(start, dtype=float)

    elapsed = t - move_start

    if orbit_mode:
        angle = math.radians(speed * elapsed)

        x = orbit_distance * math.cos(angle)
        y = orbit_distance * math.sin(angle)

        return np.array([x, y])

    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)

    direction = end - start
    distance = np.linalg.norm(direction)

    if distance == 0 or speed <= 0:
        return start

    travel_time = distance / speed
    progress = min(elapsed / travel_time, 1.0)

    return start + direction * progress

def spatial_gains(position):
    """
    Bilinear panning between the four square speakers.

    Position x/y is mapped to [-1, 1].
    Outside the speaker square, position is clamped.
    """
    x, y = position

    x = float(np.clip(x / 100.0, -1.0, 1.0))
    y = float(np.clip(y / 100.0, -1.0, 1.0))

    # Convert to 0..1 coordinates
    right = (x + 1.0) / 2.0
    front = (y + 1.0) / 2.0

    # FL, FR, RL, RR
    gains = np.array([
        (1 - right) * front,        # FL
        right * front,              # FR
        (1 - right) * (1 - front),  # RL
        right * (1 - front),        # RR
    ], dtype=np.float32)

    return gains

def distance_gain(position):
    """Distance attenuation, with a faint sound at 100 units."""
    distance = np.linalg.norm(position)

    return 1.0 / (
        1.0 + (distance / DISTANCE_REFERENCE) ** 2
    )


# ============================================================
# JSON PROCESSING / MIXING
# ============================================================
def generate_sound(definition_path: Path, lang:str="eng"):
    with actives_lock:
        actives["O"].append(definition_path.name)
    try:
        printLog("debug",f"Started generating {definition_path}")
        with open(definition_path, "r", encoding="utf-8") as f:
            definition = json.load(f)

        name = definition["NAME"]
        subtitle = definition.get("SUBTITLE", "")

        speed = float(definition.get("SPEED", 0))
        movement_delay = float(definition.get("WAIT_BEFORE_MOVE", 0))

        orbit_mode = "START" not in definition

        if orbit_mode:
            if "DIST" not in definition or "SPEED" not in definition:
                raise ValueError("Orbit mode requires DIST and SPEED")

            orbit_distance = float(definition["DIST"])

            if orbit_distance < 0:
                raise ValueError("DIST cannot be negative")

            start = None
            end = None

        else:
            start = definition["START"]
            end = definition["END"]
            orbit_distance = None
        
        master_volume = float(definition.get("VOLUME", 1.0))
        # Maximum total playback duration (seconds).
        # None means unlimited.
        max_duration = definition.get("MAX_DUR")
        if max_duration is not None:
            max_duration = max(0.0, float(max_duration))
        sounds = definition.get("SOUNDS", [])

        # Resolve each sound source. A PATH may refer to one audio file or a folder.
        # Folder contents are selected independently for every scheduled playback.
        loaded_sounds = []

        for sound in sounds:
            raw_path = sound["PATH"].removeprefix("d:\\Python_Projects\\sound_engine_v2\\").removeprefix("d:\\\\Python_Projects\\\\sound_engine_v2\\\\")
            source_path = resolve_path(raw_path)
            source_path = resolve_language_path(source_path, lang)
            choices = get_audio_choices(source_path)

            if not choices:
                printLog("warning",f"Missing audio file or empty folder in sound {definition_path.name}: {source_path}")
                continue

            times = max(1, int(sound.get("TIMES", 1)))
            wait = max(0.0, float(sound.get("WAIT", 0)))
            wait_before = max(0.0, float(sound.get("WAIT_BEFORE", 0)))
            volume = float(sound.get("VOLUME", 1.0))

            wait_for_prev = "WAIT_FOR_PREV" in sound
            start_with_prev = "START_WITH_PREV" in sound

            loaded_sounds.append({
                "choices": choices,
                "times": times,
                "wait": wait,
                "wait_before": wait_before,
                "wait_for_prev": wait_for_prev,
                "start_with_prev": start_with_prev,
                "volume": volume,
            })

        if not loaded_sounds:
            printLog("error",f"No valid sounds in {definition_path.name}")
            return

        # Calculate when each subsound should play. For folder sources, choose and
        # load a fresh random file for every repeat (not once per TIMES group).
        scheduled = []
        total_duration = 0.0
        previous_end_time = 0.0
        previous_start_time = 0.0

        for sound in loaded_sounds:
            if sound["start_with_prev"]:
                play_time = previous_start_time
            elif sound["wait_for_prev"]:
                play_time = previous_end_time
            else:
                play_time = sound["wait_before"]

            first_start_time = play_time
            last_end_time = play_time

            for repeat in range(sound["times"]):
                # Do not start any new sounds after MAX_DUR.
                if max_duration is not None and play_time >= max_duration:
                    break

                selected_path=random.choice(sound["choices"])
                try:
                    audio=load_audio(selected_path)
                except Exception as exc:
                    printLog("error",f"Could not load {selected_path}: {exc}")
                    continue

                sound_duration = len(audio) / SAMPLE_RATE
                scheduled.append({
                    "audio": audio,
                    "start_time": play_time,
                    "volume": sound["volume"],
                })
                total_duration = max(total_duration,play_time + sound_duration)
                last_end_time = play_time + sound_duration
                play_time += sound_duration + sound["wait"]

            if scheduled:
                previous_start_time = first_start_time
                previous_end_time = last_end_time

        if total_duration <= 0:
            printLog("warning",f"Empty sound: {name}")
            return

        total_frames = int(math.ceil(total_duration * SAMPLE_RATE))

        if not orbit_mode:
            # Check whether the sound has enough time to reach END
            travel_distance = np.linalg.norm(
                np.asarray(end, dtype=float) - np.asarray(start, dtype=float)
            )
            travel_time = travel_distance / speed if speed > 0 else float("inf")
            arrival_time = movement_delay + travel_time
            if total_duration >= arrival_time:
                pass
                #print(f"[REACHED END] {name}: {end} (at {arrival_time:.2f}s)")
            else:
                printLog("warning",f"{name} did not reach end point:")
                printLog("info_ext",f"Stopped at: {get_position(total_duration, start, end, speed, movement_delay).tolist()}")
                printLog("info_ext",f"Should have ended at: {end}")



        # Output channels: FL, FR, RL, RR, LFE
        #output = np.zeros((total_frames, 5), dtype=np.float32)
        channels = get_output_channels()
        channel_count = len(channels)

        output = np.zeros(
            (total_frames, channel_count),
            dtype=np.float32
        )

        # Mix each sound into the output
        for item in scheduled:
            audio = item["audio"]
            sound_start = int(item["start_time"] * SAMPLE_RATE)
            sound_volume = item["volume"]

            audio_frames = len(audio)

            for offset in range(0, audio_frames, CHUNK_SIZE):
                chunk = audio[offset:offset + CHUNK_SIZE]

                if len(chunk) == 0:
                    continue

                absolute_start = sound_start + offset
                absolute_end = min(absolute_start + len(chunk), total_frames)

                if absolute_start >= total_frames:
                    break

                chunk = chunk[:absolute_end - absolute_start]
                frames = len(chunk)

                # Absolute time of every sample in this chunk
                times = (
                    np.arange(absolute_start, absolute_start + frames)
                    / SAMPLE_RATE
                )
                # Spatial position and attenuation
                positions = np.array([
                    get_position(
                        t,
                        start,
                        end,
                        speed,
                        movement_delay,
                        orbit_mode,
                        orbit_distance if orbit_mode else 0
                    )
                    for t in times
                ])

                distances = np.linalg.norm(positions, axis=1)

                attenuations = 1.0 / (
                    1.0 + (distances / DISTANCE_REFERENCE) ** 2
                )

                # Get speaker gains for each sample
                speaker_gains = [
                    get_spatial_gains(position)
                    for position in positions
                ]

                # Convert gains into output channel order
                gains = np.array([
                    [speaker_gains[i].get(channel, 0.0) for channel in channels]
                    for i in range(len(chunk))
                ], dtype=np.float32)

                # Mix audio into channels
                mixed = (
                    chunk[:, None]
                    * gains
                    * attenuations[:, None]
                    * sound_volume
                    * master_volume
                )

                output[absolute_start:absolute_end] += mixed

        # Prevent clipping without distorting relative mix
        peak = np.max(np.abs(output))

        if peak > 1.0:
            output /= peak

        # Save WAV
        PLAYABLES_DIR.mkdir(parents=True, exist_ok=True)

        output_path = (PLAYABLES_DIR / f"{name}.wav").resolve()

        sf.write(
            output_path,
            output,
            SAMPLE_RATE,
            subtype="PCM_24"
        )

        # Save metadata
        metadata = {
            "NAME": name,
            "PATH": str(output_path),
            "SUBTITLE": subtitle,
            "LENGTH": float(total_duration),
        }

        metadata_path = PLAYABLES_DIR / f"{name}.json"

        with open(metadata_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=4, ensure_ascii=False)

        printLog("info",f"{name} completed.")
        printLog("info_ext",f"Saved to: {output_path}")
        printLog("info_ext",f"Duration: {total_duration:.2f}s")
    finally:
        with actives_lock:
            if definition_path.name in actives["O"]:
                actives["O"].remove(definition_path.name)


# ============================================================
# MAIN
# ============================================================

def main(lang:str,genWhat:list[bool]=[True,True]):
    PLAYABLES_DIR.mkdir(parents=True, exist_ok=True)

    if not DEFINITIONS_DIR.exists():
        printLog("error",f"Folder not found: {DEFINITIONS_DIR}")
        return

    definition_files=[]
    # Only JSON files in this folder; ignore subdirectories.
    if genWhat[0]:
        definition_files += sorted(DEFINITIONS_DIR.glob("*.json"))

    #redone old files
    if genWhat[1]:
        definition_files += sorted(REDEFINITIONS_DIR.glob("*.json"))

    SoundDefLen=len(definition_files)
    printLog("info",f"Found {SoundDefLen} sound definitions.")

    printLog("info",f"CPU count: {os.cpu_count()}")
    MAX_WORKERS=10
    printLog("input","Used CPU count (int): ",end="")
    MAX_WORKERS=int(input(""))
    CPU_COUNT=os.cpu_count() or 4
    max_workers=min(CPU_COUNT, MAX_WORKERS, len(definition_files))
    if max_workers==0:
        printLog("info","No sound definitions found or max_worker is set incorrectly.")
        return
    printLog("info",f"Generating with {max_workers} threads...\n")
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures={executor.submit(generate_sound, path, lang): path for path in definition_files}
        pending=set(futures.keys())
        while pending:
            tick_start=time.perf_counter()
            finished={future for future in pending if future.done()}

            for future in finished:
                definition_path = futures[future]
                try:
                    future.result()
                    printLog("log", f"Finished {definition_path.name}")
                except Exception as e:
                    printLog("error", f"{definition_path.name}: {e}")
            pending-=finished
            actives["O"][0]=f"Done: {SoundDefLen-len(pending)}/{SoundDefLen}"
            screen.tick(actives,boldFirst=True)
            
            elapsed=time.perf_counter()-tick_start
            sleep_time=SCREEN_TICK_INTERVAL-elapsed
            if pending and sleep_time>0:
                time.sleep(sleep_time)
    printLog("log", "Finished generating playables.")


if __name__ == "__main__":
    from logPrinter.logPrinter import Logger
    from constants import IGNORE_LOG_TYPES
    logger=Logger(IGNORE_LOG_TYPES)
    logger.printLog("log","Running generator version 2.")
    logger.printLog("log","Newer version available. Switching to generator v3.")
    ROOTPATH = Path(__file__).resolve().parent
    NEXT=ROOTPATH / "generator_v3.py"
    subprocess.Popen([sys.executable, NEXT],start_new_session=True)
    exit()
    
    doEng=True
    genThis=[True,True]
    printLog("input","Gen new sound definitions (Y/n): ",end="")
    genThis[0]=(True if input("").lower()[0]=="y" else False)
    printLog("input","Gen old sound definitions (Y/n): ",end="")
    genThis[1]=(True if input("").lower()[0]=="y" else False)
    
    actives = {"O": ["Done: 0/0",""]}
    actives_lock = threading.Lock()
    SCREEN_TICK_INTERVAL=1/20
    
    startTime=time.time()
    screen=Display(frame=True,sizable=True,name="Generation")
    if doEng:
        main(lang="eng",genWhat=genThis)
    else:
        main(lang="hun",justNew=genThis)
    elapsed=time.time()-startTime
    if elapsed<60:
        dis=elapsed
        me="s"
    elif elapsed/60<60:
        dis=elapsed/60
        me="min"
    else:
        dis=elapsed/60/60
        me="h"
    print("")
    printLog("log2",f"Generation time: {dis} {me}")
    print("")



