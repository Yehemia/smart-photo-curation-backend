# **Technical Design Document (TDD)**

## **Smart Photo Curation Assistant**

**Versi:** 1.1  
**Platform:** Web Application  
**Status:** Technical Design  
**Tanggal:** 20 November 2026

---

# **1\. Introduction**

## **1.1. Overview**

Smart Photo Curation Assistant merupakan aplikasi berbasis web yang membantu fotografer melakukan proses awal kurasi foto menggunakan teknologi Computer Vision.

Aplikasi menggunakan dua proses utama:

1. **Face Detection:** mendeteksi lokasi wajah dalam foto.  
2. **Facial Expression Classification:** mengklasifikasikan ekspresi wajah yang terdeteksi ke dalam tujuh kelas ekspresi.

Hasil analisis AI ditampilkan sebagai informasi pendukung bagi fotografer. Keputusan akhir untuk menyimpan atau menolak foto tetap dilakukan secara manual oleh pengguna.

## **1.2. Technical Objectives**

* Mengembangkan aplikasi web untuk mengelola dan mengkurasi foto.  
* Memproses foto secara asynchronous menggunakan queue processing.  
* Mengintegrasikan model Face Detection dan Expression Classification.  
* Menyimpan metadata hasil inference agar tidak perlu melakukan prediksi berulang.  
* Menyediakan fitur ekspor foto berdasarkan hasil kurasi pengguna.  
* Menggunakan layanan cloud agar aplikasi dapat berjalan tanpa VPS pribadi.

## **1.3. Architectural Principles**

1. Separation of Concerns: frontend, backend, worker, dan model memiliki tanggung jawab masing-masing.  
2. Asynchronous Processing: pemrosesan gambar tidak dilakukan secara langsung dalam HTTP request.  
3. Model Independence: model Machine Learning dapat diganti tanpa harus mengubah keseluruhan aplikasi.  
4. Database as Source of Truth: status pemrosesan dan hasil inference disimpan di database.  
5. Original File Preservation: foto asli tidak dimodifikasi oleh proses inference.  
6. Human-in-the-Loop: AI hanya memberikan informasi pendukung, bukan keputusan kurasi otomatis.

---

# **2\. Technology Stack**

| Komponen | Teknologi | Fungsi |
| ----- | ----- | ----- |
| Frontend | Next.js | Antarmuka aplikasi |
| Language | TypeScript | Pengembangan frontend |
| Styling | Tailwind CSS | Styling UI |
| Backend | FastAPI | REST API |
| Language | Python | Backend dan inference |
| Task Queue | Celery | Background task processing |
| Message Broker | Upstash Redis | Antrean pekerjaan |
| Database | TiDB Cloud | Penyimpanan data aplikasi |
| Object Storage | Cloudflare R2 | Penyimpanan foto |
| Model Runtime | ONNX Runtime | Menjalankan model ONNX |
| Containerization | Docker | Packaging worker dan local development |
| Frontend Deployment | Vercel | Hosting frontend |
| Backend Deployment | Vercel Functions | Hosting API |
| Worker Deployment | Vercel Daemons | Background worker |
| Version Control | Git & GitHub | Pengelolaan source code dan model |

Catatan: kompatibilitas TiDB, ketersediaan Vercel Daemons, serta batas resource layanan perlu diverifikasi dan diuji sebelum deployment produksi.

---

# **3\. System Architecture**

## **3.1. High-Level Architecture**

```
flowchart TD
    U[User / Photographer]

    subgraph Frontend
        WEB[Next.js Web Application]
    end

    subgraph Backend
        API[FastAPI]
        DB[(TiDB Cloud)]
    end

    subgraph Storage
        R2[(Cloudflare R2)]
    end

    subgraph Processing
        REDIS[(Upstash Redis)]
        CELERY[Celery Worker]
        FD[Face Detection]
        EC[Expression Classification]
    end

    U --> WEB
    WEB --> API
    API --> DB
    API --> R2
    API --> REDIS
    REDIS --> CELERY
    CELERY --> R2
    CELERY --> FD
    FD --> EC
    EC --> DB
    WEB --> API
```

## **3.2. Component Responsibilities**

**Frontend**

* Menampilkan dashboard dan proyek pengguna.  
* Mengelola proses upload banyak foto secara batch.  
* Menampilkan galeri foto menggunakan thumbnail WebP agar pemuatan grid cepat, serta foto asli pada tampilan detail.  
* Menampilkan hasil deteksi dan klasifikasi ekspresi.  
* Menyediakan fitur kurasi dan ekspor.

**Backend**

* Mengelola autentikasi dan otorisasi.  
* Mengelola proyek dan metadata foto.  
* Membuat batch presigned URL untuk upload.  
* Mengonfirmasi batch upload foto.  
* Memasukkan pekerjaan ke queue.  
* Menyediakan hasil inference kepada frontend.  
* Mengelola permintaan ekspor.

**Worker**

* Mengambil pekerjaan dari queue.  
* Mengunduh foto asli satu kali dari Cloudflare R2 ke memori (RAM).  
* Membuat thumbnail WebP dari gambar di memori dan mengunggahnya ke Cloudflare R2.  
* Menjalankan Face Detection dari gambar di memori yang sama.  
* Melakukan face cropping dan preprocessing.  
* Menjalankan Expression Classification.  
* Menyimpan lokasi thumbnail dan hasil inference ke database.  
* Menangani retry dan kegagalan pemrosesan.

**Database**

