#use the jsons in playables to make the sound selector
#when adding new sounds generate them with generator.py

import time
import pygame
from pathlib import Path
import math

import subprocess
import sys

import os
#hide pygame message and warning for out of date package
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pygame.pkgdata")

from classes.display_v1 import Display
from classes.sound_v3 import Sound
from json_manipulator import save_json, load_json
from logPrinter.logPrinter import Logger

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
            "SUBTITLE": data["SUBTITLE"],
            "LENGTH": data["LENGTH"]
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
        break
        new_alpha=get_new_value(alp,el)
        if new_alpha > 0.0:
            new_subt[text]=new_alpha
        else:
            new_subt[text]=0.0
    
    new_subt={}
    for text, alp in subt.items():
        new_alpha=alp-FADE_SPEED
        if new_alpha>0.0:
            new_subt[text]=new_alpha
    return new_subt

UPDATE_INTERVAL=0.1
UPDATE_INTERVAL=1/60
UPDATE_INTERVAL_ERROR=UPDATE_INTERVAL/10


FADE_START_TIME=10
FADE_TIME=1
FADE_START_VAL=1.1

FADE_SPEED=UPDATE_INTERVAL+UPDATE_INTERVAL_ERROR



ROOTPATH = Path(__file__).resolve().parent
DEFINITIONS_DIR = ROOTPATH / "sounds" / "playables"
SECOND_MAIN=ROOTPATH / "second_main.py"

PRESETS={
    1:{"NAME":"Train","SOUNDS":("train_horn_far","train_horn_close","train_bell","train_passing","train_above")},
    2:{"NAME":"Generator","SOUNDS":("generator_far","generator_mid","generator_close","trap_activate","trap_deactivate")},
    3:{"NAME":"Antlion boss 1","SOUNDS":("cave_alarm_A1","cave_alarm_A2","cave_alarm_A3","cave_alarm_B1","cave_alarm_B2","cave_alarm_B3","cave_alarm_C1","cave_alarm_C2","cave_alarm_C3")},
    4:{"NAME":"Antlion boss 2","SOUNDS":("cave_alarm_D1","cave_alarm_D2","cave_alarm_D3",)},
    5:{"NAME":"Antlion nest","SOUNDS":("amb_antlion_nest","antlion_guardian","antlion_worker","antlion","antlion_grub","antlion_grub_die")},
    6:{"NAME":"Ambiances","SOUNDS":("amb_forest_0","amb_antlion_nest_0","amb_cave_0")},
    7:{"NAME":"Vorts","SOUNDS":("vort_call_fail","vort_call_suc_0","vort_call_suc_1","vort_call_suc_2")},
    8:{"NAME":"","SOUNDS":()},
    9:{"NAME":"","SOUNDS":()}
}
a=[]
for i in PRESETS:
    a.append(PRESETS[i]["NAME"])
PRESETS.update({0:{"NAME":"","SOUNDS":tuple(a)}})

