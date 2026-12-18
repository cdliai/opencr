# <img src="public/opencr-logo.png" width="40" valign="middle" alt=""> OpenCR · Türkçe belgeler için OCR

[English](README.md) · [CDLI’de örnekler](https://cdli.ai/acik-kaynak/opencr) · [Wiki](https://github.com/cdliai/opencr/wiki/Turkce) · [Katkı verenler](https://cdli.ai/acik-kaynak/katki-verenler?project=opencr)

OpenCR, taranmış PDF’leri optik karakter tanıma (OCR) ile okur. Çıktıyı sayfa ve belge düzeyinde Parquet biçiminde kaydeder. Türkçe arşivlerde arama yaparken veya bir dil modeli için veri hazırlarken ham metni, temiz metni ve sayfa numarasını birlikte inceleyebilirsiniz.

## GPU olmadan deneyin

[Anadolu OCR Corpus örneği](https://github.com/cdliai/opencr/wiki/Corpus) 52 PDF’den çıkarılan 18.897 sayfayı içerir. Test bölümünü indirip 104. sayfada satır sonunda bölünen bir sözcüğün nasıl birleştiğini denetleyin. Kayıtların otomatik kontrol durumları doğruluk ölçümü sağlamaz. [Karakter ve sözcük hata oranlarını](https://github.com/cdliai/opencr/wiki/Evaluation) bağımsız bir referans metinle ölçün.

[Ölçüm aracını](benchmarks/README.md) depo kökünde Python 3.11 veya üzeriyle sınayın. Örnek çıktıda dördüncü sayfa, eksik sayfaların nasıl sayıldığını göstermek için atlandı.

```bash
python3 benchmarks/run.py benchmarks/fixtures/synthetic-gold.jsonl benchmarks/fixtures/synthetic-hypotheses.jsonl
```

## Metin çıkarma ve denetim

OpenCR, görüntü içermeyen PDF sayfalarında önce gömülü metni denetler. Kısa, bozuk veya görsel içeren sayfalarda OCR kullanır. Her sayfada OCR için `PREFER_EMBEDDED_TEXT=false` ayarlayın. `embedded_pdf_text` kaydında model denemesi ve görüntü çözünürlüğü sıfırdır.

Dışa aktarma dosyasındaki `quality.review` alanı dışlanan sayfaları ve nedenlerini gösterir. Sayfa sayısı tutmazsa belgeyi ayırırız. Boş, başarısız veya ağır hata içeren sayfaların metni dışarı aktarılmaz. Belge içinde yerleri boş kalır. Ağır hata içermeyen uyarıları koruruz. Özgün dosyalar çalışma dizininde kalır.

[50 Türkçe sayfada yayımlanmış üç model çıktısının karşılaştırması](benchmarks/RESULTS.md).

## Kurulum

### Docker ile çalıştırma

Docker, NVIDIA GPU ve NVIDIA Container Toolkit gerekir.
```bash
docker compose up -d
```

http://localhost:39672 adresinde **Documents → Upload PDFs** yoluyla PDF yükleyin. Belgeyi seçip **Start run** düğmesine basın. Uyarı alan sayfaları **Runs** bölümünden inceleyin.

### Harici model sunucusuyla geliştirme

DeepSeek-OCR-2 çalıştıran, OpenAI uyumlu bir sunucunuz varsa aşağıdaki adımları izleyin. Sunucu anahtar istiyorsa uygulamayı başlatmadan önce `MODEL_API_KEY` ortam değişkenini ayarlayın.

1. **Klasör ve Ortam Hazırlığı:**
   ```bash
   mkdir -p input output
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r ocr_pipeline/requirements.txt
   ```

2. **Başlatma:**
   ```bash
   export INPUT_DIR="./input"
   export OUTPUT_DIR="./output"
   HOST=127.0.0.1 MODEL_BACKEND=remote MODEL_SERVER_URL="https://your-endpoint" ./scripts/start.sh
   ```
   Erişim: **http://localhost:39672**

## Yapılandırma

Ortam değişkenleriyle (ya da bir `.env` dosyasıyla) ayarlanır:

| Değişken             | Varsayılan                       | Açıklama                                                                                          |
| -------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------- |
| `MODEL_BACKEND`      | `vllm`                           | Paketteki NVIDIA model sunucusu için `vllm`, başka bir OpenAI uyumlu uç nokta için `remote`.      |
| `MODEL_SERVER_URL`   | `http://ocr-model:39671`         | `vllm` / `remote` arka uçlarının temel adresi.                                                    |
| `MODEL_NAME`         | `deepseek-ai/DeepSeek-OCR-2`     | Model adı.                                                                                        |
| `MODEL_API_KEY`      | `EMPTY`                          | Uzak uç noktalar için API anahtarı.                                                               |
| `INPUT_DIR`          | `./input` (ya da `/data/input`)  | PDF'lerin okunacağı klasör.                                                                       |
| `OUTPUT_DIR`         | `./output` (ya da `/data/output`)| Çıktıların ve SQLite veritabanının yazılacağı klasör.                                             |
| `HOST` / `PORT`      | `0.0.0.0` / `39672`              | Web konsolunun dinlediği adres.                                                                   |
| `HF_OAUTH_CLIENT_ID` | tanımsız                         | Yayınlama akışında "HuggingFace ile giriş yap"ı açar. Ayrıntılar aşağıda.                          |
| `APP_SESSION_SECRET` | her süreçte rastgele             | Çerez imzalama anahtarı. Üretimde sabit bir değer verin.                                          |

## HuggingFace'e yayınlama

Tamamlanan çalıştırmalar bir HuggingFace veri seti deposuna gönderilebilir. İki yol var:

1. **Token yapıştırma (varsayılan).** Operatör konsolunda **Publish to HuggingFace**'e tıklayıp bir HF yazma token'ı yapıştırın. Sunucu ortamında `HF_TOKEN` tanımlıysa yapıştırmaya gerek kalmaz.
2. **HuggingFace ile giriş (paylaşılan kurulumlar için önerilir).** OAuth'u yapılandırdığınızda kullanıcılar kendi HF hesaplarıyla giriş yapar ve yayınlama onların token'ıyla yapılır. Oturum açılmadan yayınlama düğmesi görünmez.

### HF OAuth (isteğe bağlı)

1. https://huggingface.co/settings/connected-applications/new adresinde bir OAuth uygulaması oluşturun. Yönlendirme adresi `https://sunucunuz/api/auth/callback`, kapsamlar `openid profile write-repos` olsun.
2. Sunucuda şunları tanımlayın:

```bash
export HF_OAUTH_CLIENT_ID=...
export HF_OAUTH_CLIENT_SECRET=...
export HF_OAUTH_REDIRECT_URI=https://sunucunuz/api/auth/callback
export APP_SESSION_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
```

3. Sunucuyu yeniden başlatın; üst çubukta **Sign in with HuggingFace** düğmesi belirir.

Yayınlanan veri setleri `opencr` etiketiyle işaretlenir, böylece [HuggingFace etiket aramasında](https://huggingface.co/datasets?other=opencr) bulunabilir.

## Mimari

- **Arka uç:** vLLM üzerinde DeepSeek-OCR-2 (GPU öncelikli). İsterseniz herhangi bir OpenAI uyumlu uç nokta.
- **Hat ve API:** FastAPI; içe alma → sayfa render → OCR → temizleme → doğrulama → dışa aktarma.
- **Konsol:** düz HTML + Alpine.js, derleme adımı yok.
- **Çıktılar:** `pages.parquet`, `documents.parquet`, `manifest.json`; deterministik train/validation/test bölmesi.

Durum SQLite'ta ve dosya sisteminde tutulur; tek makinede çalışmak için ayrı bir kuyruk/broker gerekmez. Ayrıntılı tasarım için: [docs/architectural-overhaul-v2.md](./docs/architectural-overhaul-v2.md).

## Geliştirme

```bash
make install         # sanal ortamı kurar, bağımlılıkları yükler
make run             # geliştirme sunucusunu başlatır
make test            # pytest
make lint            # ruff check
```

Testler `tests/` altında.

## Katkı

[Geliştirme öncelikleri](https://github.com/cdliai/opencr/wiki/Roadmap) · [Açık konular](https://github.com/cdliai/opencr/issues)

Katkılara açığız: hata bildirimleri, Türkçe test örnekleri, başka OCR motorlarıyla karşılaştırmalar, kurulum tarifleri ve doküman çevirileri özellikle işimize yarar. Ayrıntılar için [CONTRIBUTING.md](./CONTRIBUTING.md).

## Lisans

Apache 2.0, bkz. [LICENSE](./LICENSE).

---
*OpenCR, doküman arşivlerini dijitalleştirip modern yapay zeka dünyasına taşımak için [cdli.ai](https://cdli.ai) tarafından geliştirilmiştir.*