* Menyimpan data pengguna dan proyek.  
* Menyimpan metadata foto (termasuk lokasi foto asli dan thumbnail WebP).  
* Menyimpan hasil deteksi dan prediksi.  
* Menyimpan status pekerjaan dan ekspor.

**Object Storage**

* Menyimpan foto asli dan thumbnail WebP.  
* Menyediakan akses file melalui presigned URL.  
* Menyimpan file ZIP hasil ekspor jika diperlukan.

---

# **4\. Repository Architecture**

Pengembangan aplikasi menggunakan repository terpisah berdasarkan tanggung jawab masing-masing.

## **4.1. Repository Structure**

```
Smart-Photo-Curation-Assistant/
│
├── smart-photo-curation-web/
│   └── Frontend Next.js
│
├── smart-photo-curation-backend/
│   └── FastAPI dan Celery Worker
│
├── smart-photo-curation-models/
│   └── Model ONNX siap inference
│
└── smart-photo-curation-training/
    └── Notebook, training scripts, dan eksperimen
```

## **4.2. Repository Responsibilities**

| Repository | Penanggung Jawab | Tanggung Jawab |
| ----- | ----- | ----- |
| `smart-photo-curation-web` | Application Developer | Frontend |
| `smart-photo-curation-backend` | Application Developer | Backend, API, worker, dan integrasi |
| `smart-photo-curation-models` | Bersama | Penyimpanan model ONNX dan dokumentasi |
| `smart-photo-curation-training` | ML Developer | Dataset preparation, eksperimen, dan training |

Repository training dan model memiliki tujuan berbeda.

* Training repository menyimpan proses pengembangan dan eksperimen model.  
* Models repository menyimpan artifact model yang sudah dipilih dan siap digunakan oleh aplikasi.

## **4.3. Backend Project Structure**

```
smart-photo-curation-backend/
│
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── api/
│   │   │   ├── core/
│   │   │   ├── models/
│   │   │   ├── schemas/
│   │   │   ├── services/
│   │   │   ├── repositories/
│   │   │   └── integrations/
│   │   ├── Dockerfile
│   │   └── main.py
│   │
│   └── worker/
│       ├── app/
│       │   ├── tasks/
│       │   ├── ml/
│       │   ├── models/
│       │   ├── services/
│       │   ├── integrations/
│       │   └── celery_app.py
│       │
│       ├── models/
│       │   ├── face_detector.onnx
│       │   └── expression_classifier.onnx
│       │
│       ├── Dockerfile
│       ├── pyproject.toml
│       └── uv.lock
│
├── docker/
│   └── docker-compose.yml
│
├── docs/
├── pyproject.toml
├── uv.lock
├── vercel.json
└── README.md
```

Pemisahan `apps/api` dan `apps/worker` dirancang bersifat mandiri (*self-contained*) tanpa folder `packages/shared/` di luar keduanya:

* Pada **Vercel Daemons**, properti `"root": "apps/worker/"` di `vercel.json` menjadi **Docker build context**, sehingga `apps/worker/Dockerfile` hanya menyalin file yang berada di dalam `apps/worker/`.  
* Pada **Vercel Functions**, FastAPI dideteksi melalui `pyproject.toml` di root repository (`entrypoint = "apps.api.main:app"`) yang hanya memuat dependensi REST API ringan tanpa `onnxruntime` atau `opencv`.  
* Pada **Local Development**, `docker/docker-compose.yml` menggunakan `apps/api/Dockerfile` dan `apps/worker/Dockerfile` untuk menjalankan container `api`, `worker`, dan `redis` lokal secara bersamaan.  
* Folder `apps/worker/models/` merupakan lokasi model ketika worker dijalankan. File model tersebut berasal dari repository `smart-photo-curation-models` dan dimasukkan saat proses Docker build.

---

# **5\. Frontend Architecture**

## **5.1. Technology**

* Next.js  
* TypeScript  
* Tailwind CSS

## **5.2. Feature Structure**

Struktur mengikuti konfigurasi Next.js App Router pada repository `smart-photo-curation-web` (direktori `app/` pada root project dengan alias `@/*` mengarah ke `./*`):

```
smart-photo-curation-web/
├── app/
│   ├── layout.tsx
│   ├── page.tsx                  # Redirect ke /dashboard atau /login
│   ├── (auth)/
│   │   ├── layout.tsx            # Layout public tanpa sidebar
│   │   ├── login/
│   │   │   └── page.tsx
│   │   └── register/
│   │       └── page.tsx
│   └── (app)/
│       ├── layout.tsx            # App Shell (Sidebar + Topbar + Auth Guard)
│       ├── dashboard/
│       │   └── page.tsx
│       ├── projects/
│       │   ├── page.tsx
│       │   └── [id]/
│       │       ├── page.tsx      # Project Detail
│       │       └── upload/
│       │           └── page.tsx  # Upload Photos
│       ├── gallery/
│       │   ├── page.tsx          # Gallery (mendukung ?projectId=)
│       │   └── [photoId]/
│       │       └── page.tsx      # Photo Detail
│       ├── exports/
│       │   └── page.tsx          # Exports (mendukung ?projectId=)
│       └── settings/
│           └── page.tsx          # Settings (info akun & Logout)
│
├── components/
│   ├── ui/
│   ├── layout/                   # Sidebar, Topbar, Breadcrumb
│   └── shared/
│
├── features/
│   ├── auth/
│   ├── projects/
│   ├── uploads/
│   ├── gallery/
│   ├── curation/
│   └── exports/
│
├── lib/
├── hooks/
├── services/
├── types/
└── utils/
```

## **5.3. Main Pages & Route Map**

