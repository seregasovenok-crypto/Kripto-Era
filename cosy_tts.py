"""Озвучка через CosyVoice3 (клон голоса): как в «Игро Теме».

Образец голоса: короткая фраза нейроголосом Дмитрия (edge-tts), её тембр
CosyVoice3 клонирует для всего ролика. Числа заранее переводим в слова,
иначе модель читает их по-английски.
"""
import os
import re
import subprocess
import sys

CV_DIR = os.environ.get("COSYVOICE_DIR", "CosyVoice")
MODEL_DIR = os.environ.get("COSYVOICE_MODEL", "pretrained_models/Fun-CosyVoice3-0.5B")
# CosyVoice2 не знает русского и выдаёт «не русскую» речь; CosyVoice3 русский поддерживает
PROMPT_PREFIX = "You are a helpful assistant.<|endofprompt|>"
REF_TEXT = ("Привет! Это Крипто эра, и сейчас я коротко расскажу о главных событиях "
            "на рынке криптовалют за сегодня.")

_model = None


def numbers_to_words(text):
    from num2words import num2words

    def conv(m):
        raw = m.group(0)
        num = re.sub(r"[\s  ]", "", raw).replace(",", ".")
        try:
            value = float(num) if "." in num else int(num)
            return num2words(value, lang="ru")
        except Exception:  # noqa: BLE001
            return raw

    # 85 000 / 1,2 / 7.61 / 2028
    text = re.sub(r"\d{1,3}(?:[\s  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?", conv, text)
    return re.sub(r"\s+", " ", text).strip()


def prepare(text):
    text = numbers_to_words(text)
    for a, b in ((r"\bмлрд\.?", "миллиардов"), (r"\bмлн\.?", "миллионов"), (r"\bтыс\.", "тысяч"),
                 (r"\bтрлн\.?", "триллионов")):
        text = re.sub(a, b, text)
    text = re.sub(r"\s*[—–]\s*", ", ", text)
    return re.sub(r"\s+,", ",", text)


def sentences(text, limit=180):
    parts, cur = [], ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if cur and len(cur) + len(s) > limit:
            parts.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        parts.append(cur)
    return parts


def load(work, make_ref):
    """make_ref(text, path) -> bool: записывает образец голоса (mp3)."""
    global _model
    sys.path.insert(0, CV_DIR)
    sys.path.insert(0, os.path.join(CV_DIR, "third_party", "Matcha-TTS"))
    from cosyvoice.cli.cosyvoice import CosyVoice3

    ref_mp3 = os.path.join(work, "ref.mp3")
    ref_wav = os.path.join(work, "ref.wav")
    if not make_ref(REF_TEXT, ref_mp3):
        raise RuntimeError("не удалось записать образец голоса")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ref_mp3, "-ac", "1", "-ar", "16000", ref_wav], check=True)
    _model = CosyVoice3(MODEL_DIR)
    return ref_wav


def synth(text, ref_wav, out_wav):
    import numpy as np
    import soundfile as sf

    chunks = []
    for part in sentences(prepare(text)):
        for j in _model.inference_zero_shot(part, PROMPT_PREFIX + REF_TEXT, ref_wav, stream=False, text_frontend=False):
            chunks.append(j["tts_speech"].detach().cpu().numpy().reshape(-1))
        chunks.append(np.zeros(int(_model.sample_rate * 0.15), dtype=np.float32))
    # torchaudio.save падает (segfault) на раннерах GitHub, пишем через soundfile
    sf.write(out_wav, np.concatenate(chunks).astype(np.float32), _model.sample_rate)
    return out_wav
