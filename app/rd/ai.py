"""The AI providers the student may link with their own key, most of them free. All of them speak the OpenAI chat dialect;
model names are never written here: each provider's own /models list is read and the best match is chosen."""
from __future__ import annotations

import base64
import json
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request

from . import keys, rules
from .errors import AIError
from .paths import APP_NAME, REPO, VERSION
from .store import now_iso

# the order of use: free and good at Arabic first, the cheap paid one last
PROVIDERS = [
    {"id": "gemini", "name": "Google Gemini", "free": True, "base": "https://generativelanguage.googleapis.com/v1beta/openai",
     "keyUrl": "https://aistudio.google.com/apikey",
     "note": "مجاني بحصة يومية سخية، ويقرأ كتب PDF المصوّرة بنفسه. سجّل بحساب Google ثم «Create API key».",
     "prefer": ["flash"], "avoid": ["lite", "image", "tts", "audio", "live", "embedding", "vision", "thinking", "exp"]},
    {"id": "alibaba", "name": "Alibaba Qwen", "free": True, "base": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
     "keyUrl": "https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key",
     "note": "حصة مجانية عند التسجيل، وقوي في العربية. أنشئ مفتاحًا من صفحة API Key (منطقة سنغافورة).",
     "prefer": ["qwen-plus", "qwen-max", "qwen-turbo", "qwen"], "avoid": ["vl", "audio", "omni", "math", "coder", "embedding", "mt"]},
    {"id": "groq", "name": "Groq", "free": True, "base": "https://api.groq.com/openai/v1", "keyUrl": "https://console.groq.com/keys",
     "note": "مجاني وسريع جدًا. سجّل ثم «Create API Key».",
     "prefer": ["gpt-oss-120b", "llama-3.3-70b", "70b", "qwen"], "avoid": ["guard", "whisper", "tts", "-8b", "-20b", "compound"]},
    {"id": "cerebras", "name": "Cerebras", "free": True, "base": "https://api.cerebras.ai/v1", "keyUrl": "https://cloud.cerebras.ai/platform",
     "note": "مجاني بحدود في الدقيقة. سجّل ثم انسخ المفتاح من «API Keys».",
     "prefer": ["gpt-oss-120b", "qwen", "llama"], "avoid": ["-8b"]},
    {"id": "mistral", "name": "Mistral", "free": True, "base": "https://api.mistral.ai/v1", "keyUrl": "https://console.mistral.ai/api-keys",
     "note": "خطة «Experiment» مجانية. سجّل ثم «Create new key».",
     "prefer": ["mistral-medium", "mistral-large", "mistral-small"], "avoid": ["embed", "ocr", "moderation", "codestral", "pixtral", "voxtral"]},
    {"id": "openrouter", "name": "OpenRouter", "free": True, "base": "https://openrouter.ai/api/v1", "keyUrl": "https://openrouter.ai/keys",
     "note": "نماذج مجانية متعددة بحد يومي صغير. يُستعمل احتياطًا.", "prefer": [":free"], "avoid": [], "onlyFree": True},
    {"id": "deepseek", "name": "DeepSeek", "free": False, "base": "https://api.deepseek.com", "keyUrl": "https://platform.deepseek.com/api_keys",
     "note": "مدفوع لكنه رخيص جدًا، ويحتاج شحن رصيد صغير. يُستعمل بعد المجانيين.",
     "prefer": ["flash", "deepseek-chat", "deepseek"], "avoid": ["reasoner", "coder"]},
]
ORDER = {p["id"]: i for i, p in enumerate(PROVIDERS)}


def provider(pid) -> dict | None:
    return next((p for p in PROVIDERS if p["id"] == pid), None)


def pick_model(p: dict, ids: list[str]) -> str | None:
    """The best model for writing questions in a provider's live list."""
    names = [i.removeprefix("models/") for i in ids]
    usable = [n for n in names if not any(a in n.lower() for a in p["avoid"]) and (not p.get("onlyFree") or n.endswith(":free"))]
    for hint in p["prefer"]:
        hits = [n for n in usable if hint in n.lower()]
        exact = next((n for n in hits if n.lower() == hint), None)     # a provider's own alias follows its newest version
        if exact:
            return exact
        if hits:
            stable = [n for n in hits if "preview" not in n.lower()] or hits
            return max(stable, key=lambda n: [float(x) for x in re.findall(r"\d+(?:\.\d+)?", n)] or [0.0])
    return usable[0] if usable else None