| Page | Route | Layout Group | Fungsi | Endpoint Utama |
| ----- | ----- | ----- | ----- | ----- |
| Login | `/login` | `(auth)` | Autentikasi pengguna | `POST /api/v1/auth/login` |
| Register | `/register` | `(auth)` | Registrasi pengguna baru | `POST /api/v1/auth/register` |
| Dashboard | `/dashboard` | `(app)` | Ringkasan proyek, foto, dan pemrosesan | `GET /api/v1/projects`, `GET /api/v1/exports` |
| Projects | `/projects` | `(app)` | Pengelolaan daftar proyek foto | `GET/POST/PATCH/DELETE /api/v1/projects` |
| Project Detail | `/projects/[id]` | `(app)` | Ringkasan status foto proyek & pintasan aksi | `GET /api/v1/projects/{id}` |
| Upload Photos | `/projects/[id]/upload` | `(app)` | Batch upload foto ke proyek via R2 | `POST /api/v1/projects/{id}/photos/upload-urls`, `confirm-uploads` |
| Photo Gallery | `/gallery` | `(app)` | Galeri hasil pemrosesan & filter lintas/per proyek | `GET /api/v1/photos`, `GET /api/v1/projects/{id}/photos`, `PATCH /api/v1/photos/{id}/curation` |
| Photo Detail | `/gallery/[photoId]` | `(app)` | Detail foto resolusi asli, bounding box, prediksi, & kurasi | `GET /api/v1/photos/{id}`, `GET /api/v1/photos/{id}/processing`, `PATCH /api/v1/photos/{id}/curation`, `POST /api/v1/photos/{id}/reprocess` |
| Exports | `/exports` | `(app)` | Daftar riwayat export, buat export baru, & unduh ZIP | `GET /api/v1/exports`, `POST /api/v1/projects/{id}/exports`, `GET /api/v1/exports/{id}`, `download` |
| Settings | `/settings` | `(app)` | Informasi akun aktif & aksi Logout (MVP) | `GET /api/v1/auth/me` |

## **5.4. Navigation Architecture & Screen Flow**

Navigasi aplikasi memisahkan halaman autentikasi (`(auth)`) dari ruang kerja utama (`(app)`):

* **Sidebar Navigasi Top-Level:** Menampilkan 5 menu utama yang selalu dapat diakses di seluruh halaman `(app)`: **Dashboard** (`/dashboard`), **Projects** (`/projects`), **Gallery** (`/gallery`), **Exports** (`/exports`), dan **Settings** (`/settings`).
* **Breadcrumb & Nested Context:** Halaman turunan (`/projects/[id]`, `/projects/[id]/upload`, `/gallery/[photoId]`) menampilkan breadcrumb pada Topbar agar pengguna mudah kembali ke halaman induk.
* **Konteks Proyek via Query String:** Ketika pengguna masuk ke Gallery atau Exports dari halaman Project Detail atau setelah Upload selesai, aplikasi meneruskan `?projectId={id}` agar filter proyek langsung aktif tanpa membatasi akses lintas proyek.
* **Navigasi Cepat Kurasi:** Halaman Photo Detail (`/gallery/[photoId]`) menyediakan tombol **Prev / Next** untuk meninjau foto berurutan sesuai filter aktif di Gallery.
* **Auth Guard & Redirect:**
  * `/` mengarahkan ke `/dashboard` jika sesi valid, atau ke `/login` jika belum autentikasi.
  * Semua route di bawah `(app)` memverifikasi sesi (melalui `GET /api/v1/auth/me`); bila tidak valid, diarahkan ke `/login`.
  * Pengguna terautentikasi yang mengakses `/login` atau `/register` diarahkan ke `/dashboard`.

```mermaid
flowchart TD
    ROOT["/"] -->|Unauthenticated| LOGIN["/login"]
    ROOT -->|Authenticated| DASH["/dashboard"]
    LOGIN <--> REG["/register"]
    LOGIN -->|Success| DASH
    REG -->|Success| DASH

    subgraph APP_SHELL["(app) App Shell - Top-Level Sidebar"]
        DASH["/dashboard"]
        PROJ["/projects"]
        GAL["/gallery"]
        EXP["/exports"]
        SET["/settings"]
    end

    DASH -->|Open project| PROJ_DETAIL["/projects/[id]"]
    PROJ -->|Select project| PROJ_DETAIL
    PROJ_DETAIL -->|Upload photos| UPLOAD["/projects/[id]/upload"]
    UPLOAD -->|Batch confirmed (?projectId)| GAL
    PROJ_DETAIL -->|Open gallery (?projectId)| GAL
    PROJ_DETAIL -->|Manage exports (?projectId)| EXP
    GAL -->|Open photo| PHOTO_DETAIL["/gallery/[photoId]"]
    PHOTO_DETAIL -->|Back to gallery| GAL
    SET -->|Logout| LOGIN
```

## **5.5. Gallery Interface**

Galeri menampilkan:

* Thumbnail WebP pada tampilan grid galeri (dan foto asli pada tampilan detail foto).  
* Bounding box wajah.  
* Label ekspresi.  
* Confidence score.  
* Status pemrosesan.  
* Status kurasi pengguna.

Status kurasi:

* `pending`  
* `keep`  
* `reject`

Frontend tidak menjalankan inference model. Frontend hanya menampilkan hasil yang telah disimpan oleh backend.

---

# **6\. Backend Architecture**

## **6.1. Technology**

* FastAPI  
* Python  
* SQLAlchemy  
* Alembic  
* Pydantic  
* Celery  
* ONNX Runtime

## **6.2. Architecture Pattern**

