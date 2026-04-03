# DocuMind

**DocuMind**, akademik tez ve araştırma PDF’lerini yükleyip metin üzerinde **bağlama dayalı (grounded)** soru-cevap ve **hızlı çıktılar** üretmenizi sağlayan yerel bir belge zekâsı uygulamasıdır. PDF’ler [MarkItDown](https://github.com/microsoft/markitdown) ile Markdown’a dönüştürülür; yanıtlar yalnızca seçilen belge parçalarına dayanır ve **OpenAI uyumlu** bir sohbet API’si (ör. [LM Studio](https://lmstudio.ai/) yerel sunucusu) üzerinden üretilir.

---

## Özellikler

| Alan | Açıklama |
|------|----------|
| **PDF → metin** | MarkItDown ile PDF’den Markdown çıkarımı; ham çıktı isteğe bağlı olarak `outputs` altında saklanır. |
| **Bölüm bilinci** | Metin parçalara (chunk) ayrılır; bölüm başlıkları ve alt başlıklar korunur. |
| **Sohbet** | Sorularınız için ilgili parçalar **geri getirme (retrieval)** ile seçilir; LLM yalnızca bu bağlamı kullanır. |
| **Türkçe arayüz ve yanıtlar** | Sistem mesajları ve LLM çıktıları Türkçe olacak şekilde kurgulanmıştır. |
| **Önerilen sorular** | Oturum açıldığında belgeye özel soru önerileri ve “hızlı çıktı” görev sırası (LLM veya sezgisel yedek). |
| **Hızlı çıktılar (insights)** | Yönetici özeti, katkılar, yöntem özeti, ana bulgular, özet metin, slayt taslağı ve yapılandırılmış “fırsat haritası” gibi görevler. |
| **Yerel geliştirme** | `run_web.py` ile boş port seçimi, tarayıcı açılması ve isteğe bağlı canlı yenileme (SSE + uvicorn `--reload`). |

---

## Mimari özeti

1. **Yükleme:** Kullanıcı PDF yükler → dosya `outputs/uploads` altına kaydedilir (boyut sınırı ~80 MB).
2. **Dönüştürme:** `converter.py` → MarkItDown ile Markdown.
3. **Temizleme ve parçalama:** `cleaner.py`, `chunker.py` → `Chunk` listesi.
4. **Oturum:** Oturumlar bellek içinde tutulur (`session_id`); tek kullanıcı / yerel demo senaryosu için uygundur.
5. **Soru yanıtı:** `retriever.py` ile sorguya göre üst sıradaki parçalar seçilir → `llm_client.py` bağlamlı yanıt üretir.
6. **Insight görevleri:** `insight_engine.py` her görev için uygun anahtar kelime sorgusu ile parça çeker ve göreve özel talimatla LLM çağırır.

---

## Gereksinimler

- **Python 3.10+**
- **OpenAI uyumlu** bir LLM sunucusu (ör. LM Studio’da yerel sunucu, `http://...:port/v1` kökü)
- PDF’lerin metin içermesi veya MarkItDown’ın işleyebildiği biçimde olması (tamamen görüntü tabanlı, boş çıktı veren PDF’ler desteklenmez)

---

## Kurulum

### 1. Depoyu klonlayın

```bash
git clone <repo-url>
cd DocuMind
```

### 2. Sanal ortam ve bağımlılıklar

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Ortam değişkenleri

`.env.example` dosyasını `.env` olarak kopyalayın ve kendi LLM adresiniz ve model adınızla düzenleyin:

```bash
copy .env.example .env
```

`.env` **asla** versiyon kontrolüne eklenmemelidir; depoda yalnızca `.env.example` bulunur.

---

## Yapılandırma (`.env`)

| Değişken | Açıklama | Örnek |
|----------|----------|--------|
| `LLM_BASE_URL` | OpenAI uyumlu API kökü; uç `/v1` ile bitebilir veya eksikse uygulama ekler | `http://localhost:1234/v1` |
| `LLM_API_KEY` | Sunucu anahtar gerektirmiyorsa `local` | `local` |
| `LLM_MODEL` | Sunucuda yüklü model kimliği | LM Studio’da listelenen tam ad |
| `LLM_TEMPERATURE` | Örnekleme sıcaklığı | `0.25` |
| `LLM_TIMEOUT` | İstek zaman aşımı (saniye); büyük modeller için artırın | `300` veya `600` |
| `LLM_MAX_TOKENS` | İsteğe bağlı; boş, `0` veya negatif → sunucu varsayılanı | |
| `LLM_HTTP_TRUST_ENV` | `true` yapılırsa `HTTP_PROXY`/`HTTPS_PROXY` kullanılır; LAN’daki sunucuya bağlanırken genelde **kapalı** bırakın | `false` |
| `OUTPUT_DIR` | Markdown yan çıktıları ve yüklemeler | `outputs` |
| `TOP_K_RETRIEVAL` | Soru/insight için kaç parça bağlama alınacağı | `3` |

---

## Çalıştırma

### Windows: tek tık

Proje kökünde **`start_web.bat`** dosyasına çift tıklayın. Gerekirse `.venv` oluşturur ve bağımlılıkları kurar.

- **Port:** Varsayılan olarak **8765** aralığı kullanılır; doluysa sıradaki boş port seçilir (`run_web.py`).
- İsterseniz: `set WEB_PORT=9000` ile tercih edilen port denenir.

### Komut satırı

```bash
python run_web.py
```

Bu komut uygun portu seçer, birkaç saniye sonra tarayıcıyı açar ve `uvicorn` ile `web_app:app` sunucusunu başlatır.

Doğrudan uvicorn:

```bash
uvicorn web_app:app --host 127.0.0.1 --port 8000
```

**Sağlık kontrolü:** `GET /api/health` → `{"status":"ok","product":"DocuMind"}`

### Geliştirici: canlı yenileme

`run_web.py` varsayılan olarak `DOCUMIND_LIVE_RELOAD=1` ile çalışır; Python veya `static/` dosyaları değişince sunucu ve sayfa yenilenir. Kapatmak için:

```powershell
set DOCUMIND_LIVE_RELOAD=0
python run_web.py
```

---

## API (özet)

| Yöntem | Uç nokta | Açıklama |
|--------|----------|----------|
| `GET` | `/` | Web arayüzü (`static/index.html`) |
| `GET` | `/api/health` | Durum |
| `POST` | `/api/session` | `multipart/form-data` ile PDF yükleme; oturum oluşturur |
| `POST` | `/api/chat` | JSON: `session_id`, `message` — bağlamlı yanıt + kullanılan bölüm başlıkları |
| `POST` | `/api/insight` | JSON: `session_id`, `task` — aşağıdaki görev kimliklerinden biri |
| `GET` | `/api/dev` | Canlı yenileme açık mı |
| `GET` | `/api/dev/live-reload` | SSE (yalnızca canlı yenileme açıkken) |

### Insight görev kimlikleri (`task`)

- `executive_summary` — Yönetici özeti  
- `key_contributions` — Ana katkılar  
- `methodology_snapshot` — Yöntem özeti  
- `research_problem` — Araştırma problemi  
- `main_findings` — Ana bulgular  
- `future_work` — Gelecek çalışmalar / sınırlılıklar  
- `paper_abstract` — Konferans tarzı özet  
- `three_slide_presentation_brief` — 3 slaytlık sunum taslağı  
- `thesis_opportunity_map` — Yapılandırılmış JSON fırsat haritası  

---

## Proje dosya yapısı (özet)

| Dosya / klasör | Rol |
|----------------|-----|
| `web_app.py` | FastAPI uygulaması, API ve statik dosyalar |
| `run_web.py` | Port seçimi, tarayıcı, uvicorn |
| `start_web.bat` | Windows hızlı başlatma |
| `converter.py` | PDF → Markdown (MarkItDown) |
| `cleaner.py` / `chunker.py` | Metin temizliği ve parçalama |
| `retriever.py` | Sorguya göre parça seçimi |
| `llm_client.py` | OpenAI uyumlu istemci, hata mesajları |
| `insight_engine.py` | Insight görevleri ve retrieval sorguları |
| `session_suggestions.py` | Önerilen sorular ve görev sırası |
| `config.py` / `models.py` | Yapılandırma ve veri modelleri |
| `static/` | HTML, CSS, JS arayüzü |
| `requirements.txt` | Python bağımlılıkları |

---

## Sorun giderme

- **LLM’e bağlanılamıyor:** LM Studio veya sunucunun çalıştığını, modelin yüklü olduğunu ve `LLM_BASE_URL` / `LLM_MODEL` değerlerinin doğru olduğunu kontrol edin. Uzak makinede sunucu varsa güvenlik duvarı ve ağ erişimini doğrulayın.
- **Proxy sorunları:** Kurumsal `HTTP_PROXY` bağlantıyı bozuyorsa `LLM_HTTP_TRUST_ENV` kapalı kalsın; gerekirse `true` deneyin.
- **Zaman aşımı:** Uzun üretimler için `LLM_TIMEOUT` değerini artırın.
- **Boş PDF çıktısı:** PDF yalnızca tarama görüntüsü olabilir veya bozuk olabilir; metin tabanlı bir PDF deneyin.
- **Oturum kayboldu:** Oturumlar bellekte tutulur; sunucu yeniden başlayınca yeni PDF yüklemeniz gerekir.

---

## Lisans

Bu depodaki uygulama kodu için kendi lisans tercihinizi belirleyin. Üçüncü taraf kütüphanelerin (MarkItDown, FastAPI, vb.) lisanslarına uyun.

---

## Katkı ve geliştirme

Hata bildirimi veya iyileştirme önerileri için depo üzerinden issue / pull request kullanabilirsiniz. Yerel geliştirmede `run_web.py` ve canlı yenileme ile hızlı döngü kurulabilir.
