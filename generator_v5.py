from pathlib import Path
import json
import math
import os

#Hide pygame's support prompt and its outdated-package warning.
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"]="1"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pygame.pkgdata")

import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from own_print import printLog
from classes.display_v1 import Display


ROOTPATH=Path(__file__).resolve().parent

DEFINITIONS_DIR=ROOTPATH/"sounds"/"sound_defs"
REDEFINITIONS_DIR=DEFINITIONS_DIR/"old_redone"
PLAYABLES_DIR=ROOTPATH/"sounds"/"playables"



OUTPUT_LAYOUT="5.1"       #"4.1" or "5.1"
USE_CENTER=True           #Only affects 5.1
USE_SUBWOOFER=False       #Retained for compatibility; LFE remains empty

SAMPLE_RATE=48000
CHUNK_SIZE=1024

DISTANCE_REFERENCE=15.0 #at this distance sound is at 50%
SCREEN_TICK_INTERVAL=1/20


AUDIO_EXTENSIONS={".wav", ".mp3"}


def get_output_channels():
    if OUTPUT_LAYOUT=="4.1":
        return ["FL", "FR", "LFE", "RL", "RR"]

    if OUTPUT_LAYOUT=="5.1":
        if USE_CENTER:
            return ["FL", "FR", "C", "LFE", "RL", "RR"]
        return ["FL", "FR", "C", "LFE", "RL", "RR"]

    raise ValueError(f"Unsupported output layout: {OUTPUT_LAYOUT}")

def _mute_opposite_quadrant(gains, x, y):
    """
    Mute the speaker diagonally opposite the source's quadrant.

    Coordinates use:
        +x=right, -x=left
        +y=front, -y=rear

    Examples:
        (+x, +y) -> mute RL
        (-x, +y) -> mute RR
        (+x, -y) -> mute FL
        (-x, -y) -> mute FR

    On either axis (x==0 or y==0), there is no unique opposite
    quadrant, so no diagonal speaker is forcibly muted.
    """
    if x > 0.0 and y > 0.0:
        gains["RL"]=0.0
    elif x < 0.0 and y > 0.0:
        gains["RR"]=0.0
    elif x > 0.0 and y < 0.0:
        gains["FL"]=0.0
    elif x < 0.0 and y < 0.0:
        gains["FR"]=0.0
    return gains

def get_spatial_gains(position):
    """Return normalized speaker gains for one x/y position."""
    x, y=position
    x=float(np.clip(x/100.0, -1.0, 1.0))
    y=float(np.clip(y/100.0, -1.0, 1.0))

    right=(x+1.0)/2.0
    front=(y+1.0)/2.0

    gains={
        "FL": (1.0-right)*front,
        "FR": right*front,
        "RL": (1.0-right)*(1.0-front),
        "RR": right*(1.0-front),
        "C": 0.0,
        "LFE": 0.0,
    }

    _mute_opposite_quadrant(gains, x, y)

    if OUTPUT_LAYOUT=="5.1" and USE_CENTER:
        center=front*(1.0-abs(x))
        gains["C"]=center
        gains["FL"]*=1.0-center
        gains["FR"]*=1.0-center

    power=sum(value*value for value in gains.values())
    if power>0.0:
        scale=1.0/math.sqrt(power)
        gains={key: value*scale for key, value in gains.items()}

    return gains

def resolve_path(path_string: str) -> Path:
    """Resolve an audio path relative to ROOTPATH."""
    normalized=str(path_string).replace("\\", "/")
    path=Path(normalized)
    if not path.is_absolute():
        path=ROOTPATH / path
    return path.resolve()

def load_audio(path: Path) -> np.ndarray:
    """Load audio and convert it to mono float32 at SAMPLE_RATE."""
    audio, sample_rate=sf.read(path, dtype="float32", always_2d=True)
    audio=audio.mean(axis=1)

    if sample_rate!=SAMPLE_RATE:
        divisor=math.gcd(sample_rate, SAMPLE_RATE)
        audio=resample_poly(
            audio,
            SAMPLE_RATE//divisor,
            sample_rate//divisor,
        ).astype(np.float32, copy=False)
    return np.asarray(audio, dtype=np.float32)