Backend menggunakan pendekatan modular monolith dengan pemisahan tanggung jawab:

**API Layer**

* Menerima HTTP request.  
* Melakukan validasi input.  
* Mengembalikan HTTP response.

**Service Layer**

* Menangani business logic.  
* Mengatur alur proses aplikasi.

**Repository Layer**

* Mengelola operasi database.

**Integration Layer**

* Menghubungkan aplikasi dengan layanan eksternal seperti Redis dan Cloudflare R2.

**Worker Layer**

* Menjalankan background processing.  
* Menangani inference dan export task.

## **6.3. API Endpoints**

| Method | Endpoint | Fungsi |
| ----- | ----- | ----- |
| POST | `/api/v1/auth/register` | Registrasi |
| POST | `/api/v1/auth/login` | Login |
| GET | `/api/v1/auth/me` | Informasi akun pengguna aktif |
| GET | `/api/v1/projects` | Daftar proyek |
| POST | `/api/v1/projects` | Membuat proyek |
| GET | `/api/v1/projects/{id}` | Detail proyek |
| PATCH | `/api/v1/projects/{id}` | Memperbarui proyek |
| DELETE | `/api/v1/projects/{id}` | Menghapus proyek |
| POST | `/api/v1/projects/{id}/photos/upload-urls` | Membuat batch presigned upload URL |
| POST | `/api/v1/projects/{id}/photos/confirm-uploads` | Konfirmasi batch upload foto |
| GET | `/api/v1/photos` | Daftar foto lintas proyek (filter opsional `project_id`, ekspresi, status) |
| GET | `/api/v1/projects/{id}/photos` | Daftar foto pada satu proyek |
| GET | `/api/v1/photos/{id}` | Detail foto |
| GET | `/api/v1/photos/{id}/processing` | Status pemrosesan |
| PATCH | `/api/v1/photos/{id}/curation` | Mengubah status kurasi |
| POST | `/api/v1/photos/{id}/reprocess` | Meminta pemrosesan ulang |
| GET | `/api/v1/exports` | Daftar riwayat export job (filter opsional `project_id`) |
| POST | `/api/v1/projects/{id}/exports` | Membuat export job |
| GET | `/api/v1/exports/{id}` | Status export |
| GET | `/api/v1/exports/{id}/download` | Mengambil download URL |

Endpoint dapat disesuaikan ketika implementasi dimulai.

---

# **7\. Database Design**

Database menggunakan TiDB Cloud dengan pendekatan relasional.

## **7.1. Main Tables**

### **users**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| email | VARCHAR | Email pengguna |
| password\_hash | VARCHAR | Password hash |
| created\_at | TIMESTAMP | Waktu pembuatan |

### **projects**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| user\_id | UUID | Pemilik proyek |
| name | VARCHAR | Nama proyek |
| description | TEXT | Deskripsi |
| created\_at | TIMESTAMP | Waktu pembuatan |

### **photos**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| project\_id | UUID | Relasi proyek |
| object\_key | VARCHAR | Lokasi file foto asli di R2 |
| thumbnail\_key | VARCHAR | Lokasi file thumbnail WebP di R2 (nullable sebelum worker selesai) |
| filename | VARCHAR | Nama file |
| mime\_type | VARCHAR | Format file |
| file\_size | BIGINT | Ukuran file |
| width | INTEGER | Lebar foto |
| height | INTEGER | Tinggi foto |
| processing\_status | VARCHAR | Status pemrosesan |
| curation\_status | VARCHAR | Status kurasi |
| created\_at | TIMESTAMP | Waktu upload |

### **faces**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| photo\_id | UUID | Relasi foto |
| bbox\_x | FLOAT | Koordinat X ternormalisasi |
| bbox\_y | FLOAT | Koordinat Y ternormalisasi |
| bbox\_width | FLOAT | Lebar bounding box ternormalisasi |
| bbox\_height | FLOAT | Tinggi bounding box ternormalisasi |
| detection\_confidence | FLOAT | Confidence deteksi |
| detector\_version | VARCHAR | Versi detector |

Koordinat bounding box disimpan dalam rentang 0 sampai 1 agar dapat disesuaikan dengan ukuran tampilan foto.

### **predictions**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| face\_id | UUID | Relasi wajah |
| predicted\_label | VARCHAR | Label prediksi |
| confidence | FLOAT | Confidence prediksi |
| probabilities | JSON | Probabilitas setiap kelas |
| classifier\_version | VARCHAR | Versi classifier |
| created\_at | TIMESTAMP | Waktu prediksi |

### **processing\_jobs**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| photo\_id | UUID | Foto yang diproses |
| task\_id | VARCHAR | Celery task ID |
| status | VARCHAR | Status pekerjaan |
| attempts | INTEGER | Jumlah percobaan |
| error\_message | TEXT | Informasi error |
| created\_at | TIMESTAMP | Waktu pembuatan |
| completed\_at | TIMESTAMP | Waktu selesai |

### **export\_jobs**

| Column | Type | Description |
| ----- | ----- | ----- |
| id | UUID | Primary key |
| project\_id | UUID | Relasi proyek |
| status | VARCHAR | Status export |
| object\_key | VARCHAR | Lokasi ZIP di R2 |
| created\_at | TIMESTAMP | Waktu pembuatan |
| completed\_at | TIMESTAMP | Waktu selesai |

## **7.2. Relationships**

```
erDiagram
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ PHOTOS : contains
    PHOTOS ||--o{ FACES : detects
    FACES ||--o{ PREDICTIONS : has
    PHOTOS ||--o{ PROCESSING_JOBS : processes
    PROJECTS ||--o{ EXPORT_JOBS : exports
```

