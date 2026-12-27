

import time
from pathlib import Path

import os
#hide pygame message and warning for out of date package
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pygame.pkgdata")

from classes.display_v1 import Display
from json_manipulator import load_json

ROOTPATH = Path(__file__).resolve().parent
UPDATE_INTERVAL=load_json(ROOTPATH / "data"  / "u.json")["u"]
UPDATE_INTERVAL_ERROR=UPDATE_INTERVAL/10

def main():
    run=1
    subtitles={}
    display=Display(size=[1000,700],frame=True,sizable=True,name="Subtitles",screenDef={"BG":(10,10,10),"LC":(255,255,255),"CR":()})
    while run==1:
        if (time.time() - UPDATE_INTERVAL / 2) % UPDATE_INTERVAL <UPDATE_INTERVAL_ERROR:
            try:
                subtitles=load_json(ROOTPATH / "data"  / "subtitles.json")
            except Exception as e:
                print("second can't read 1\nrace condition\n")
            try:
                run=load_json(ROOTPATH / "data"  / "run.json")["run"]
            except Exception as e:
                print("second can't read 2\nrace condition\n")
        display.tick({"O":subtitles},second=True)


if __name__ == "__main__":
    main()
