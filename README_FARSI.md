# راهنمای متغیرهای محیطی Dify SSO Gateway

## 📖 مقدمه

این سند برای تیم DevOps نوشته شده است و تمام متغیرهای محیطی مورد نیاز برای راه‌اندازی و اجرای Dify SSO Gateway را توضیح می‌دهد.

---

## 🔐 متغیرهای Casdoor (احراز هویت OAuth)

### `CASDOOR_CERT_PATH`
- **توضیح**: مسیر فایل گواهی Casdoor
- **نوع**: رشته متنی (String)
- **مقدار پیشنهادی**: `casdoor_cert.pem`
- **نکات مهم**:
  - فایل باید در ریشه پروژه موجود باشد
  - این گواهی برای تایید امضای JWT توکن‌های Casdoor استفاده می‌شود
  - اگر فایل یافت نشد، برنامه شروع نخواهد شد

### `CASDOOR_ENDPOINT`
- **توضیح**: آدرس سرور Casdoor
- **نوع**: URL
- **مقدار توسعه**: `http://localhost:8000/`
- **مقدار تولید**: `http://<IP_SERVER>:8000/`
- **مثال**: `http://144.172.110.149:8000/`

### `CASDOOR_CLIENT_ID`
- **توضیح**: شناسه کلاینت OAuth در Casdoor
- **نوع**: رشته متنی
- **کجا پیدا کنیم**: در تنظیمات Casdoor، بخش Applications
- **مثال**: `226a2f5a2d5258058faf`

### `CASDOOR_CLIENT_SECRET`
- **توضیح**: رمز مخفی کلاینت OAuth در Casdoor
- **نوع**: رشته متنی
- **⚠️ هشدار**: **این مقدار حساس است. هرگز در Git قرار ندهید!**
- **کجا پیدا کنیم**: در تنظیمات Casdoor، بخش Applications
- **مثال**: `93ec1dc9dcca6164e6ce1504a0fc2f15a6ae652f`

### `CASDOOR_ORG_NAME`
- **توضیح**: نام سازمان در Casdoor
- **نوع**: رشته متنی
- **مقدار پیشنهادی**: `built-in`
- **نکات**: معمولاً نام سازمان پیش‌فرض در Casdoor است

### `CASDOOR_APP_NAME`
- **توضیح**: نام اپلیکیشن ثبت‌شده در Casdoor
- **نوع**: رشته متنی
- **مقدار پیشنهادی**: `app-built-in`
- **نکات**: باید در Casdoor ثبت شده باشد

---

## 🔑 متغیرهای امنیتی