---

# **8\. Image Upload Architecture**

## **8.1. Direct-to-Cloudflare R2**

Foto diunggah langsung dari browser ke Cloudflare R2 menggunakan mekanisme batch presigned URL untuk memangkas jumlah HTTP request ke backend saat mengunggah ratusan foto.

Alur:

1. Frontend meminta batch upload URL ke FastAPI dengan mengirimkan array metadata file (`upload-urls`).  
2. Backend membuat record metadata foto di database dengan status `uploading`.  
3. Backend menghasilkan daftar presigned PUT URL untuk masing-masing foto.  
4. Frontend mengunggah foto-foto asli langsung ke R2.  
5. Frontend mengirim konfirmasi batch upload ke backend (`confirm-uploads`).  
6. Backend melakukan verifikasi objek di R2 menggunakan HEAD.  
7. Jika valid, status setiap foto diperbarui menjadi `queued`.  
8. Backend memasukkan processing job masing-masing foto ke Celery.

```
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant R2 as Cloudflare R2
    participant DB as TiDB
    participant Q as Redis

    U->>FE: Select Multiple Photos
    FE->>API: Request Batch Upload URLs
    API->>DB: Create Photo Metadata Records (uploading)
    API->>FE: Return List of Presigned URLs
    FE->>R2: Upload Original Photos Directly
    FE->>API: Confirm Batch Uploads
    API->>R2: Verify Objects (HEAD)
    API->>DB: Update Photo Statuses (queued)
    API->>Q: Enqueue Processing Jobs
    API->>FE: Batch Upload Confirmed
```

Keuntungan:

* Mengurangi beban transfer file dan jumlah request HTTP pada FastAPI.  
* Mendukung upload ratusan foto dalam satu sesi secara efisien.  
* Memisahkan upload dan proses inference.  
* Mengurangi risiko HTTP request timeout.

Bucket R2 harus bersifat private dan menggunakan konfigurasi CORS yang sesuai.

---

# **9\. Background Processing Architecture**

## **9.1. Queue Processing**

Celery digunakan untuk menjalankan pemrosesan foto di background.

Upstash Redis digunakan sebagai message broker.

Database menjadi sumber utama status pemrosesan, bukan Celery result backend.

## **9.2. Processing Workflow**

```
flowchart TD
    A[Photo Uploaded] --> B[Create Processing Job]
    B --> C[Enqueue to Redis]
    C --> D[Celery Worker]
    D --> E[Download Original Photo Once to RAM]
    E --> T[Generate WebP Thumbnail & Upload to R2]
    T --> F[Face Detection from Image in RAM]
    F --> G{Face Found?}
    G -->|Yes| H[Crop Detected Faces in RAM]
    G -->|No| K[Save Thumbnail Key & No-Face Result]
    H --> I[Preprocessing]
    I --> J[Expression Classification]
    J --> L[Save Thumbnail Key, Faces & Predictions]
    K --> M[Update Processing Status]
    L --> M
```

## **9.3. Task Payload**

Celery task hanya menerima identifier pekerjaan, bukan binary gambar.

Contoh:

```
process_photo.delay(
    photo_id="photo-uuid",
    job_id="job-uuid"
)
```

Worker kemudian:

1. Mengambil metadata foto dari database.  
2. Mengambil `object_key` dari metadata.  
3. Mengunduh foto asli dari R2 satu kali ke dalam memori (RAM).  
4. Membuat thumbnail berformat WebP dari gambar di memori dan mengunggahnya ke R2 (`thumbnails/{photo_id}.webp`).  
5. Menjalankan inference Face Detection dan Expression Classification dari gambar di memori yang sama.  
6. Menyimpan `thumbnail_key`, koordinat wajah, dan prediksi ekspresi ke database.  
7. Memperbarui status pekerjaan menjadi `completed`.

## **9.4. Processing Status**

Status foto:

* `uploading`  
* `queued`  
* `processing`  
* `completed`  
* `failed`

Status kurasi tetap terpisah:

* `pending`  
* `keep`  
* `reject`

## **9.5. Reliability**

Implementasi harus memperhatikan:

* Idempotency untuk mencegah hasil duplikat saat task diulang.  
* Retry untuk error sementara.  
* Validasi file sebelum inference.  
* Penanganan foto tanpa wajah.  
* Penanganan banyak wajah dalam satu foto.  
* Pembaruan status yang konsisten.  
* Batas concurrency worker agar penggunaan CPU dan RAM terkendali.

---

# **10\. Machine Learning Integration**

## **10.1. Model Pipeline**

Sistem menggunakan dua model dengan tanggung jawab berbeda.

**Face Detection**

* Menerima foto utuh.  
* Mendeteksi lokasi wajah.  
* Menghasilkan bounding box dan confidence score.

**Expression Classification**

* Menerima hasil crop wajah.  
* Melakukan preprocessing sesuai kebutuhan model.  
* Menghasilkan prediksi tujuh kelas ekspresi.

Kelas ekspresi:

1. Angry  
2. Disgust  
3. Fear  
4. Happy  
5. Sad  
6. Surprise  
7. Neutral

FER2013 digunakan sebagai dataset klasifikasi ekspresi, bukan sebagai dataset training object detection.

## **10.2. ONNX Runtime**

Model dijalankan menggunakan ONNX Runtime pada Celery Worker.

Keuntungan:

