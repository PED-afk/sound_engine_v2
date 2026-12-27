
import sounddevice as sd
import soundfile as sf
import threading
import numpy as np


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
        self.__stoped=[]
        self.sPaths=soundFiles

        self.chunk_size=8192

        # Cache only audio metadata, not audio data.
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

            dots="."*(cc%3+1)
            if c % m==0:
                cc+=1

            logger.printLog("log", f"Caching sound metadata{dots}", end="\r")
            c+=1
        logger.printLog("log", "Sound metadata cached!")

    
    def play(self, sound_name: str, device=None):
        logger.printLog("log",f"Playing sound {sound_name}")
        if sound_name not in self.sounds:
            raise ValueError(f"Unknown sound: {sound_name}")

        sound=self.sounds[sound_name]
        selected_device=device if device is not None else self.output_device

        device_info=sd.query_devices(selected_device, "output")
        max_channels=device_info["max_output_channels"]

        if max_channels<1:
            raise RuntimeError("Selected device does not support audio output.")
        output_channels=min(sound["channels"], max_channels)

        with self.lock:
            stream=sd.OutputStream(
                samplerate=sound["sample_rate"],
                channels=output_channels,
                dtype="float32",
                device=selected_device
            )
            logger.printLog("info",stream.device)
            logger.printLog("info",type(stream.device))
            stream.start()
            self.active_streams.setdefault(sound_name, []).append(stream)

            def playback():
                try:
                    with sf.SoundFile(sound["file_path"]) as audio_file:
                        while True:
                            audio=audio_file.read(
                                self.chunk_size,
                                dtype="float32",
                                always_2d=True
                            )
                            if len(audio)==0:
                                break
                            # Convert stereo to mono if necessary
                            if output_channels == 1 and audio.shape[1] > 1:
                                audio=audio.mean(axis=1, keepdims=True)
                            # Convert mono to stereo if necessary
                            elif output_channels > 1 and audio.shape[1] == 1:
                                audio=audio.repeat(output_channels, axis=1)
                            # Match the output channel count
                            elif audio.shape[1] > output_channels:
                                audio=audio[:, :output_channels]
                            audio=np.ascontiguousarray(audio, dtype=np.float32)
                            stream.write(audio)
                except sd.PortAudioError as e:
                    logger.printLog("error",f"PortAudioError: {e}")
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
            thread=threading.Thread(target=playback, daemon=True)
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
            if device["max_output_channels"]>0:
                logger.printLog("info",f"[{i}] {device['name']} (output channels: {device['max_output_channels']})")

    def getStopedSounds(self) -> list[str]:
        temp=self.__stoped
        self.__stoped=[]
        return temp
