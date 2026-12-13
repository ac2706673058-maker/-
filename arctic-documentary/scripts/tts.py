"""Offline Chinese narration with sherpa-onnx Kokoro v1.1-zh + SenseVoice ASR verification."""
import os, re, sys, numpy as np
import sherpa_onnx
# model folder: set ARCTIC_TTS_MODELS, or unpack the two sherpa-onnx releases into work/models
M = os.environ.get("ARCTIC_TTS_MODELS",
                   os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "models"))
KD = f"{M}/kokoro-multi-lang-v1_1"
SV = f"{M}/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
_tts = _asr = None
def tts():
    global _tts
    if _tts is None:
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=f"{KD}/model.onnx", voices=f"{KD}/voices.bin", tokens=f"{KD}/tokens.txt",
                    lexicon=f"{KD}/lexicon-us-en.txt,{KD}/lexicon-zh.txt", data_dir=f"{KD}/espeak-ng-data",
                    dict_dir=f"{KD}/dict"),
                num_threads=4, provider="cpu"),
            rule_fsts=f"{KD}/phone-zh.fst,{KD}/date-zh.fst,{KD}/number-zh.fst", max_num_sentences=1)
        _tts = sherpa_onnx.OfflineTts(cfg)
    return _tts
def asr():
    global _asr
    if _asr is None:
        _asr = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=f"{SV}/model.int8.onnx", tokens=f"{SV}/tokens.txt", use_itn=False, language="zh", num_threads=4)
    return _asr
def synth(text, sid, speed=1.0):
    a = tts().generate(text, sid=sid, speed=speed)
    return np.asarray(a.samples, dtype=np.float32), a.sample_rate
def transcribe(x, sr):
    s = asr().create_stream(); s.accept_waveform(sr, x); asr().decode_stream(s)
    return s.result.text
def norm(t):
    return re.sub(r"[^一-鿿0-9a-zA-Z]", "", t)
def cer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j-1] + 1, prev + (r[i-1] != h[j-1]))
            prev = cur
    return d[len(h)] / max(1, len(r))
def f0_median(x, sr):
    """Autocorrelation pitch on voiced frames -> median F0 (Hz)."""
    hop, win = int(0.01 * sr), int(0.04 * sr)
    f0s = []
    for i in range(0, len(x) - win, hop):
        fr = x[i:i+win] * np.hanning(win)
        if np.sqrt(np.mean(fr**2)) < 0.02: continue
        ac = np.correlate(fr, fr, "full")[win-1:]
        lo, hi = int(sr / 400), int(sr / 60)
        k = lo + np.argmax(ac[lo:hi])
        if ac[k] > 0.45 * ac[0]: f0s.append(sr / k)
    return float(np.median(f0s)) if f0s else 0.0