def resolve_language_path(path: Path, lang: str) -> Path:
    """Apply the existing eng-to-language folder substitution."""
    if lang=="eng":
        return path
    return Path(*(lang if part=="eng" else part for part in path.parts))

def get_audio_choices(path: Path) -> list[Path]:
    """Return the file itself, or supported audio files in a folder."""
    if path.is_file():
        return [path]

    if path.is_dir():
        return sorted(
            candidate
            for candidate in path.iterdir()
            if candidate.is_file()
            and candidate.suffix.lower() in AUDIO_EXTENSIONS
        )
    return []



def get_position(
    t,
    start,
    end,
    speed,
    move_start,
    orbit_mode=False,
    orbit_distance=0,
):
    """Calculate linear movement or circular orbit position."""
    if t <= move_start:
        if orbit_mode:
            return np.array([orbit_distance, 0.0])
        return np.asarray(start, dtype=float)

    elapsed=t-move_start

    if orbit_mode:
        angle=math.radians(speed*elapsed)
        return np.array([
            orbit_distance*math.cos(angle),
            orbit_distance*math.sin(angle),
        ])

    start_array=np.asarray(start, dtype=float)
    end_array=np.asarray(end, dtype=float)

    direction=end_array-start_array
    distance=np.linalg.norm(direction)

    if distance==0 or speed <= 0:
        return start_array

    travel_time=distance/speed
    progress=min(elapsed/travel_time, 1.0)
    return start_array+direction*progress

def spatial_gains(position):
    """Legacy four-speaker bilinear panning helper, with quadrant muting."""
    x, y=position
    x=float(np.clip(x/100.0, -1.0, 1.0))
    y=float(np.clip(y/100.0, -1.0, 1.0))

    right=(x+1.0)/2.0
    front=(y+1.0)/2.0

    gains={
        "FL": (1.0-right)*front,
        "FR": right*front,
        "RL": (1.0-right)*(1.0-front),
        "RR": right*(1.0-front),
        "C": 0.0,
        "LFE": 0.0,
    }
    _mute_opposite_quadrant(gains, x, y)

    values=np.array(
        [gains["FL"], gains["FR"], gains["RL"], gains["RR"]],
        dtype=np.float32,
    )
    power=float(np.sum(values*values))
    if power > 0.0:
        values /= math.sqrt(power)
    return values

def distance_gain(position):
    """Distance attenuation, with a faint sound at 100 units."""
    distance=np.linalg.norm(position)
    return 1.0/(1.0+(distance/DISTANCE_REFERENCE)**2)

def _positions_for_frames(
    frame_indices,
    start,
    end,
    speed,
    move_start,
    orbit_mode,
    orbit_distance,
):
    """Vectorized equivalent of get_position() for a set of sample frames."""
    times=frame_indices.astype(np.float64)/SAMPLE_RATE
    elapsed=times-move_start

    if orbit_mode:
        positions=np.empty((len(times), 2), dtype=np.float64)
        before_move=times <= move_start
        positions[before_move, 0]=orbit_distance
        positions[before_move, 1]=0.0

        angles=np.radians(speed*elapsed[~before_move])
        positions[~before_move, 0]=orbit_distance*np.cos(angles)
        positions[~before_move, 1]=orbit_distance*np.sin(angles)
        return positions

    start_array=np.asarray(start, dtype=np.float64)
    end_array=np.asarray(end, dtype=np.float64)
    direction=end_array-start_array
    distance=np.linalg.norm(direction)

    if distance==0.0 or speed <= 0.0:
        return np.broadcast_to(start_array, (len(times), 2)).copy()

    travel_time=distance/speed
    progress=np.clip(elapsed/travel_time, 0.0, 1.0)
    progress[times <= move_start]=0.0
    return start_array[None, :]+progress[:, None]*direction[None, :]