def error_text(error: Exception) -> str:
    if isinstance(error, urllib.error.HTTPError):
        if error.code >= 500:
            return "خادم المزوّد مشغول الآن، جرّب بعد قليل"
        return {401: "المفتاح غير صحيح أو لا يملك صلاحية", 403: "المفتاح غير صحيح أو لا يملك صلاحية",
                429: "انتهت الحصة المتاحة الآن، جرّب لاحقًا", 402: "الرصيد غير كافٍ",
                413: "النص أطول مما يقبله هذا المزوّد في خطتك: قلّل صفحات الوحدة، أو اربط Gemini"}.get(
            error.code, f"رفض المزوّد الطلب ({error.code})")
    if isinstance(error, OSError):          # URLError, a timeout, a cut connection
        return "تعذّر الاتصال بالمزوّد: تحقق من الإنترنت"
    return "ردّ غير متوقع من المزوّد"


def _context():
    if sys.platform == "darwin":            # the app's own Python finds no certificates on a Mac
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


def _request(url: str, headers: dict, body: dict | None, timeout: float) -> dict:
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                              "User-Agent": f"RevisalDesktop/{VERSION} (+{REPO})", **headers})
    with urllib.request.urlopen(request, timeout=timeout, context=_context()) as reply:       # noqa: S310 - PROVIDERS' https only
        out = json.loads(reply.read().decode("utf-8"))
    if not isinstance(out, dict):
        raise ValueError("not an object")
    return out


def _wait(error: urllib.error.HTTPError, attempt: int) -> float | None:
    """How long to wait before asking again, or None: a busy server or a passing limit, twice at most."""
    if attempt >= 2 or not (error.code == 429 or error.code >= 500):
        return None
    try:
        asked = float((error.headers or {}).get("Retry-After"))
    except (TypeError, ValueError):
        return 4.0 if attempt == 0 else 12.0
    return asked + 1 if 0 <= asked <= 60 else None


