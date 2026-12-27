

import sounddevice as sd
import soundfile as sf
import numpy as np
import threading


from logPrinter.logPrinter import Logger
from constants import IGNORE_LOG_TYPES
logger=Logger(IGNORE_LOG_TYPES)


class Sound:
    def __init__(self, soundFiles: dict, outputDevice=None):
        """
        soundFiles: {
            "sound_name": "path/to/file.wav"
        }
        """

        self.sounds={}
        self.active_streams={}
        self.lock=threading.Lock()
        self.output_device=outputDevice
        self.testDevice=None
        self.testChannels=1
        self.__stoped=[]

        #Streaming configuration
        self.chunk_size=8192

        #Cache only audio metadata, not audio data.
        c=0
        m=1
        cc=0
        for sound_name, file_path in soundFiles.items():
            with sf.SoundFile(file_path) as f:
                self.sounds[sound_name]={
                    "file_path": file_path,
                    "sample_rate": f.samplerate,
                    "channels": f.channels,
                    "frames": len(f)
                }
            dots="." * (cc % 3 + 1)
            if c % m==0:
                cc += 1
            logger.printLog("log", f"Caching sound metadata{dots}", end="\r")
            c += 1
        logger.printLog("log", "Sound metadata cached!")

    def _downmix(self, audio, channels):
        """
        Convert audio to mono or stereo.
        """
        if channels==1:
            #Merge all channels
            audio=np.mean(audio, axis=1, keepdims=True)
        elif channels==2:
            if audio.shape[1] > 2:
                #Merge channels
                left=np.mean(audio[:, 0::2], axis=1)
                right=np.mean(audio[:, 1::2], axis=1)
                audio=np.column_stack((left, right))
            elif audio.shape[1]==1:
                audio=np.repeat(audio, 2, axis=1)
        return audio.astype(np.float32)

    def play(self, sound_name: str, device=None):

        if sound_name not in self.sounds:
            raise ValueError(f"Unknown sound: {sound_name}")
        sound=self.sounds[sound_name]
        selected_device=(device if device is not None else self.output_device) #It's fine if this resoults in a None; it will use system default
        channels=sound["channels"]

        #Test device configuration
        if selected_device==self.testDevice:
            channels=self.testChannels

        with self.lock:
            stream = sd.OutputStream(
                samplerate=sound["sample_rate"],
                channels=channels,
                dtype="float32",
                device=selected_device
            )
            stream.start()
            self.active_streams.setdefault(sound_name, []).append(stream)

            def playback():
                try:
                    #Open audio file independently for this playback
                    with sf.SoundFile(sound["file_path"]) as audio_file:
                        while True:
                            #Read a chunk from disk
                            audio=audio_file.read(
                                self.chunk_size,
                                dtype="float32",
                                always_2d=True
                            )
                            if len(audio)==0:
                                break
                            #Downmix only when using the test device
                            if selected_device==self.testDevice:
                                audio=self._downmix(audio,channels)

                            #Send chunk to output
                            stream.write(audio)
                except sd.PortAudioError:
                    pass
                except Exception as e:
                    logger.printLog("error",f"Error playing sound '{sound_name}': {e}")
                finally:
                    self.__stoped.append(sound_name)
                    with self.lock:
                        streams=self.active_streams.get(sound_name)
                        if streams and stream in streams:
                            streams.remove(stream)
                            if not streams:
                                del self.active_streams[sound_name]
                    try:
                        stream.stop()
                        stream.close()
                    except sd.PortAudioError:
                        pass

            thread=threading.Thread(target=playback,daemon=True)
            thread.start()

    def _stop_locked(self, sound_name: str):
        streams=self.active_streams.pop(sound_name, [])
        for stream in streams:
            self.__stoped.append(sound_name)
            try:
                stream.abort()
                stream.close()
            except sd.PortAudioError:
                pass

    def stop(self, sound_name: str):
        """Stop a specific sound."""
        with self.lock:
            self._stop_locked(sound_name)

    def stop_all(self):
        """Stop all currently playing sounds."""
        with self.lock:
            for sound_name in list(self.active_streams.keys()):
                self._stop_locked(sound_name)

    @staticmethod
    def listAudioDevices():
        """Display available audio output devices."""
        devices=sd.query_devices()
        for i, device in enumerate(devices):
            if device["max_output_channels"] > 0:
                print(f"[{i}] {device['name']} (output channels: {device['max_output_channels']})")

    def getStopedSounds(self) -> list[str]:
        temp=self.__stoped
        self.__stoped=[]
        return temp


