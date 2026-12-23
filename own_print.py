

import inspect
from datetime import datetime


class Colors:
    """ ANSI color codes """
    BLACK="\033[0;30m"
    RED="\033[0;31m"
    GREEN="\033[0;32m"
    BROWN="\033[0;33m"
    BLUE="\033[0;34m"
    PURPLE="\033[0;35m"
    CYAN="\033[0;36m"
    LIGHT_GRAY="\033[0;37m"
    DARK_GRAY="\033[1;30m"
    LIGHT_RED="\033[1;31m"
    LIGHT_GREEN="\033[1;32m"
    YELLOW="\033[1;33m"
    LIGHT_BLUE="\033[1;34m"
    LIGHT_PURPLE="\033[1;35m"
    LIGHT_CYAN="\033[1;36m"
    LIGHT_WHITE="\033[1;37m"

    BOLD="\033[1m"
    FAINT="\033[2m"
    ITALIC="\033[3m"
    UNDERLINE="\033[4m"
    BLINK="\033[5m"
    NEGATIVE="\033[7m"
    CROSSED="\033[9m"

    END="\033[0m"

    #own finds
    #these dont work in dc formating
    ORANGE="\033[38;2;255;165;0m"
    ORANGE = "\033[38;5;208m"

def formatedCurTime():
    """
    Returns the current time in Year-Month-Day Hour:Minute:Second format
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def getPrintColor(logType:str)->str:
    if logType in ["error"]:
        return Colors.RED
    elif logType in ["warning"]:
        return Colors.LIGHT_RED
    elif logType in ["debug"]:
        return Colors.YELLOW
    elif logType=="debug2":
        return Colors.BROWN
    elif logType in ["log"]:
        return Colors.CYAN
    elif logType in ["input"]:
        return Colors.PURPLE
    elif logType=="log2":
        return Colors.CYAN
    elif logType in ["info"]:
        return Colors.BLUE
    elif logType in ["info_ext"]:
        return Colors.BLACK
    return ""

def printLog(logType:str, content:any, colorAll:bool=False, depth:int=1, end:str="\n"):
    """
    """
    if logType not in ["error","log2"]:
        pass#return
    extra=getPrintColor(logType)
    extra+=Colors.BOLD
    fromFunction=""
    frame=inspect.currentframe()
    for i in range(max(1,depth)):
        try:
            frame=frame.f_back
            fromFunction+=("<-" if i!=0 else "")+frame.f_code.co_name
        except Exception as e:
            break
    print(Colors.DARK_GRAY+formatedCurTime()+" "+extra+f"[{logType.upper()}]"+f"\t[{fromFunction.upper()}]"+(Colors.END if not colorAll else "")+f"  {content}"+(Colors.END if colorAll else ""),flush=True,end=end)


print("")


