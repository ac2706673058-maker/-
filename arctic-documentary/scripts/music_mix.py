"""Mix rendered score stems: synthetic concert-hall convolution reverb, stem balance, gentle bus compression.

usage: music_mix.py <stem_dir> <out.wav> <total_seconds>
"""
import sys, numpy as np, soundfile as sf
from scipy.signal import fftconvolve, butter, sosfiltfilt

SR = 48000
GAIN = {"strings": 1.0, "brass": 0.80, "winds": 2.0, "keys": 2.6, "choir": 0.85, "perc": 1.0}
SEND = {"strings": 0.34, "brass": 0.36, "winds": 0.30, "keys": 0.38, "choir": 0.46, "perc": 0.32}


def hall_ir(rt60=2.7, length=3.8, predelay=0.024, seed=3):
    rng = np.random.default_rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2))
    for ch in range(2):
        lo = rng.standard_normal(n); hi = rng.standard_normal(n)
        sos_lo = butter(2, 2500, "low", fs=SR, output="sos"); sos_hi = butter(2, 2500, "high", fs=SR, output="sos")
        lo = sosfiltfilt(sos_lo, lo); hi = sosfiltfilt(sos_hi, hi)
        tail = lo * np.exp(-6.91 * t / rt60) + 0.55 * hi * np.exp(-6.91 * t / (rt60 * 0.45))
        tail *= np.clip((t - predelay) / 0.06, 0, 1)                       # fade-in of the diffuse field
        for d, g in ((0.011, 0.5), (0.019, 0.38), (0.029, 0.33), (0.041, 0.25), (0.057, 0.2), (0.071, 0.16)):
            k = int((d + predelay * 0.5 + 0.003 * ch) * SR)
            ir[k, ch] += g * (1 if rng.random() > 0.5 else -1)
        ir[:, ch] += tail * 0.06
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True))
    return ir


def main():
    d, out, total = sys.argv[1], sys.argv[2], float(sys.argv[3])
    n = int((total + 3) * SR)
    ir = hall_ir()
    dry = np.zeros((n, 2)); wet_in = np.zeros((n, 2))
    hp = butter(2, 32, "high", fs=SR, output="sos")
    for name, g in GAIN.items():
        x, sr = sf.read(f"{d}/{name}.wav", always_2d=True)
        assert sr == SR
        x = x[:n]
        x = sosfiltfilt(hp, x, axis=0)
        dry[:len(x)] += x * g
        wet_in[:len(x)] += x * g * SEND[name]
        print(f"{name:8s} peak {np.abs(x).max():.3f} rms {np.sqrt((x ** 2).mean()):.4f}")
    wet = np.stack([fftconvolve(wet_in[:, c], ir[:, c])[:n] for c in range(2)], 1)
    mix = dry * 0.82 + wet * 1.15
    # slow bus compression (RMS, 2:1 above threshold) to tame the tutti hits
    env = np.sqrt(np.convolve((mix ** 2).mean(1), np.ones(int(0.05 * SR)) / int(0.05 * SR), "same")) + 1e-9
    thr = np.percentile(env, 92)
    gain = np.where(env > thr, (thr / env) ** 0.5, 1.0)
    gain = np.convolve(gain, np.ones(int(0.12 * SR)) / int(0.12 * SR), "same")
    mix *= gain[:, None]
    mix *= 0.89 / np.abs(mix).max()
    fade = np.clip((total + 2.5 - np.arange(n) / SR) / 2.0, 0, 1)
    mix *= fade[:, None]
    sf.write(out, mix.astype(np.float32), SR, subtype="FLOAT")
    sec = (mix[: int(total) * SR] ** 2).mean(1).reshape(int(total), SR).mean(1) ** 0.5
    print("rms dBFS per 10s:", " ".join(f"{20 * np.log10(sec[i:i + 10].mean() + 1e-9):.0f}" for i in range(0, int(total), 10)))


if __name__ == "__main__":
    main()