def main():
    logger=Logger([])
    def presetManip(id:int):
        nonlocal activePreset, subtitles
        if activePreset!=0:
            soundName=PRESETS[activePreset]["SOUNDS"][id-1]
            if soundName:
                SoundE.play(soundName)
                fade=FADE_START_VAL
                fade=max(sounds[soundName]["LENGTH"],FADE_START_TIME)+FADE_TIME
                subtitles={sounds[soundName]["SUBTITLE"]:fade,**subtitles}
                playing.append(soundName)
        else:
            activePreset=id
    activePreset=0
    save_json(ROOTPATH / "data"  / "subtitles.json",{})
    save_json(ROOTPATH / "data"  / "run.json",{"run":1})
    save_json(ROOTPATH / "data"  / "u.json",{"u":UPDATE_INTERVAL})
    
    run=True
    subtitles={}
    playing=[]
    selectedIndex=0

    sounds=load_json_files(DEFINITIONS_DIR)
    soundNames=list(sounds.keys())

    soundPaths={}
    c=0
    m=6
    cc=0
    for sn in soundNames:
        soundPaths[sn]=sounds[sn]["PATH"]
        dots="."*(cc%3+1)
        if c%m==0:
            cc+=1
        logger.printLog("log",f"Loading sounds{dots}",end="\r")
        c+=1
    logger.printLog("log","Sounds loaded!")
    del c
    del cc
    del m
    
    SoundE=Sound(soundPaths)
    del soundPaths

    SoundE.listAudioDevices()
    logger.printLog("input","Choose a device to use for the quick listen feature. (the number of the device; leave empty to use system default): ",end="")
    temp=input("")
    SoundE.testDevice=(int(temp) if (temp!="" and temp.isnumeric()) else None)
    logger.printLog("info",f"Selected test output device: {SoundE.testDevice}, type: {type(SoundE.testDevice)}")
    logger.printLog("input","Choose a device to use for normal sound playing (the number of the device; leave empty to use system default): ",end="")
    temp=input("")
    SoundE.output_device=(int(temp) if (temp!="" and temp.isnumeric()) else None)
    logger.printLog("info",f"Selected output device: {SoundE.output_device}, type: {type(SoundE.output_device)}")
    del temp
    rShiftLock=False
    scrollHeld={
        "UP":False,
        "DOWN":False
    }
    HELD_INTERVAL=0.1
    HELD_LAST_UPDATE=time.time()
    
    typedStr=""

    lastTime=time.time()
    
    
    display=Display(size=[1500,800],frame=True,name="MAIN")
    subprocess.Popen([sys.executable, SECOND_MAIN],start_new_session=True)

    while run:
        matched=find_matching_indexes(soundNames,typedStr)
        matched.reverse()
        clippedMatched=matched[selectedIndex:]
        clippedMatched.insert(0,typedStr)
        stoped=SoundE.getStopedSounds()
        for s in stoped:
            if s in playing:
                playing.remove(s)
        run=display.tick({"O":clippedMatched,"P":PRESETS[activePreset],"C":playing},True)
        if time.time()%UPDATE_INTERVAL<UPDATE_INTERVAL_ERROR:
            el=time.time()-lastTime
            lastTime=time.time()
            subtitles=update_fadeouts(subtitles,el)
            try:
                save_json(ROOTPATH / "data"  / "subtitles.json",subtitles)
            except Exception as e:
                print("main can't write 1\nrace condition\n")
            try:
                save_json(ROOTPATH / "data"  / "run.json",{"run":(1 if run else 0)})
            except Exception as e:
                print("main can't write 2\nrace condition\n")
        events=display.getEvents()
        for e in events:
            if e.type==pygame.KEYDOWN:
                if e.key==pygame.K_UP: #scroll up
                    HELD_LAST_UPDATE=time.time()
                    scrollHeld["UP"]=True
                    selectedIndex+=1
                    if selectedIndex>len(matched)-1:
                        selectedIndex=0
                elif e.key==pygame.K_DOWN: #scroll down
                    HELD_LAST_UPDATE=time.time()
                    scrollHeld["DOWN"]=True
                    selectedIndex-=1
                    if selectedIndex<0:
                        selectedIndex=len(matched)-1
                
                elif e.key==pygame.K_BACKSPACE: #delete key
                    typedStr=typedStr[:-1]
                elif e.key==pygame.K_RETURN: #send and play sound
                    soundName=matched[selectedIndex]
                    if soundName:
                        SoundE.play(soundName)
                        fade=FADE_START_VAL
                        fade=max(sounds[soundName]["LENGTH"],FADE_START_TIME)+FADE_TIME
                        subtitles={sounds[soundName]["SUBTITLE"]:fade,**subtitles}
                        playing.append(soundName)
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
                    presetManip(1)
                elif e.key==pygame.K_KP_2:
                    presetManip(2)
                elif e.key==pygame.K_KP_3:
                    presetManip(3)
                elif e.key==pygame.K_KP_4:
                    presetManip(4)
                elif e.key==pygame.K_KP_5:
                    presetManip(5)
                elif e.key==pygame.K_KP_6:
                    presetManip(6)
                elif e.key==pygame.K_KP_7:
                    presetManip(7)
                elif e.key==pygame.K_KP_8:
                    presetManip(8)
                elif e.key==pygame.K_KP_9:
                    presetManip(9)
                elif e.key!=pygame.K_ESCAPE: #if not esc add character to search
                    typedStr+=e.unicode
            elif e.type==pygame.KEYUP:
                if e.key==pygame.K_RSHIFT:
                    rShiftLock=False
                elif e.key==pygame.K_UP:
                    scrollHeld["UP"]=False
                elif e.key==pygame.K_DOWN:
                    scrollHeld["DOWN"]=False
        if scrollHeld["UP"] and time.time()>=HELD_LAST_UPDATE+HELD_INTERVAL:
            HELD_LAST_UPDATE=time.time()
            selectedIndex+=1
            if selectedIndex>len(matched)-1:
                selectedIndex=0
        elif scrollHeld["DOWN"] and time.time()>=HELD_LAST_UPDATE+HELD_INTERVAL:
            HELD_LAST_UPDATE=time.time()
            scrollHeld["DOWN"]=True
            selectedIndex-=1
            if selectedIndex<0:
                selectedIndex=len(matched)-1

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
