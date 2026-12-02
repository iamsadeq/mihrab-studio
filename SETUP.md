# Mihrab: kurulum (ücretsiz, GitHub Actions + Cloudflare Worker)

Toplam süre: yaklaşık 20 dakika. Anahtarları **hiçbir zaman sohbete yapıştırma**. Hepsi GitHub'da
**Settings → Secrets and variables → Actions** sayfasına girilir.

```
Sen (Telegram) ──► Cloudflare Worker (bot, kuyruk, günlük zamanlayıcı, KV)
                     │  kayıt gelince / butona basınca
                     ▼
                  GitHub Actions: render.yml  → sure + ayet bul, reel'i yap, önizlemeyi Telegram'a gönder
                  GitHub Actions: publish.yml → her gün kuyruktaki sıradaki reel'i IG + YouTube'a gönder
Dosyalar Telegram'da kalır, durum Cloudflare KV'de, kod GitHub'da. Sunucu yok, kart yok.
```

## 1. Telegram (5 dk)
1. **@BotFather** → `/newbot` → isim: `Mihrab Studio`, kullanıcı adı: örn. `MihrabStudioBot`. Verdiği token = **`BOT_TOKEN`**.
2. **@userinfobot**'a herhangi bir mesaj at. Senin sayısal id'n = **`ADMIN_CHAT_ID`**. Bota sadece bu hesap erişebilir.
3. **my.telegram.org** → *API development tools* → bir uygulama oluştur. **`TELEGRAM_API_ID`** ve **`TELEGRAM_API_HASH`** buradan gelir. Bunlar botun 20 MB'tan büyük videoları indirebilmesi için gerekli.

## 2. GitHub (5 dk)
1. Yeni bir **public** repo aç, örn. `mihrab-studio`. Public olması gerekiyor, çünkü Actions dakikaları ancak öyle sınırsız oluyor. Kodda gizli bilgi yok; anahtarlar Secrets'ta durur.
2. Kodu bu repoya yükle (istersen bunu ben yaparım).
3. **Fine-grained token** oluştur:
   - Settings → Developer settings → Fine-grained tokens.
   - Repository access: sadece bu repo.
   - Permissions: **Contents: Read and write**.
   - Bu token = **`GH_DISPATCH_TOKEN`**. Bot, render'ı başlatmak için bunu kullanır.

## 3. Cloudflare (2 dk)
ai-news-bot'ta kullandığın hesap ve token aynen kullanılabilir: **`CF_API_TOKEN`** ve **`CF_ACCOUNT_ID`**.
Token'da şu izinler olmalı: *Workers Scripts: Edit*, *Workers KV Storage: Edit*, *Account Settings: Read*.

## 4. GitHub Secrets
Repo → Settings → Secrets and variables → Actions → *New repository secret*:

| Secret | Zorunlu mu? | Ne için |
|---|---|---|
| `BOT_TOKEN` | ✅ | Telegram botu |
| `ADMIN_CHAT_ID` | ✅ | Botu sadece sen kullanabilesin diye |
| `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` | ✅ | Büyük dosyaları indirmek için |
| `CF_API_TOKEN`, `CF_ACCOUNT_ID` | ✅ | Worker'ı deploy etmek için |
| `GH_DISPATCH_TOKEN` | ✅ | Botun render'ı başlatabilmesi için |
| `OPENROUTER_API_KEY` | isteğe bağlı | Caption'a tek satırlık yorum eklemek için. Model seçmek istersen *Variables* altına `OPENROUTER_MODEL` ekle. |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | paylaşım için | Instagram Reels. Facebook-login token kullanıyorsan *Variables* altına `IG_API_HOST=graph.facebook.com` ekle. |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | paylaşım için | YouTube Shorts |

## 5. Botu yayına al
Actions → **bot** → *Run workflow*. Bu workflow şunları yapar:
- Worker'ı deploy eder.
- KV'yi oluşturur.
- Webhook'u bağlar.

Webhook ve iç API şifreleri bot token'ından türetilir, ayrıca saklanmaz.

## 6. Kullanım
- Bota `/start` yaz.
- **İlk mesaj:** bot önce dilini sorar (English / فارسی / العربية). Her kullanıcı kendi dilini seçer; `/language` ile değişir.
- **Kayıt gönder:** sesli mesaj, ses dosyası ya da video, uzunluğu fark etmez. Önizleme yaklaşık 3–6 dakikada gelir.
  Bot adım adım sorar: biçim (📱 dikey · 🖥 yatay · 🎥 orijinal video) → ne kadarı (tamamı · bir bölüm, ayet butonları ya da `20-25` yazarak · 3 dakikadan uzunsa birkaç reel, kaç tane) → ses → önce dinle? → arka plan. Her bölüm bir ayetin başından başlar.
  - ✅ Onayla → kuyruğa girer, her gün **18:00 Dubai** saatinde biri paylaşılır.
  - 🔁 Yeni arka plan · ✂️ Aynı kaydın başka bir bölümü · ❌ Reddet
- **Arka plan ekle:** videoyu açıklamasına `bg` yazarak gönder. İçinde tilavet olmayan bir video gönderirsen bot da "arka plan olarak kullan" butonu çıkarır.
- `/queue` → paylaşım sırası · `/bgs` → arka plan sayısı

## Saat değiştirmek
Bota normal bir mesaj yaz, örneğin: "günlük paylaşım saatini 19:00 yap". Bot önce onay ister.
Bunun için `OPENROUTER_API_KEY` gerekiyor. `/settings` komutu şu anki saati gösterir.
Bot her 15 dakikada bir, zamanı gelen reel'leri paylaşır.

## Yerelde (bilgisayarında) test
```
.venv/Scripts/python qrm/make_reel.py KAYIT.mp4 --count 1        # gerçek render, out/ klasörüne
.venv/Scripts/python qrm/dry_run.py KAYIT.mp4 --bg ARKAPLAN.mp4  # bot akışının tamamı, anahtarsız
```