* Tidak harus menggunakan framework training saat inference.  
* Model dapat dijalankan menggunakan CPU.  
* Mendukung model dari beberapa framework yang dapat diekspor ke ONNX.  
* Memisahkan proses training dari proses deployment.

Contoh:

```
import onnxruntime as ort

session = ort.InferenceSession(
    "models/expression_classifier.onnx",
    providers=["CPUExecutionProvider"]
)
```

Model dimuat satu kali saat worker mulai berjalan, bukan setiap kali task diproses.

## **10.3. Model Artifact Management**

Repository utama untuk menyimpan model:

`smart-photo-curation-models`

Struktur:

```
smart-photo-curation-models/
│
├── face-detection/
│   ├── face_detector.onnx
│   └── model_config.json
│
├── expression-classification/
│   ├── expression_classifier.onnx
│   ├── labels.json
│   └── model_config.json
│
├── evaluation/
│   ├── classification_report.json
│   └── confusion_matrix.png
│
└── README.md
```

Repository ini hanya menyimpan artifact model terpilih yang siap digunakan untuk inference, bukan seluruh dataset dan proses eksperimen.

### **Model Versioning**

Setiap model harus memiliki versi yang jelas.

Contoh:

```
face-detector-v1.0.0
expression-classifier-v1.0.0
```

Informasi versi harus disimpan dalam konfigurasi deployment dan metadata hasil inference.

Jika model diperbarui, versi baru harus diuji sebelum digunakan.

## **10.4. Model Distribution to Worker**

Model ONNX tidak diunduh setiap kali worker menjalankan task.

Distribusi model menggunakan mekanisme berikut:

1. Machine Learning Developer menyimpan model terpilih di repository `smart-photo-curation-models`.  
2. Application Developer menentukan versi model yang akan digunakan.  
3. Proses Docker build mengambil artifact dari repository model pada commit atau tag tertentu.  
4. File ONNX disalin ke folder `apps/worker/models/`.  
5. Docker image worker dibangun dengan model yang sudah disertakan.  
6. Worker memuat model dari filesystem lokal saat startup.

Contoh struktur setelah Docker build:

```
apps/worker/
├── app/
│   ├── tasks/
│   ├── ml/
│   │   ├── detector.py
│   │   ├── classifier.py
│   │   └── model_loader.py
│   └── celery_app.py
│
├── models/
│   ├── face_detector.onnx
│   └── expression_classifier.onnx
│
├── Dockerfile
├── pyproject.toml
└── uv.lock
```

**Ketentuan:**

* Repository model menjadi sumber artifact utama.  
* Worker hanya menggunakan model yang ditentukan pada saat build.  
* Versi model harus dikunci agar build dapat direproduksi.  
* Model tidak perlu diunduh dari R2 pada setiap proses inference.  
* Penggantian model dilakukan melalui pembaruan artifact dan deployment ulang worker.  
* Model lama tetap dapat ditelusuri melalui versi artifact dan metadata prediksi.

## **10.5. Docker Build Integration**

Contoh konsep Dockerfile:

```
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

COPY app/ ./app/
COPY models/ ./models/

ENV PATH="/app/.venv/bin:$PATH"
CMD ["celery", "-A", "app.celery_app:celery_app", "worker", "--loglevel=info", "--concurrency=1"]
```

Folder `models/` harus sudah berisi model yang diambil dari repository model sebelum Docker image dibangun.

Untuk implementasi, proses pengambilan model dapat dilakukan melalui CI/CD atau build script. Hindari mengambil branch terbaru tanpa versi yang dikunci.

Jika ukuran model besar, Git LFS atau penyimpanan artifact khusus dapat digunakan untuk distribusinya.

## **10.6. Model Update Strategy**

Ketika model baru tersedia:

1. ML Developer menyelesaikan eksperimen.  
2. Model baru dievaluasi.  
3. Model diekspor ke ONNX.  
4. Konfigurasi dan dokumentasi diperbarui.  
5. Artifact diberi versi baru.  
6. Application Developer mengintegrasikan versi baru ke Docker image.  
7. Dilakukan pengujian inference.  
8. Worker di-deploy ulang.

Hasil prediksi sebelumnya tetap menyimpan versi model yang digunakan pada saat pemrosesan.

# **11\. Photo Curation Architecture**

## **11.1. Manual Curation**

AI tidak menentukan keputusan akhir kurasi.

Pengguna dapat memilih:

* `pending`: belum ditinjau.  
* `keep`: foto dipertahankan.  
* `reject`: foto ditolak.

## **11.2. Gallery Filtering**

Pengguna dapat memfilter foto berdasarkan:

* Status kurasi.  
* Label ekspresi.  
* Status pemrosesan.  
* Foto dengan wajah atau tanpa wajah.

Filtering dilakukan berdasarkan metadata hasil inference yang tersimpan di database.

Sistem tidak menjalankan inference ulang ketika pengguna membuka galeri atau mengubah filter.

# **12\. Export Architecture**

Export dilakukan secara asynchronous menggunakan Celery.

Alur:

1. Pengguna meminta export proyek.  
2. Backend membuat export job.  
3. Job dimasukkan ke Redis.  
4. Worker mengambil seluruh foto dengan status `keep`.  
5. Worker mengunduh foto asli dari R2.  
6. Worker mengemas foto menjadi ZIP.  
7. ZIP diunggah ke R2.  
8. Status export diperbarui.  
9. Backend menyediakan presigned download URL.

Foto yang diekspor adalah foto asli, bukan hasil modifikasi atau crop dari model.

# **13\. Infrastructure and Deployment**

## **13.1. Deployment Architecture**

