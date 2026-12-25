

def generate_surround_test(filename="surround_test.wav",sample_rate=48000,frequency=500,beep_duration=10,channels=6,amplitude=0.5):
    import numpy as np
    from scipy.io import wavfile
    channel_names = ["FL", "FR", "C", "LFE", "RL", "RR"]

    total_duration = beep_duration * channels
    total_samples = int(total_duration * sample_rate)

    # Create silent 6-channel audio
    audio = np.zeros((total_samples, channels), dtype=np.float32)

    # Generate beep signal
    t = np.arange(int(beep_duration * sample_rate)) / sample_rate
    beep = amplitude * np.sin(2 * np.pi * frequency * t)

    # Place beep on each channel sequentially
    for i, name in enumerate(channel_names):
        start = i * len(beep)
        end = start + len(beep)

        audio[start:end, i] = beep

        print(f"{name}: {i * beep_duration}-{(i + 1) * beep_duration} seconds")

    # Save as 32-bit floating-point WAV
    wavfile.write(filename, sample_rate, audio)

    print(f"\nGenerated: {filename}")
    print(f"Duration: {total_duration} seconds")
    print(f"Channels: {channels}")
    print(f"Sample rate: {sample_rate} Hz")

