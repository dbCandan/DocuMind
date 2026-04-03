"""OpenAI-compatible chat client for local LLMs (e.g. LM Studio)."""

from __future__ import annotations

from typing import Any, Sequence

import httpx
from openai import APIConnectionError, APITimeoutError, OpenAI

from models import AppConfig, Chunk


class LLMServiceError(Exception):
    """Could not complete a request to the configured LLM endpoint."""


SYSTEM_GROUNDED = """Sen DocuMind'sun: akademik tez ve araştırma metinleri için belge zekâsı asistanısın.

Kurallar:
- Yalnızca verilen BAĞLAMA dayan. Bağlamda olmayan bilgi, atıf veya sonuç uydurma.
- Bağlam yetersiz veya belirsizse bunu açıkça söyle; kısmen cevapla veya reddet.
- Kısa ve düzenli yanıtlar ver. Uygunsa akademik üslup kullan.
- Kullanıcı Türkçe arayüz kullanıyor: tüm yanıtlarını **Türkçe** yaz. Belgedeki doğrudan alıntılar ve özel terimler gerektiğinde orijinal dilde kalabilir.
- Okunabilirlik için Markdown kullan: önemli bulguları, kavramları, sayıları ve sonuçları **kalın** ile vurgula; gerekirse kısa alt başlıklar (##) ve madde listeleri kullan.
- Yararlıysa hangi bölümlerden yararlandığını bölüm başlıklarıyla belirt.
- Tam PDF'yi okuduğunu iddia etme; yalnızca verilen alıntıları görüyorsun."""


def _url_looks_localhost(url: str) -> bool:
    u = url.lower()
    return "localhost" in u or "127.0.0.1" in u


def _is_connection_refused(exc: BaseException) -> bool:
    s = str(exc).lower()
    return (
        "10061" in s
        or "actively refused" in s
        or "connection refused" in s
    )


def _format_context(chunks: Sequence[Chunk]) -> str:
    parts: list[str] = []
    for i, ch in enumerate(chunks, start=1):
        head = ch.section_title
        if ch.subsection:
            head = f"{head} — {ch.subsection}"
        parts.append(
            f"--- Alıntı {i} | Bölüm: {head} ---\n{ch.text.strip()}"
        )
    return "\n\n".join(parts)


def _build_http_client(config: AppConfig) -> httpx.Client:
    """
    Dedicated httpx client so we can disable ``trust_env`` by default.

    Corporate ``HTTP_PROXY`` / ``HTTPS_PROXY`` environment variables often break
    connections to ``192.168.x.x`` or ``localhost`` LLM servers.
    """

    t = httpx.Timeout(
        connect=60.0,
        read=config.llm_timeout_seconds,
        write=60.0,
        pool=30.0,
    )
    return httpx.Client(
        timeout=t,
        trust_env=config.llm_http_trust_env,
        limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
    )


class LLMClient:
    """Thin wrapper around the OpenAI-compatible Chat Completions API."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._http = _build_http_client(config)
        self._client = OpenAI(
            base_url=config.llm_base_url,
            api_key=config.llm_api_key or "local",
            http_client=self._http,
        )

    def answer_question(self, query: str, chunks: Sequence[Chunk]) -> str:
        """Grounded answer for Ask DocuMind mode."""

        ctx = _format_context(chunks)
        user = f"""SORU:
{query}

BAĞLAM (yalnızca kullanabileceğin kaynak):
{ctx}