def _spatial_coefficients(
    frame_start,
    frame_end,
    channels,
    start,
    end,
    speed,
    movement_delay,
    orbit_mode,
    orbit_distance,
):
    """
    Calculate per-frame channel gains and distance attenuation.

    Spatial coefficients are calculated once per output chunk and reused
    by every sound overlapping that chunk.
    """
    frame_indices=np.arange(frame_start, frame_end, dtype=np.int64)
    positions=_positions_for_frames(
        frame_indices,
        start,
        end,
        speed,
        movement_delay,
        orbit_mode,
        orbit_distance,
    )

    x=np.clip(positions[:, 0]/100.0, -1.0, 1.0)
    y=np.clip(positions[:, 1]/100.0, -1.0, 1.0)

    right=(x+1.0)/2.0
    front=(y+1.0)/2.0

    fl=(1.0-right)*front
    fr=right*front
    rl=(1.0-right)*(1.0-front)
    rr=right*(1.0-front)
    center=np.zeros_like(fl)

    #Mute the diagonally opposite speaker for each non-axis quadrant.
    #This is deliberately applied before normalization.
    positive_x=x > 0.0
    negative_x=x < 0.0
    positive_y=y > 0.0
    negative_y=y < 0.0

    rl[positive_x & positive_y]=0.0
    rr[negative_x & positive_y]=0.0
    fl[positive_x & negative_y]=0.0
    fr[negative_x & negative_y]=0.0

    if OUTPUT_LAYOUT=="5.1" and USE_CENTER:
        center=front*(1.0-np.abs(x))
        fl*=1.0-center
        fr*=1.0-center

    #Normalize using only active speaker gains. LFE remains silent.
    power=fl*fl+fr*fr+rl*rl+rr*rr+center*center
    scale=np.ones_like(power)
    valid=power > 0.0
    scale[valid]=1.0/np.sqrt(power[valid])

    speaker_gains={
        "FL": fl*scale,
        "FR": fr*scale,
        "RL": rl*scale,
        "RR": rr*scale,
        "C": center*scale,
        "LFE": np.zeros_like(fl),
    }

    distances=np.linalg.norm(positions, axis=1)
    attenuation=1.0/(
        1.0+(distances/DISTANCE_REFERENCE)**2
    )

    coefficients=np.column_stack([
        speaker_gains.get(channel, np.zeros_like(attenuation))
        for channel in channels
    ])
    coefficients*=attenuation[:, None]
    return coefficients.astype(np.float32, copy=False)




def _parse_wait(wait_value, definition_name):
    """Parse a fixed wait or a random wait expressed as 'rMIN;MAX'."""
    if isinstance(wait_value, str):
        if not wait_value.startswith("r"):
            logger.printLog("warning",f"Random wait is a string but is not formatted correctly in {definition_name}. Defaulting to 0.0.")
            return 0.0

        try:
            limits=wait_value[1:].split(";")
            if len(limits)!=2:
                raise ValueError("Expected two limits")
            lower=float(limits[0])
            upper=float(limits[1])
            if lower > upper:
                logger.printLog("warning",f"Random wait lower limit is bigger than upper limit in {definition_name}. Defaulting to lower limit.")
                return lower
            return ("random", lower, upper)
        except (TypeError, ValueError):
            logger.printLog("warning",f"Invalid random wait in {definition_name}. Defaulting to 0.0.")
            return 0.0

    return max(0.0, float(wait_value))

def _choose_wait(wait_value):
    if isinstance(wait_value, tuple) and wait_value[0]=="random":
        return round(random.uniform(wait_value[1], wait_value[2]), 3)
    return wait_value