class AI:
    def __init__(self, store, request=_request, sleep=time.sleep):
        self.store, self.request, self.sleep = store, request, sleep
        self.limits: dict[str, int] = {}        # a provider that refused a long text: what it is sent from now on
        self.lock = threading.Lock()

    @property
    def linked(self) -> list[dict]:
        return sorted((e for e in self.store.data["ai"] if e.get("id") in ORDER and e.get("model")), key=lambda e: ORDER[e["id"]])

    def view(self) -> list[dict]:
        by = {e["id"]: e for e in self.linked}
        return [{"id": p["id"], "name": p["name"], "free": p["free"], "note": p["note"], "linked": p["id"] in by,
                 "model": by.get(p["id"], {}).get("model", ""), "error": by.get(p["id"], {}).get("error", "")} for p in PROVIDERS]

    @staticmethod
    def _headers(key: str) -> dict:
        return {"Authorization": f"Bearer {key}", "HTTP-Referer": REPO, "X-Title": APP_NAME}

    def link(self, pid: str, key: str) -> str:
        """Checks the key with the provider's own list, keeps it with the chosen model, and returns the model."""
        p, key = provider(pid), str(key or "").strip()
        if not p:
            raise AIError("مزوّد غير معروف")
        if len(key) < 10 or re.search(r"\s", key) or not key.isascii():
            raise AIError("الصق المفتاح كما نسخته، بلا مسافات")
        try:
            listed = self.request(p["base"] + "/models", self._headers(key), None, 30)
        except Exception as error:  # noqa: BLE001
            raise AIError(error_text(error)) from None
        ids = [m["id"] for m in listed.get("data") or [] if isinstance(m, dict) and isinstance(m.get("id"), str)]
        model = pick_model(p, ids)
        if not model:
            raise AIError("المفتاح يعمل، لكن لم أجد نموذجًا مناسبًا لكتابة الأسئلة عند هذا المزوّد")
        try:
            keys.put(pid, key)
        except Exception:  # noqa: BLE001
            raise AIError("تعذّر حفظ المفتاح في مخزن المفاتيح بهذا الجهاز") from None
        self._replace(pid, {"id": pid, "model": model, "linkedAt": now_iso(), "error": ""})
        return model

    def unlink(self, pid: str) -> None:
        keys.put(pid, None)
        self._replace(pid, None)

    def _replace(self, pid: str, entry: dict | None) -> None:
        with self.store.lock:
            self.store.data["ai"] = [e for e in self.store.data["ai"] if e.get("id") != pid] + ([entry] if entry else [])
            self.store.save()

    def _note(self, pid: str, text: str) -> None:
        with self.store.lock:
            for e in self.store.data["ai"]:
                if e.get("id") == pid and e.get("error", "") != text:
                    e["error"] = text
                    self.store.save()

    def _fitting(self, messages: list[dict], pid: str) -> list[dict]:
        return rules.shorten(messages, self.limits[pid]) if pid in self.limits else messages

    def chat(self, messages: list[dict], json_mode: bool = True, temperature: float = 0.7, exclude=()) -> tuple[str, str]:
        """(reply, provider id) from the first linked provider that answers. JSON mode is dropped when a model refuses it,
        a busy server or a passing limit is asked again, and a text too long for the provider is cut to excerpts."""
        entries = [e for e in self.linked if e["id"] not in exclude]
        if not entries:
            raise AIError("لم يُربط أي مزوّد ذكاء اصطناعي. اربط واحدًا من الإعدادات.")
        problems = []
        for e in entries:
            p, key = provider(e["id"]), keys.get(e["id"])
            if not key:
                problems.append(f"{p['name']}: المفتاح غير موجود في هذا الجهاز، اربطه من جديد")
                continue
            body = {"model": e["model"], "messages": self._fitting(messages, p["id"]), "temperature": temperature}
            if json_mode and p["id"] != "cerebras":
                body["response_format"] = {"type": "json_object"}
            attempt = 0
            while True:
                try:
                    reply = self.request(p["base"] + "/chat/completions", self._headers(key), body, 180)
                    text = (((reply.get("choices") or [{}])[0] or {}).get("message") or {}).get("content") or ""
                    if isinstance(text, str) and text.strip():
                        self._note(p["id"], "")
                        return text, p["id"]
                    problems.append(f"{p['name']}: {error_text(ValueError())}")
                    break
                except urllib.error.HTTPError as error:
                    if error.code == 400 and "response_format" in body:
                        body.pop("response_format")
                        continue
                    half = min(self.limits.get(p["id"], 10 ** 9), rules.text_length(messages)) // 2
                    if error.code == 413 and half >= rules.SMALLEST_TEXT:
                        self.limits[p["id"]] = half
                        body["messages"] = self._fitting(messages, p["id"])
                        continue
                    wait = _wait(error, attempt)
                    if wait is not None:
                        attempt += 1
                        self.sleep(wait)
                        continue
                    self._note(p["id"], error_text(error))
                    problems.append(f"{p['name']}: {error_text(error)}")
                    break
                except Exception as error:  # noqa: BLE001
                    problems.append(f"{p['name']}: {error_text(error)}")
                    break
        raise AIError("لم ينجح أي مزوّد: " + "؛ ".join(problems))

    def gemini(self, images: list[bytes], mime: str, prompt: str, missing: str) -> str:
        """Gemini's own API with images: a book's scanned pages, or a bank question's figure."""
        e, key = next((x for x in self.linked if x["id"] == "gemini"), None), keys.get("gemini")
        if not e or not key:
            raise AIError(missing)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{e['model']}:generateContent"
        parts = [{"inline_data": {"mime_type": mime, "data": base64.b64encode(i).decode()}} for i in images]
        body, attempt = {"contents": [{"parts": [*parts, {"text": prompt}]}], "generationConfig": {"temperature": 0.2}}, 0
        while True:
            try:
                reply = self.request(url, {"x-goog-api-key": key}, body, 300)
                break
            except Exception as error:  # noqa: BLE001
                wait = _wait(error, attempt) if isinstance(error, urllib.error.HTTPError) else None
                if wait is None:
                    raise AIError("Gemini: " + error_text(error)) from None
                attempt += 1
                self.sleep(wait)
        found = (((reply.get("candidates") or [{}])[0] or {}).get("content") or {}).get("parts") or []
        return "".join(x.get("text") or "" for x in found if isinstance(x, dict))