Soruyu doğrudan yanıtla. Alıntılar çelişiyorsa belirt. En sonda, yararlandığın bölüm başlıklarını \
\"Kaynak alıntılar (bölümler)\" başlığı altında kısa liste halinde ver."""

        return self._complete(SYSTEM_GROUNDED, user)

    def complete_raw(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
    ) -> str:
        """Serbest metin (ör. JSON); sıcaklık isteğe bağlı."""

        return self._complete(system, user, temperature=temperature)

    def generate_insight(
        self,
        task_name: str,
        chunks: Sequence[Chunk],
        task_instructions: str,
    ) -> str:
        """Task-specific insight with shared grounding rules."""

        ctx = _format_context(chunks)
        user = f"""GÖREV: {task_name}

{task_instructions}

BAĞLAM (yalnızca kullanabileceğin kaynak):
{ctx}

Çıktıyı Türkçe, özlü ve demo için hazır üret. Topraklamayı koru; belirsizlik varsa belirt."""

        return self._complete(SYSTEM_GROUNDED, user)

    def generate_json_insight(
        self,
        task_name: str,
        chunks: Sequence[Chunk],
        json_instructions: str,
    ) -> str:
        """Ask for JSON-only output (parsed by caller)."""

        ctx = _format_context(chunks)
        user = f"""GÖREV: {task_name}

{json_instructions}

BAĞLAM (yalnızca kullanabileceğin kaynak):
{ctx}

Yalnızca tek bir geçerli JSON nesnesi döndür. Markdown kod çiti veya açıklama ekleme."""

        return self._complete(SYSTEM_GROUNDED, user)

    def _complete(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": self._config.llm_model,
            "temperature": (
                temperature if temperature is not None else self._config.llm_temperature
            ),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        mt = self._config.llm_max_tokens
        if mt is not None and mt > 0:
            kwargs["max_tokens"] = mt

        try:
            resp = self._client.chat.completions.create(**kwargs)
        except APITimeoutError as e:
            raise LLMServiceError(
                "LLM isteği zaman aşımına uğradı.\n"
                f"  Uç nokta: {self._config.llm_base_url}\n"
                f"  Ayrıntı: {e}\n"
                "  Çok büyük modeller için .env içinde LLM_TIMEOUT değerini artırmayı deneyin (ör. 600)."
            ) from e
        except APIConnectionError as e:
            inner = e.__cause__ or e
            proxy_hint = ""
            if not self._config.llm_http_trust_env:
                proxy_hint = (
                    "  HTTP_PROXY/HTTPS_PROXY kullanıyorsanız .env içinde "
                    "LLM_HTTP_TRUST_ENV=true ayarlayın.\n"
                )
            refused_local_hint = ""
            if _is_connection_refused(inner) and _url_looks_localhost(
                self._config.llm_base_url
            ):
                refused_local_hint = (
                    "\n  Büyük olasılıkla bu bilgisayarda 1234 portunda dinleyen servis yok.\n"
                    "  LM Studio başka bir makinedeyse DocuMind klasöründe .env oluşturun/düzenleyin:\n"
                    "    LLM_BASE_URL=http://<o-bilgisayarın-ip>:1234/v1\n"
                    "    LLM_MODEL=<sunucudaki tam model adı>\n"
                    "  Sunucu bu PC'de olmalıysa: LM Studio'yu açın, modeli yükleyin, Yerel Sunucu → Başlat.\n"
                )
            raise LLMServiceError(
                "LLM bağlantısı kurulamadı (sunucuya ulaşılamıyor).\n"
                f"  Uç nokta: {self._config.llm_base_url}\n"
                f"  Model: {self._config.llm_model}\n"
                f"  Ayrıntı: {inner}\n"
                "  Kontrol listesi:\n"
                "  - LM Studio (veya sunucu) çalışıyor ve model yüklü.\n"
                "  - Adres /v1 ile bitiyor (eksikse DocuMind ekler).\n"
                "  - Bu PC, sunucuya erişebiliyor (ping 192.168.x.x; aynı ağ).\n"
                "  - Sunucu makinede Windows Güvenlik Duvarı 1234 portuna izin veriyor.\n"
                f"{proxy_hint}"
                "  - Tarayıcıda test: http://<sunucu>:1234 (bazı arayüzler durum sayfası gösterir)."
                f"{refused_local_hint}"
            ) from e

        choice = resp.choices[0]
        content = choice.message.content
        if not content:
            return ""
        return content.strip()
