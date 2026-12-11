"""Speaks lines with the Narrator voice (ZONOS3-Mini by Zyphra, Apache 2.0, run with mlx-audio on Apple silicon) in its
own Python (~/.ai-video-editor/voice-mlx), so its packages stay out of the editor's environment. One model load for a
whole video: reads one JSON object a line on stdin ({"text", "out", "voice", "speed"?}), writes a WAV, answers one JSON
line ({"ok": true, "seconds": n} or {"error": "..."}). `voice`: one of the model's own named voices (rupert, imogen ...).
Nothing is sent anywhere: the model is on this computer."""
import json
import sys

MODEL = "mlx-community/ZONOS3-Mini"


def main():
    import wave
    import numpy as np
    from mlx_audio.tts.utils import load_model
    model = load_model(MODEL)
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            j = json.loads(line)
            parts, sr = [], 44100
            for r in model.generate(text=j["text"], voice=j.get("voice") or "rupert", speed=float(j.get("speed") or 1.0)):
                parts.append(np.asarray(r.audio, dtype=np.float32).reshape(-1))
                sr = int(getattr(r, "sample_rate", sr) or sr)
            if not parts:
                raise RuntimeError("no audio came back")
            audio = np.concatenate(parts)
            with wave.open(j["out"], "wb") as w:      # 16-bit mono, written with the standard library: one package less
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
            print(json.dumps({"ok": True, "seconds": round(len(audio) / sr, 2)}), flush=True)
        except Exception as e:   # noqa: BLE001
            print(json.dumps({"error": f"{type(e).__name__}: {e}"[:300]}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