def generate_sound(definition_path: Path, lang: str="eng"):
    with actives_lock:
        actives["OC"].update({definition_path.name: 0.0})

    try:
        logger.printLog("debug", f"Started generating {definition_path}")

        with open(definition_path, "r", encoding="utf-8") as file:
            definition=json.load(file)

        name=definition["NAME"]
        subtitle=definition.get("SUBTITLE", "")

        speed=float(definition.get("SPEED", 0))
        movement_delay=float(definition.get("WAIT_BEFORE_MOVE", 0))
        orbit_mode="START" not in definition

        with actives_lock:
            actives["OC"][definition_path.name]=0.1

        if orbit_mode:
            if "DIST" not in definition or "SPEED" not in definition:
                raise ValueError("Orbit mode requires DIST and SPEED")

            orbit_distance=float(definition["DIST"])
            if orbit_distance < 0:
                raise ValueError("DIST cannot be negative")
            start=None
            end=None
        else:
            start=definition["START"]
            end=definition["END"]
            orbit_distance=None

        master_volume=float(definition.get("VOLUME", 1.0))

        #None means unlimited playback duration.
        max_duration=definition.get("MAX_DUR")
        if max_duration is not None:
            max_duration=max(0.0, float(max_duration))

        sounds=definition.get("SOUNDS", [])

        #Decode/resample each selected path at most once per definition.
        audio_cache: dict[Path, np.ndarray]={}
        loaded_sounds=[]

        with actives_lock:
            actives["OC"][definition_path.name]=0.2

        for sound in sounds:
            raw_path=sound["PATH"]
            raw_path=raw_path.removeprefix("d:\\Python_Projects\\sound_engine_v2\\").removeprefix("d:\\\\Python_Projects\\\\sound_engine_v2\\\\")

            source_path=resolve_language_path(
                resolve_path(raw_path),
                lang,
            )
            choices=get_audio_choices(source_path)

            if not choices:
                logger.printLog("warning",f"Missing audio file or empty folder in sound {definition_path.name}: {source_path}")
                continue

            fade=sound.get("FADE") or {}

            def get_fade_duration(direction):
                enabled_or_duration=fade.get(direction, False)
                if isinstance(enabled_or_duration, bool):
                    if not enabled_or_duration:
                        return 0.0
                    duration=fade.get(f"{direction}_DUR", 0.0)
                else:
                    duration=enabled_or_duration
                return max(0.0, float(duration))

            wait=_parse_wait(sound.get("WAIT", 0), definition_path.name)

            loaded_sounds.append({
                "choices": choices,
                "times": max(1, int(sound.get("TIMES", 1))),
                "wait": wait,
                "wait_before": max(0.0, float(sound.get("WAIT_BEFORE", 0))),
                "wait_for_prev": "WAIT_FOR_PREV" in sound,
                "start_with_prev": "START_WITH_PREV" in sound,
                "volume": float(sound.get("VOLUME", 1.0)),
                "fade_in": get_fade_duration("IN"),
                "fade_out": get_fade_duration("OUT"),
            })

        with actives_lock:
            actives["OC"][definition_path.name]=0.3

        if not loaded_sounds:
            logger.printLog("error", f"No valid sounds in {definition_path.name}")
            return

        scheduled=[]
        total_duration=0.0
        previous_end_time=0.0
        previous_start_time=0.0

        for sound in loaded_sounds:
            if sound["start_with_prev"]:
                play_time=previous_start_time
            elif sound["wait_for_prev"]:
                play_time=previous_end_time
            else:
                play_time=sound["wait_before"]

            first_start_time=play_time
            last_end_time=play_time

            for _ in range(sound["times"]):
                if max_duration is not None and play_time >= max_duration:
                    break

                selected_path=random.choice(sound["choices"]).resolve()

                try:
                    audio=audio_cache.get(selected_path)
                    if audio is None:
                        audio=load_audio(selected_path)
                        audio_cache[selected_path]=audio
                except Exception as exc:
                    logger.printLog("error", f"Could not load {selected_path}: {exc}")
                    continue

                sound_duration=len(audio)/SAMPLE_RATE
                scheduled.append({
                    "audio": audio,
                    "start_time": play_time,
                    "volume": sound["volume"],
                    "fade_in": sound["fade_in"],
                    "fade_out": sound["fade_out"],
                })

                total_duration=max(
                    total_duration,
                    play_time+sound_duration,
                )
                last_end_time=play_time+sound_duration
                play_time+=sound_duration+_choose_wait(sound["wait"])

            if scheduled:
                previous_start_time=first_start_time
                previous_end_time=last_end_time

        with actives_lock:
            actives["OC"][definition_path.name]=0.4

        if total_duration <= 0.0:
            logger.printLog("warning", f"Empty sound: {name}")
            return

        total_frames=int(math.ceil(total_duration*SAMPLE_RATE))

        if not orbit_mode:
            travel_distance=np.linalg.norm(
                np.asarray(end, dtype=float)-np.asarray(start, dtype=float)
            )
            travel_time=(
                travel_distance/speed if speed > 0 else float("inf")
            )
            arrival_time=movement_delay+travel_time

            if total_duration < arrival_time:
                stopped_at=get_position(
                    total_duration,
                    start,
                    end,
                    speed,
                    movement_delay,
                )
                logger.printLog("warn_low", f"{name} did not reach end point:")
                logger.printLog("info_ext", f"Stopped at: {stopped_at.tolist()}")
                logger.printLog("info_ext", f"Should have ended at: {end}")

        channels=get_output_channels()
        channel_count=len(channels)
        output=np.zeros((total_frames, channel_count), dtype=np.float32)

        mix_items=[]
        for item in scheduled:
            sound_start=int(item["start_time"]*SAMPLE_RATE)
            sound_end=min(
                sound_start+len(item["audio"]),
                total_frames,
            )
            if sound_start < total_frames and sound_end > sound_start:
                mix_items.append((
                    sound_start,
                    sound_end,
                    item["audio"],
                    item["volume"]*master_volume,
                    int(item["fade_in"]*SAMPLE_RATE),
                    int(item["fade_out"]*SAMPLE_RATE),
                ))

        with actives_lock:
            actives["OC"][definition_path.name]=0.5

        for chunk_start in range(0, total_frames, CHUNK_SIZE):
            chunk_end=min(chunk_start+CHUNK_SIZE, total_frames)

            spatial=_spatial_coefficients(
                chunk_start,
                chunk_end,
                channels,
                start,
                end,
                speed,
                movement_delay,
                orbit_mode,
                orbit_distance if orbit_mode else 0.0,
            )

            for (
                sound_start,
                sound_end,
                audio,
                volume,
                fade_in_frames,
                fade_out_frames,
            ) in mix_items:
                overlap_start=max(chunk_start, sound_start)
                overlap_end=min(chunk_end, sound_end)

                if overlap_start >= overlap_end:
                    continue

                audio_start=overlap_start-sound_start
                audio_end=audio_start+(overlap_end-overlap_start)

                output_start=overlap_start
                output_end=overlap_end
                spatial_start=overlap_start-chunk_start
                spatial_end=spatial_start+(overlap_end-overlap_start)

                audio_segment=audio[audio_start:audio_end]
                coefficients=spatial[spatial_start:spatial_end]

                #Each scheduled playback instance gets its own fade envelope.
                sample_indices=np.arange(
                    audio_start, audio_end, dtype=np.int64
                )
                envelope=np.ones(len(audio_segment), dtype=np.float32)

                if fade_in_frames > 0:
                    fade_in_gain=np.minimum(
                        sample_indices/fade_in_frames, 1.0
                    )
                    envelope*=fade_in_gain.astype(np.float32)

                if fade_out_frames > 0:
                    fade_out_gain=np.minimum(
                        (len(audio)-sample_indices)/fade_out_frames,
                        1.0,
                    )
                    envelope*=fade_out_gain.astype(np.float32)

                output[output_start:output_end]+=(
                    audio_segment[:, None]
                   *envelope[:, None]
                   *coefficients
                   *volume
                )

        with actives_lock:
            actives["OC"][definition_path.name]=0.6

        #Prevent clipping without changing relative mix balance.
        peak=float(np.max(np.abs(output)))
        if peak > 1.0:
            output /= peak

        #Save WAV.
        PLAYABLES_DIR.mkdir(parents=True, exist_ok=True)
        output_path=(PLAYABLES_DIR/f"{name}.wav").resolve()

        sf.write(
            output_path,
            output,
            SAMPLE_RATE,
            subtype="PCM_24",
        )

        with actives_lock:
            actives["OC"][definition_path.name]=0.7

        def formatedCurTime():
            """
            Returns the current time in Year-Month-Day Hour:Minute:Second format
            """
            return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        metadata={
            "NAME": name,
            "PATH": str(output_path),
            "SUBTITLE": subtitle,
            "LENGTH": float(total_duration),
            "GEN_VERSION":CUR_GEN_VERSION,
            "GEN_TIME":formatedCurTime(),
        }

        metadata_path=PLAYABLES_DIR/f"{name}.json"
        with open(metadata_path, "w", encoding="utf-8") as file:
            json.dump(metadata, file, indent=4, ensure_ascii=False)

        with actives_lock:
            actives["OC"][definition_path.name]=0.9

        logger.printLog("info", f"{name} completed.")
        logger.printLog("info_ext", f"Saved to: {output_path}")
        logger.printLog("info_ext", f"Duration: {total_duration:.2f}s")

        with actives_lock:
            actives["OC"][definition_path.name]=1.0

    finally:
        with actives_lock:
            actives["OC"].pop(definition_path.name, None)
        with finished_lock:
            finishedOnes.update({definition_path.name: 1.0})