| Komponen | Platform |
| ----- | ----- |
| Frontend | Vercel |
| FastAPI | Vercel Functions |
| Celery Worker | Vercel Daemons |
| Redis | Upstash Redis |
| Database | TiDB Cloud |
| Object Storage | Cloudflare R2 |
| Model Artifacts | GitHub Repository / Git LFS |
| Local Development | Docker Compose |

## **13.2. Deployment Workflow**

```
flowchart TD
    A[GitHub Repositories] --> B[CI/CD]
    B --> C[Build Frontend]
    B --> D[Build Backend]
    B --> E[Retrieve Pinned Model Artifacts]
    E --> F[Build Worker Docker Image]
    C --> G[Vercel Frontend]
    D --> H[Vercel Functions]
    F --> I[Vercel Daemons]
    I --> J[Upstash Redis]
    H --> K[TiDB Cloud]
    I --> K
    H --> L[Cloudflare R2]
    I --> L
```

## **13.3. Important Deployment Considerations**

**Pemisahan FastAPI (Vercel Functions) dan Celery Worker (Vercel Daemons) dalam Satu Repository**

Di dalam repository `smart-photo-curation-backend`, Vercel memisahkan deployment HTTP API dan background worker melalui dua file konfigurasi di root repository:

1. **`pyproject.toml` (untuk FastAPI di Vercel Functions):**
   Mendefinisikan entrypoint aplikasi FastAPI dan hanya menyertakan dependensi ringan untuk REST API (tanpa `onnxruntime`, `opencv-python-headless`, atau file model `.onnx`) agar ukuran serverless bundle tetap kecil dan *cold start* cepat:
   ```toml
   [project]
   name = "smart-photo-curation-backend"
   version = "0.1.0"
   requires-python = ">=3.12"
   dependencies = [
       "fastapi",
       "sqlalchemy",
       "pydantic",
       "celery",
       "redis",
       "boto3",
   ]

   [tool.vercel]
   entrypoint = "apps.api.main:app"
   ```

2. **`vercel.json` (untuk Celery Worker di Vercel Daemons):**
   Mendefinisikan container worker yang berjalan terus-menerus di background menggunakan `apps/worker/Dockerfile`:
   ```json
   {
     "$schema": "https://openapi.vercel.sh/vercel.json",
     "daemons": {
       "celery-worker": {
         "root": "apps/worker/",
         "entrypoint": "Dockerfile",
         "instances": {
           "sin1": 1
         }
       }
     }
   }
   ```
   Karena properti `"root": "apps/worker/"` menjadi **Docker build context** pada Vercel Daemons, seluruh kode, `pyproject.toml`, `uv.lock`, dan folder `models/` yang dibutuhkan worker berada secara mandiri (*self-contained*) di dalam `apps/worker/`.

**Vercel Functions**

* Digunakan untuk endpoint FastAPI (`apps/api/main.py`).  
* Bersifat stateless.  
* Tidak digunakan untuk menjalankan worker Celery secara terus-menerus.

**Vercel Daemons**

* Digunakan untuk menjalankan container Celery Worker (`apps/worker/Dockerfile`).  
* Mendukung pola background consumer tanpa menerima trafik HTTP publik.  
* Menggunakan kuota *Active CPU* (5 jam/bulan pada paket Hobby) dan *Provisioned Memory* (420 GB-jam/bulan pada paket Hobby).  
* Concurrency worker perlu dibatasi (`--concurrency=1`) agar konsumsi RAM berada di kisaran 512 MB sampai 1 GB, dan jumlah instance dapat di-scale ke `0` melalui Vercel CLI (`vercel daemons scale celery-worker sin1=0`) saat sedang tidak digunakan.

**Upstash Redis**

* Digunakan sebagai broker Celery.  
* Menggunakan koneksi Redis TCP/TLS.  
* Bukan Redis REST API untuk koneksi broker Celery.

**TiDB Cloud**

* Digunakan untuk menyimpan data aplikasi.  
* Kompatibilitas MySQL (`pymysql` + TLS) harus diuji terhadap query, migration, dan ORM yang digunakan.

**Cloudflare R2**

* Digunakan untuk foto asli, thumbnail WebP, dan hasil export ZIP.  
* Bucket bersifat private.  
* Akses file menggunakan presigned URL.

**Docker**

* Digunakan untuk packaging worker pada Vercel Daemons (`apps/worker/Dockerfile`) dan untuk local development (`docker/docker-compose.yml` yang menjalankan `apps/api/Dockerfile`, `apps/worker/Dockerfile`, serta Redis lokal).  
* Model ONNX disertakan di Docker image worker.

---

# **14\. Security Considerations**

1. Password disimpan dalam bentuk hash.  
2. API menggunakan autentikasi dan otorisasi.  
3. Pengguna hanya dapat mengakses proyek dan foto miliknya.  
4. Upload file dibatasi berdasarkan ukuran dan tipe file.  
5. Presigned URL memiliki masa berlaku terbatas.  
6. Bucket R2 tidak dibuat public.  
7. Kredensial database dan layanan eksternal disimpan melalui environment variables.  
8. File upload divalidasi sebelum diproses.  
9. File sementara dihapus setelah pemrosesan atau export selesai.  
10. Hasil prediksi tidak boleh digunakan untuk menyimpulkan emosi atau kondisi psikologis seseorang.

# **15\. Observability and Error Handling**

Sistem perlu mencatat:

* API request dan error.  
* Celery task status.  
* Waktu pemrosesan setiap foto.  
* Jumlah wajah terdeteksi.  
* Kegagalan inference.  
* Kegagalan upload dan download R2.  
* Kegagalan export.  
* Versi model yang digunakan.

