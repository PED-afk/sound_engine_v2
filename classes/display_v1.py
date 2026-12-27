


import pygame
from pygame.locals import *

class Display:
    def __init__(self,size:list[int]=[800,600],frame:bool=False,sizable:bool=False,name:str="EMPTY",screenDef:dict={"BG":(10,10,10),"LC":(255,255,255),"CR":((0,0,0),(255,255,255))},fontSize:int=30):
        pygame.init()
        self.__defWindowSize=size
        self.__margins=[30,30]

        self.__screen=pygame.display.set_mode(self.__defWindowSize,flags=((0 if frame else pygame.NOFRAME) | (0 if sizable else pygame.RESIZABLE)),vsync=1)
        pygame.display.set_caption(name)
        self.__pygameEvents=[]

        self.__BGColor=screenDef["BG"]
        self.__letterColor=screenDef["LC"]
        self.__colorRange=screenDef["CR"]
        self.fontSize=fontSize

        
    def getEvents(self):
        return self.__pygameEvents

    def tick(self,stuff:dict,boldFirst:bool=False,second:bool=False) -> bool:
        self.__pygameEvents=pygame.event.get()
        for e in self.__pygameEvents:
            if e.type == QUIT:
                return False
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                return False

        self.__drawScreen(stuff,boldFirst,second)
        pygame.display.update()
        return True

    
    def __drawScreen(self,stuff,boldFirst:bool=False,second:bool=False):
        def listView(text:list | dict,alphaIsColor:bool=False,pos:list[int]=None,popDir:int=-1):
            def interpolate_tuple(tuples:tuple[tuple], factor:float):
                n = len(tuples)
                position = factor * (n - 1)

                index = int(position)
                local_factor = position - index

                if index >= n - 1:
                    return tuples[-1]

                return tuple(
                    a + (b - a) * local_factor
                    for a, b in zip(tuples[index], tuples[index + 1])
                )
            #line_height=font.get_linesize()
            #screen_width, screen_height=self.__screen.get_size()
            if pos is None:
                pos=[0,screen_height-line_height]
            y=pos[1]
            x=pos[0]
            alphas=[]
            if isinstance(text,dict):
                alphas=list(text.values())
                text=list(text.keys())
            else:
                for i in text:
                    alphas.append(1.0)
            
            for i in range(len(text)):
                line=text[i]
                if y < 0:
                    break
                
                cur_alp=alphas[i]
                if cur_alp>1.0:
                    cur_alp=1.0

                curColor=(interpolate_tuple(self.__colorRange,cur_alp) if alphaIsColor else self.__letterColor)
                if i==1 and boldFirst:
                    rendered_text=font_bold.render(str(line), True, curColor)
                else:
                    rendered_text=font.render(str(line), True, curColor)
                
                if not alphaIsColor:
                    rendered_text.set_alpha(int(min(1.0,cur_alp) * 255))
                self.__screen.blit(rendered_text, (x+self.__margins[0], y-self.__margins[0]))
                y+=line_height*popDir

        def presets(d:dict):
            """d format: {"NAME":"Train","SOUNDS":()}"""
            #print(d)
            #line_height=font.get_linesize()
            #screen_width, screen_height=self.__screen.get_size()
            y=line_height
            x=screen_width-(len(max(d["SOUNDS"], key=len))+len("[0] "))*line_height
            for i in range(len(d["SOUNDS"])):
                if i>8:
                    break
                rendered_text=font.render(str(f"[{i+1}] "+d["SOUNDS"][i]), True, self.__letterColor)
                self.__screen.blit(rendered_text, (x-self.__margins[0], y+self.__margins[0]))
                y+=line_height*1
        
        self.__screen.fill(self.__BGColor)

        font=pygame.font.Font(None,self.fontSize)
        font_bold=pygame.font.Font(None,self.fontSize)
        font_bold.set_bold(True)
        
        line_height=font.get_linesize()
        screen_width, screen_height=self.__screen.get_size()
        
        for key,sub in stuff.items():
            if key=="O": #original list
                if second:
                    listView(sub,pos=[self.__margins[0],self.__margins[1]+2*line_height],popDir=1)
                else:
                    listView(sub)
            if key=="OC": #colored list
                listView(sub,alphaIsColor=True)
            if key=="P": #presets
                presets(sub)
            if key=="C": #currently playing
                if len(sub)!=0:
                    listView(["","Currently playing."]+list(set(sub)),pos=[screen_width-self.__margins[0]-(len(max(sub, key=len))*line_height),screen_height//3],popDir=1)
                
                
                

if __name__ == "__main__":
    d=Display(frame=True)
    while True:
        d.tick({"O":["test","list","sounds"],"P":{"NAME":"Train","SOUNDS":("A","B")},"C":["playing","list","sounds"]},True)