def main(lang: str, genWhat: list[bool]=[True, True]):
    global start_time
    PLAYABLES_DIR.mkdir(parents=True, exist_ok=True)

    if not DEFINITIONS_DIR.exists():
        logger.printLog("error", f"Folder not found: {DEFINITIONS_DIR}")
        return

    definition_files=[]

    if genWhat[0]:
        definition_files.extend(sorted(DEFINITIONS_DIR.glob("*.json")))
    if genWhat[1]:
        definition_files.extend(sorted(REDEFINITIONS_DIR.glob("*.json")))

    sound_definition_count=len(definition_files)
    logger.printLog("info", f"Found {sound_definition_count} sound definitions.")
    logger.printLog("info", f"CPU count: {os.cpu_count()}")

    max_workers_input=10
    logger.printLog("input", "Used CPU count (int): ", end="")
    entered_workers=input("").strip()
    if entered_workers:
        max_workers_input=int(entered_workers)
    
    start_time=time.time()

    scDef={
        "BG": (10, 10, 10),
        "LC": (255, 255, 255),
        "CR": (
            (255, 0, 0),
            (255, 255, 0),
            (0, 255, 0),
        ),
    }
    screen=Display(frame=True,sizable=True,name="Generation",screenDef=scDef)

    cpu_count=os.cpu_count() or 4
    max_workers=min(cpu_count,max_workers_input,len(definition_files),)

    if max_workers <= 0:
        logger.printLog("info","No sound definitions found or max_worker is set incorrectly.")
        return

    logger.printLog("info", f"Generating with {max_workers} threads...\n")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures={executor.submit(generate_sound, path, lang): path for path in definition_files}
        pending=set(futures)

        while pending:
            tick_start=time.perf_counter()
            finished={future for future in pending if future.done()}

            for future in finished:
                definition_path=futures[future]
                try:
                    future.result()
                    logger.printLog("log", f"Finished {definition_path.name}")
                except Exception as exc:
                    logger.printLog("error", f"{definition_path.name}: {exc}")
                    import traceback
                    traceback.print_exc()

            pending-=finished

            completed=sound_definition_count-len(pending)
            color=(completed/sound_definition_count if sound_definition_count else 1.0)
            snapshot={"OC": {f"Done: {completed}/{sound_definition_count}": color,"": 1.0,}}

            with actives_lock:
                snapshot["OC"].update(actives["OC"].copy())
            with finished_lock:
                snapshot["OC"].update(finishedOnes.copy())

            screen.tick(snapshot, boldFirst=True)

            sleep_time=SCREEN_TICK_INTERVAL-(time.perf_counter()-tick_start)
            if pending and sleep_time > 0:
                time.sleep(sleep_time)

    logger.printLog("log", "Finished generating playables.")



