#use the jsons in playables to make the sound selector
#when adding new sounds generate them with generator.py

from classes.display import Display
from classes.sound import Sound
from json_manipulator import save_json, load_json
import time
import pygame
from pathlib import Path
import math

import os
#hide pygame message and warning for out of date package
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pygame.pkgdata")

import subprocess
import sys

def find_matching_indexes(sounds:list[str], query:str) -> list:
    """
    Returns indexes of items where item['name'] contains all characters from `query`
    in the given order (not necessarily consecutively).
    """
    query=query.lower()
    def name_matches(name, query):
        it=iter(name.lower())
        return all(char in it for char in query)
    return [
        item for item in sounds
        if name_matches(item, query)
    ]

def load_json_files(folder_path) -> dict:
    result={}
    for file_path in Path(folder_path).glob("*.json"):
        data=load_json(file_path)

        result[data["NAME"]]={
            "PATH": data["PATH"],
            "SUBTITLE": data["SUBTITLE"]
        }
    return result

def update_fadeouts(subt: dict, el:float) -> dict:
    def get_new_value(c,el):
        if c > 1.0:
            c = max(1.0, c - 0.1 * el / FADE_START_TIME)
        if c <= 1.0:
            c = max(0.0, c - el / FADE_TIME)
        return c

    new_subt={}
    for text, alp in subt.items():
        new_alpha=get_new_value(alp,el)
        if new_alpha > 0.0:
            new_subt[text]=new_alpha
    return new_subt


FADE_START_TIME=10
FADE_TIME=5
FADE_START_VAL=1.1

UPDATE_INTERVAL=0.1
UPDATE_INTERVAL=1/60
UPDATE_INTERVAL_ERROR=UPDATE_INTERVAL/10

ROOTPATH = Path(__file__).resolve().parent
DEFINITIONS_DIR = ROOTPATH / "sounds" / "playables"
SECOND_MAIN=ROOTPATH / "second_main.py"

PRESETS={
    "1":{"NAME":"Train","SOUNDS":("train_horn_far","train_horn_close","train_bell","train_passing","train_above")},
    "2":{"NAME":"Generator","SOUNDS":("generator_far","generator_mid","generator_close","trap_activate","trap_deactivate")},
    "3":{"NAME":"Antlion boss 1","SOUNDS":("cave_alarm_A1","cave_alarm_A2","cave_alarm_A3","cave_alarm_B1","cave_alarm_B2","cave_alarm_B3","cave_alarm_C1","cave_alarm_C2","cave_alarm_C3")},
    "4":{"NAME":"Antlion boss 2","SOUNDS":("cave_alarm_D1","cave_alarm_D2","cave_alarm_D3",)},
    "5":{"NAME":"Antlion nest","SOUNDS":("amb_antlion_nest","antlion_guardian","antlion_worker","antlion","antlion_grub","antlion_grub_die")},
    "6":{"NAME":"Ambiances","SOUNDS":("amb_forest_0","amb_antlion_nest_0")},
    "7":{"NAME":"","SOUNDS":()},
    "8":{"NAME":"","SOUNDS":()},
    "9":{"NAME":"","SOUNDS":()}
}
a=[]
for i in PRESETS:
    a.append(PRESETS[i]["NAME"])
PRESETS.update({"0":{"NAME":"","SOUNDS":tuple(a)}})