Error processing dibagi menjadi:

**Transient Error**

* Gangguan jaringan.  
* R2 tidak dapat diakses sementara.  
* Database mengalami gangguan sementara.

Error ini dapat dicoba kembali menggunakan retry.

**Permanent Error**

* Format file tidak didukung.  
* File rusak.  
* File tidak valid.

Error ini tidak perlu diulang secara otomatis.

---

# **16\. Testing Strategy**

## **16.1. Frontend Testing**

* Component testing.  
* Form validation.  
* Upload flow.  
* Gallery filtering.  
* Curation interaction.

## **16.2. Backend Testing**

* API testing.  
* Authentication and authorization.  
* Database integration.  
* Upload confirmation.  
* Queue enqueueing.  
* Export workflow.

## **16.3. ML Integration Testing**

* Model dapat dimuat melalui ONNX Runtime.  
* Input preprocessing sesuai konfigurasi model.  
* Output memiliki urutan label yang benar.  
* Face Detection menghasilkan bounding box valid.  
* Expression Classification menghasilkan prediksi valid.  
* Worker dapat memproses foto dengan satu atau banyak wajah.  
* Worker menangani foto tanpa wajah.  
* Model version tercatat pada hasil prediksi.

## **16.4. End-to-End Testing**

Pengujian alur lengkap:

1. Pengguna login.  
2. Pengguna membuat proyek.  
3. Pengguna mengunggah beberapa foto.  
4. Sistem memproses foto melalui queue.  
5. Hasil inference tersimpan.  
6. Pengguna membuka galeri.  
7. Pengguna melakukan kurasi.  
8. Pengguna mengekspor foto berstatus `keep`.

---

# **17\. Development Roadmap**

| Phase | Fokus | Hasil |
| ----- | ----- | ----- |
| 1 | Infrastructure PoC | FastAPI, Redis, Celery, dan TiDB saling terhubung |
| 2 | Model Development | Model Face Detection dan Expression Classification |
| 3 | Model Integration | ONNX terintegrasi ke worker |
| 4 | Core Backend | Auth, project, upload, dan database |
| 5 | Frontend Development | Dashboard, upload, dan gallery |
| 6 | Queue Processing | Pemrosesan foto asynchronous |
| 7 | Curation and Export | Kurasi manual dan export ZIP |
| 8 | Testing and Deployment | Pengujian end-to-end dan deployment |

# **18\. MVP Scope**

Fitur yang wajib tersedia pada versi pertama:

* Registrasi dan login.  
* Pembuatan proyek.  
* Upload banyak foto.  
* Penyimpanan foto ke R2.  
* Queue processing.  
* Face Detection.  
* Expression Classification.  
* Penyimpanan hasil inference.  
* Galeri foto.  
* Filter berdasarkan ekspresi.  
* Status kurasi manual.  
* Export foto berstatus `keep`.

Fitur lanjutan seperti advanced analytics, collaborative review, dan batch reprocessing dapat dipertimbangkan setelah MVP selesai.

---

# **19\. Technical Constraints and Risks**

| Risiko | Dampak | Mitigasi |
| ----- | ----- | ----- |
| Domain gap FER2013 | Prediksi kurang akurat pada foto event | Pengujian dengan data eksternal yang relevan dan berizin |
| Resource CPU/RAM terbatas | Inference lambat | Benchmark model dan batasi concurrency |
| Ukuran model besar | Docker image membesar | Optimasi model dan artifact management |
| Redis usage | Biaya dan batas penggunaan | Monitor penggunaan broker dan frekuensi polling |
| TiDB compatibility | Query atau migration tidak sesuai | Uji ORM dan migration sejak awal |
| Worker deployment constraints | Worker tidak stabil atau tidak tersedia | Lakukan PoC Vercel Daemons sebelum membangun seluruh sistem |
| Model version mismatch | Hasil inference tidak konsisten | Pin versi artifact dan simpan versi model di database |
| Upload gagal | Foto tidak masuk antrean | Verifikasi objek sebelum enqueue |

---

# **20\. Definition of Done**

Proyek dapat dianggap memenuhi target MVP apabila:

* Frontend dan backend dapat berkomunikasi dengan baik.  
* Pengguna dapat membuat proyek dan mengunggah foto.  
* Foto tersimpan di Cloudflare R2.  
* Foto diproses secara asynchronous melalui Celery.  
* Worker dapat menjalankan Face Detection dan Expression Classification.  
* Model ONNX dimuat dari Docker image worker.  
* Versi model tercatat dalam hasil inference.  
* Hasil prediksi dapat ditampilkan di frontend.  
* Pengguna dapat melakukan kurasi manual.  
* Pengguna dapat mengunduh foto yang dipilih dalam ZIP.  
* Deployment berjalan sesuai keterbatasan layanan yang digunakan.

---

# **21\. Conclusion**

Smart Photo Curation Assistant menggunakan arsitektur modular yang memisahkan frontend, backend, background worker, dan Machine Learning artifacts.

Model dikembangkan secara terpisah dari aplikasi. Setelah model dievaluasi dan dipilih, model diekspor ke ONNX dan disimpan di repository khusus. Pada proses deployment, artifact dengan versi tertentu dimasukkan ke Docker image worker agar inference dapat dijalankan secara lokal oleh ONNX Runtime.

Pendekatan ini memungkinkan pengembangan model dan aplikasi dilakukan secara paralel, mempermudah penggantian model, serta menjaga konsistensi antara versi model yang digunakan dan hasil prediksi yang tersimpan.