if __name__=="__main__":
    from logPrinter.logPrinter import Logger
    from constants import IGNORE_LOG_TYPES
    logger=Logger(IGNORE_LOG_TYPES)
    CUR_GEN_VERSION=5
    logger.printLog("log", f"Running generator version {CUR_GEN_VERSION}.")
    
    doEng=True
    genThis=[True,True]
    logger.printLog("input","Gen new sound definitions (Y/n): ",end="")
    genThis[0]=(True if input("").lower()[0]=="y" else False)
    logger.printLog("input","Gen old sound definitions (Y/n): ",end="")
    genThis[1]=(True if input("").lower()[0]=="y" else False)

    actives={"OC": {}}
    actives_lock=threading.Lock()
    finishedOnes={}
    finished_lock=threading.Lock()

    global start_time
    start_time=time.time()
    if doEng:
        main(lang="eng", genWhat=genThis)
    else:
        main(lang="hun", genWhat=genThis)

    elapsed=time.time()-start_time
    if elapsed < 60:
        display_time=elapsed
        time_unit="s"
    elif elapsed / 60 < 60:
        display_time=elapsed/60
        time_unit="min"
    else:
        display_time=elapsed/60/60
        time_unit="h"

    print()
    logger.printLog("log2",f"\nGeneration time: {display_time} {time_unit}\n")
    logger.printLog("input","Done. Please confirm.",end="")
    input("")