def main():
    activePreset=0
    save_json(ROOTPATH / "data"  / "subtitles.json",{})
    save_json(ROOTPATH / "data"  / "run.json",{"run":1})
    save_json(ROOTPATH / "data"  / "u.json",{"u":UPDATE_INTERVAL})
    subprocess.Popen([sys.executable, SECOND_MAIN],start_new_session=True)


    display=Display(size=[1500,800],frame=True,name="MAIN")
    
    run=True
    subtitles={}
    selectedIndex=0

    sounds=load_json_files(DEFINITIONS_DIR)
    soundNames=list(sounds.keys())

    soundPaths={}
    for sn in soundNames:
        soundPaths[sn]=sounds[sn]["PATH"]
    SoundE=Sound(soundPaths)
    del soundPaths

    SoundE.listAudioDevices()
    SoundE.testDevice=int(input("Choose a device to use for the quick listen feature. (the number of the device): "))
    #SoundE.testDevice=12
    rShiftLock=False
    
    typedStr=""

    lastTime=time.time()

    while run:
        matched=find_matching_indexes(soundNames,typedStr)
        matched.reverse()
        clippedMatched=matched[selectedIndex:]
        clippedMatched.insert(0,typedStr)
        run=display.tick({"O":clippedMatched,"P":PRESETS[str(activePreset)]},True)
        if time.time()%UPDATE_INTERVAL<UPDATE_INTERVAL_ERROR:
            el=time.time()-lastTime
            lastTime=time.time()
            subtitles=update_fadeouts(subtitles,el)
            subtitles={"subtitle":1.0,"felirat":10}
            try:
                save_json(ROOTPATH / "data"  / "subtitles.json",subtitles)
            except Exception as e:
                print("main can't write 1\nrace condition\n")
            try:
                save_json(ROOTPATH / "data"  / "run.json",{"run":(1 if run else 0)})
            except Exception as e:
                print("main can't write 2\nrace condition\n")
        events=display.getEvents()
        if events!=[]:
            pass
            #print(events)
        for e in events:
            if e.type==pygame.KEYDOWN:
                if e.key==pygame.K_UP: #scroll up
                    selectedIndex+=1
                    if selectedIndex>len(matched)-1:
                        selectedIndex=0
                if e.key==pygame.K_DOWN: #scroll down
                    selectedIndex-=1
                    if selectedIndex<0:
                        selectedIndex=len(matched)-1
                
                elif e.key==pygame.K_BACKSPACE: #delete key
                    typedStr=typedStr[:-1]
                elif e.key==pygame.K_RETURN: #send and play sound
                    soundName=matched[selectedIndex]
                    if soundName:
                        SoundE.play(soundName)
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                        typedStr=""
                elif e.key==pygame.K_DELETE: #stop all sound
                    SoundE.stop_all()
                elif e.key==pygame.K_RSHIFT: #test sound
                    if not rShiftLock:
                        rShiftLock=True
                        soundName=matched[selectedIndex]
                        if soundName:
                            SoundE.play(soundName,SoundE.testDevice)
                elif e.key==pygame.K_KP_0:
                    activePreset=0
                elif e.key==pygame.K_KP_1:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][0]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=1
                elif e.key==pygame.K_KP_2:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][1]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=2
                elif e.key==pygame.K_KP_3:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][2]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=3
                elif e.key==pygame.K_KP_4:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][3]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=4
                elif e.key==pygame.K_KP_5:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][4]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=5
                elif e.key==pygame.K_KP_6:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][5]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=6
                elif e.key==pygame.K_KP_7:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][6]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=7
                elif e.key==pygame.K_KP_8:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][7]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=8
                elif e.key==pygame.K_KP_9:
                    if activePreset!=0:
                        soundName=PRESETS[activePreset]["SOUNDS"][8]
                        subtitles={sounds[soundName]["SUBTITLE"]:FADE_START_VAL,**subtitles}
                    else:
                        activePreset=9
                elif e.key!=pygame.K_ESCAPE: #if not esc add character to search
                    typedStr+=e.unicode
            elif e.type==pygame.KEYUP:
                if e.key==pygame.K_RSHIFT:
                    rShiftLock=False

    while True:
        if time.time()%UPDATE_INTERVAL<UPDATE_INTERVAL_ERROR:
            try:
                save_json(ROOTPATH / "data"  / "subtitles.json",subtitles)
            except Exception as e:
                print("main can't write 1\nrace condition\n")
            try:
                save_json(ROOTPATH / "data"  / "run.json",{"run":(1 if run else 0)})
            except Exception as e:
                print("main can't write 2\nrace condition\n")
            break

if __name__ == "__main__":
    main()