### `SECRET_KEY`
- **توضیح**: کلید مخفی برای تولید توکن‌های Dify
- **نوع**: رشته متنی طویل (حداقل 32 کاراکتر)
- **⚠️ هشدار**: **این مقدار حساس است. هرگز در Git قرار ندهید!**
- **نحوه تولید**: 
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(32))"
  ```
- **استفاده**: این کلید برای اضافه کردن امضا و رمزنگاری توکن‌ها استفاده می‌شود

---

## 🗄️ متغیرهای PostgreSQL

### `DB_USER`
- **توضیح**: نام کاربر پایگاه داده PostgreSQL
- **نوع**: رشته متنی
- **مقدار پیشنهادی**: `postgres`

### `DB_PASSWORD`
- **توضیح**: رمز عبور پایگاه داده
- **نوع**: رشته متنی
- **⚠️ هشدار**: **این مقدار حساس است!**
- **مقدار پیشنهادی**: `difyai123456`

### `DB_HOST`
- **توضیح**: آدرس سرور PostgreSQL
- **نوع**: IP یا نام میزبان
- **مقدار توسعه**: `localhost` یا `host.docker.internal`
- **مقدار تولید**: `<IP_SERVER>` (مثال: `144.172.110.149`)
- **نکات**:
  - برای Docker Compose محلی: `host.docker.internal`
  - برای سرور: IP واقعی سرور PostgreSQL

### `DB_PORT`
- **توضیح**: پورت سرور PostgreSQL
- **نوع**: عدد
- **مقدار پیشنهادی**: `5432` (پورت پیش‌فرض)
- **مثال**: `5439`
- **نکات**: بستگی به تنظیمات شما دارد

### `DB_NAME`
- **توضیح**: نام پایگاه داده
- **نوع**: رشته متنی
- **مقدار پیشنهادی**: `dify`

---

## 📦 متغیرهای Redis

### `REDIS_HOST`
- **توضیح**: آدرس سرور Redis
- **نوع**: IP یا نام میزبان
- **مقدار توسعه**: `localhost` یا `host.docker.internal`
- **مقدار تولید**: `<IP_SERVER>`
- **نکات**: همان نحوه DB_HOST

### `REDIS_PORT`
- **توضیح**: پورت سرور Redis
- **نوع**: عدد
- **مقدار پیشنهادی**: `6379` (پورت پیش‌فرض)
- **مثال**: `6378`

### `REDIS_PASSWORD`
- **توضیح**: رمز عبور Redis
- **نوع**: رشته متنی
- **⚠️ هشدار**: **این مقدار حساس است!**
- **مقدار پیشنهادی**: `difyai123456`
- **اگر Redis بدون رمز است**: خالی بگذارید یا `""`

### `REDIS_DB`
- **توضیح**: شماره پایگاه داده Redis
- **نوع**: عدد
- **مقدار پیشنهادی**: `0`
- **نکات**: معمولاً `0` استفاده می‌شود

---

## 💾 متغیرهای ذخیره‌سازی و رمزنگاری

### `STORAGE_PATH`
- **توضیح**: مسیر داخلی (در کانتینر) برای ذخیره کلیدهای رمزنگاری
- **نوع**: مسیر فایل
- **مقدار Docker**: `/app/storage`
- **مقدار توسعه محلی**: `storage/` یا مسیر کامل
- **نکات**:
  - این دایرکتوری **باید موجود باشد** یا **خودکار ایجاد می‌شود**
  - کلیدهای خصوصی تنانت در `{STORAGE_PATH}/privkeys/{tenant_id}/` ذخیره می‌شوند

### `DIFY_STORAGE_PATH`
- **توضیح**: مسیر **میزبان** (Host) برای ذخیره دایرکتوری Dify
- **نوع**: مسیر فایل
- **مقدار توسعه**: `../dify/docker/volumes/app/storage`
- **مقدار تولید**: مسیر واقعی ذخیره Dify روی سرور (مثال: `/var/lib/dify/storage`)
- **استفاده**: برای Volume Mount در docker-compose استفاده می‌شود
- **نکات**:
  - **بسیار مهم**: این مسیر باید **دقیقاً با مسیر ذخیره Dify منطبق** باشد
  - SSO Gateway و Dify API باید به یک دایرکتوری دسترسی داشته باشند
  - اگر مسیر اشتباه باشد، کلیدهای رمزنگاری قابل دسترس نخواهد بود

---

## 🌐 متغیرهای دامین

### `DIFY_DOMAIN`
- **توضیح**: آدرس دامین Dify برای تغییرمسیر و تنظیمات کوکی
- **نوع**: URL
- **مقدار توسعه**: `http://localhost`
- **مقدار تولید**: `http://<DOMAIN_NAME>` یا `http://<IP>:8088`
- **مثال**: `http://144.172.110.149:8088/`
- **نکات**: باید از `http://` یا `https://` شروع شود

### `DEFAULT_REDIRECT_URL`
- **توضیح**: URL برای تغییرمسیر در صورت خطا
- **نوع**: URL
- **مقدار پیشنهادی**: همان `DIFY_DOMAIN`
- **مثال**: `http://localhost` یا `http://144.172.110.149:8088`
- **نکات**: وقتی خطا پیش آمد، کاربر به این آدرس تغییرمسیر داده می‌شود

---

## 📋 متغیرهای الگوی پیش‌فرض

### `DEFAULT_TEMPLATE_ENABLED`
- **توضیح**: فعال‌سازی الگوی پیش‌فرض برای کاربران جدید
- **نوع**: Boolean (`true` / `false`)
- **مقدار پیشنهادی**: `true`
- **نکات**: اگر `true` باشد، الگوی DeepResearch برای کاربران جدید ایجاد می‌شود

### `DEFAULT_TEMPLATE_PATH`
- **توضیح**: مسیر فایل الگوی پیش‌فرض
- **نوع**: مسیر نسبی
- **مقدار پیشنهادی**: `apps/workflows/DeepResearch.yml`
- **نکات**: فایل باید در YAML یا JSON DSL فرمت باشد

### `DEFAULT_TEMPLATE_FOR_EXISTING_USERS`
- **توضیح**: آیا الگو برای کاربران موجود نیز ایجاد شود
- **نوع**: Boolean (`true` / `false`)
- **مقدار پیشنهادی**: `true`

