"""Bhashini (Government of India, MeitY) speech-to-text, used as the automatic backup.

Two calls, as documented by Bhashini (bhashini.gitbook.io/bhashini-apis):
1. Pipeline config (getModelsPipeline) with the integrator's userID + ulcaApiKey -> the inference endpoint, its
   API key and the ASR serviceId for the language. Cached per language.
2. Pipeline compute on that endpoint with base64 16 kHz WAV -> pipelineResponse[0].output[0].source.
Bhashini ASR needs the spoken language: the app passes the officer's choice of complainant language, else the
statement language. Get userID and ulcaApiKey from "My Profile" after registering at bhashini.gov.in.
"""
from __future__ import annotations

import base64
import io
import wave
from typing import Callable

from app.services.speech.stt_base import TranscriptionResult

CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
MEITY_PIPELINE_ID = "64392f96daac500b55c543cd"


def _duration_ms(wav: bytes) -> int:
    try:
        with wave.open(io.BytesIO(wav)) as w:
            return int(w.getnframes() / float(w.getframerate()) * 1000)
    except (wave.Error, EOFError, ZeroDivisionError):
        return 0


def config_request(language: str, pipeline_id: str) -> dict:
    return {"pipelineTasks": [{"taskType": "asr", "config": {"language": {"sourceLanguage": language}}}],
            "pipelineRequestConfig": {"pipelineId": pipeline_id}}


def parse_config(data: dict, language: str) -> dict:
    endpoint = data["pipelineInferenceAPIEndPoint"]
    key = endpoint["inferenceApiKey"]
    service_id = None
    for task in data.get("pipelineResponseConfig", []):
        if task.get("taskType") != "asr":
            continue
        for cfg in task.get("config", []):
            if (cfg.get("language") or {}).get("sourceLanguage") == language:
                service_id = cfg.get("serviceId")
                break
            service_id = service_id or cfg.get("serviceId")
    if not service_id:
        raise RuntimeError(f"Bhashini has no speech-to-text service for '{language}'")
    return {"url": endpoint["callbackUrl"], "header": key.get("name") or "Authorization",
            "key": key["value"], "service_id": service_id}


def compute_request(wav: bytes, language: str, service_id: str) -> dict:
    return {"pipelineTasks": [{"taskType": "asr", "config": {"language": {"sourceLanguage": language},
                                                           "serviceId": service_id, "audioFormat": "wav",
                                                           "samplingRate": 16000}}],
            "inputData": {"audio": [{"audioContent": base64.b64encode(wav).decode("ascii")}]}}


class BhashiniProvider:
    name = "bhashini"
    model = "bhashini-asr"

    def __init__(self, user_id: str, api_key: str, pipeline_id: str = MEITY_PIPELINE_ID,
                 config_url: str = CONFIG_URL, timeout: float = 60, post: Callable[..., object] | None = None):
        self._user, self._key, self._pipeline = user_id, api_key, pipeline_id
        self._config_url, self._timeout, self._post = config_url, timeout, post
        self._cache: dict[str, dict] = {}

    @classmethod
    def from_settings(cls, s) -> "BhashiniProvider":
        if not (s.bhashini_user_id and s.bhashini_api_key):
            raise RuntimeError("BHASHINI_USER_ID and BHASHINI_API_KEY are required for the Bhashini provider")
        return cls(s.bhashini_user_id, s.bhashini_api_key, s.bhashini_pipeline_id, s.bhashini_config_url,
                   s.llm_timeout_seconds)

    def _call(self, url: str, body: dict, headers: dict) -> dict:
        post = self._post
        if post is None:
            import httpx
            post = httpx.post
        r = post(url, json=body, headers={"Content-Type": "application/json", **headers}, timeout=self._timeout)
        status = getattr(r, "status_code", 200)
        if status >= 400:
            raise RuntimeError(f"Bhashini API error {status}")
        return r.json()

    def _service(self, language: str) -> dict:
        if language not in self._cache:
            data = self._call(self._config_url, config_request(language, self._pipeline),
                              {"userID": self._user, "ulcaApiKey": self._key})
            self._cache[language] = parse_config(data, language)
        return self._cache[language]

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        svc = self._service(language)
        data = self._call(svc["url"], compute_request(wav, language, svc["service_id"]), {svc["header"]: svc["key"]})
        try:
            text = data["pipelineResponse"][0]["output"][0]["source"]
        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError("Unexpected Bhashini response") from e
        return TranscriptionResult(text=(text or "").strip(), confidence=None, duration_ms=_duration_ms(wav),
                                   provider=self.name, model=self.model, language=language)
