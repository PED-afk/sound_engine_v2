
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

        # Cache all audio files in memory
        c=0
        m=1
        cc=0
        for sound_name, file_path in soundFiles.items():
            audio, sample_rate=sf.read(
                file_path,
                dtype="float32",
                always_2d=True
            )

            self.sounds[sound_name]={
                "audio": audio,
                "sample_rate": sample_rate,
                "channels": audio.shape[1]
            }
            dots="."*(cc%3+1)
            if c%m==0:
                cc+=1
            logger.printLog("log",f"Caching sounds{dots}",end="\r")
        c+=1
        logger.printLog("log","Sounds cached!")
            
    def _downmix(self, audio, channels):
        """
        Convert audio to mono or stereo.
        """

        if channels == 1:
            # Merge all channels into mono
            audio = np.mean(audio, axis=1, keepdims=True)
        elif channels == 2:
            if audio.shape[1] > 2:
                # Merge even channels into left, odd channels into right
                left = np.mean(audio[:, 0::2], axis=1)
                right = np.mean(audio[:, 1::2], axis=1)
                audio = np.column_stack((left, right))
            elif audio.shape[1] == 1:
                audio = np.repeat(audio, 2, axis=1)
        return audio.astype(np.float32)

    def play(self, sound_name:str, device=None):
        if sound_name not in self.sounds:
            raise ValueError(f"Unknown sound: {sound_name}")

        sound=self.sounds[sound_name]

        selected_device = (
            device if device is not None
            else self.output_device
        )
        
        audio = sound["audio"]
        channels = sound["channels"]
        #test device stuff
        if selected_device == self.testDevice:
            channels = self.testDeviceChannels
            audio = self._downmix(audio, channels)

        with self.lock:
            # Stop an existing instance with the same name
            if sound_name in self.active_streams:
                self._stop_locked(sound_name)

            stream = sd.OutputStream(
                samplerate=sound["sample_rate"],
                channels=channels,
                dtype="float32",
                device=selected_device
            )

            stream.start()

            self.active_streams[sound_name]=stream

            def playback():
                try:
                    #stream.write(sound["audio"])
                    stream.write(audio)
                except sd.PortAudioError:
                    pass
                finally:
                    with self.lock:
                        if self.active_streams.get(sound_name) is stream:
                            del self.active_streams[sound_name]

                    try:
                        stream.stop()
                        stream.close()
                    except sd.PortAudioError:
                        pass

            thread=threading.Thread(
                target=playback,
                daemon=True
            )
            thread.start()

    def _stop_locked(self, sound_name: str):
        stream=self.active_streams.pop(sound_name, None)
        if stream is not None:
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
            for sound_name in list(self.active_streams):
                self._stop_locked(sound_name)

    @staticmethod
    def listAudioDevices():
        """Display available audio output devices."""

        devices = sd.query_devices()

        for i, device in enumerate(devices):
            if device["max_output_channels"] > 0:
                print(f"[{i}] {device['name']} (output channels: {device['max_output_channels']})")