### `TEMPLATE_CREATION_DELAY`
- **توضیح**: تأخیر (بر حسب ثانیه) برای ایجاد الگو
- **نوع**: عدد (ثانیه)
- **مقدار پیشنهادی**: `10`
- **نکات**: زمان انتظار برای اطمینان از آماده‌شدن سیستم

---

## 🚀 مثال کامل برای تولید

```env
# Casdoor
CASDOOR_CERT_PATH="casdoor_cert.pem"
CASDOOR_ENDPOINT=http://144.172.110.149:8000/
CASDOOR_CLIENT_ID=226a2f5a2d5258058faf
CASDOOR_CLIENT_SECRET=93ec1dc9dcca6164e6ce1504a0fc2f15a6ae652f
CASDOOR_ORG_NAME=built-in
CASDOOR_APP_NAME=app-built-in

# امنیتی
SECRET_KEY="your-secret-key-here"

# PostgreSQL
DB_USER=postgres
DB_PASSWORD=difyai123456
DB_HOST=144.172.110.149
DB_PORT=5438
DB_NAME=dify

# Redis
REDIS_HOST=144.172.110.149
REDIS_PORT=6380
REDIS_PASSWORD=difyai123456
REDIS_DB=0

# ذخیره‌سازی
STORAGE_PATH=/app/storage
DIFY_STORAGE_PATH=/var/lib/dify/storage

# دامین
DIFY_DOMAIN=http://144.172.110.149:8088/
DEFAULT_REDIRECT_URL=http://144.172.110.149:8088/

# الگو
DEFAULT_TEMPLATE_ENABLED=true
DEFAULT_TEMPLATE_PATH=apps/workflows/DeepResearch.yml
DEFAULT_TEMPLATE_FOR_EXISTING_USERS=true
TEMPLATE_CREATION_DELAY=10
```

---

## ⚠️ نکات ایمنی اهم

1. **متغیرهای حساس**:
   - `CASDOOR_CLIENT_SECRET`
   - `SECRET_KEY`
   - `DB_PASSWORD`
   - `REDIS_PASSWORD`
   - **هرگز این موارد را در Git ذخیره نکنید!**

2. **استفاده از سرویس مدیریت رمز عبور**:
   - از HashiCorp Vault
   - از AWS Secrets Manager
   - از Docker Secrets (برای Swarm)

3. **مسیرهای ذخیره‌سازی**:
   - دایرکتوری `STORAGE_PATH` باید دارای دسترسی محدود باشد
   - فقط برنامه Dify و SSO Gateway باید دسترسی داشته باشند
   - کلیدهای خصوصی **فقط خواندن برای مالک** (`0600` permissions)

---

## 🔍 بررسی تنظیمات

برای بررسی درستی متغیرهای محیطی:

```bash
# بررسی اتصال PostgreSQL
docker compose exec web python -c "
import os
import psycopg2
try:
    conn = psycopg2.connect(
        host=os.getenv('DB_HOST'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME'),
        port=os.getenv('DB_PORT')
    )
    print('✅ اتصال PostgreSQL موفق')
    conn.close()
except Exception as e:
    print(f'❌ خطا: {e}')
"

# بررسی اتصال Redis
docker compose exec web python -c "
import redis
import os
try:
    r = redis.Redis(
        host=os.getenv('REDIS_HOST'),
        port=int(os.getenv('REDIS_PORT')),
        password=os.getenv('REDIS_PASSWORD'),
        decode_responses=True
    )
    r.ping()
    print('✅ اتصال Redis موفق')
except Exception as e:
    print(f'❌ خطا: {e}')
"

# بررسی دایرکتوری ذخیره‌سازی
docker compose exec web ls -la /app/storage/
```

---

## 📞 پشتیبانی و مشکلات

اگر مشکل پیش آمد:

1. **بررسی لاگ‌ها**:
   ```bash
   docker compose logs -f web
   ```

2. **بررسی متغیرهای محیطی**:
   ```bash
   docker compose exec web env | grep -E "DB_|REDIS_|STORAGE"
   ```

3. **بررسی فایل‌های حساس**:
   ```bash
   docker compose exec web ls -la storage/privkeys/
   ```

---

## 📝 نسخه

- **نسخه**: 1.0
- **تاریخ**: دسامبر 2025
- **وضعیت**: فعال و تأیید‌شده
