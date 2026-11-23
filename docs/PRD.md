# **Product Requirements Document (PRD)**

# **Smart Photo Curation Assistant**

**Versi:** 1.1  
**Status:** Final \- Revised  
**Jenis Produk:** Web Application  
**Kategori:** Computer Vision / AI-assisted Photo Curation

---

## **1\. Product Overview**

### **1.1 Deskripsi Produk**

Smart Photo Curation Assistant merupakan aplikasi berbasis web yang membantu fotografer melakukan proses awal seleksi foto (*photo culling*) menggunakan teknologi Computer Vision.

Aplikasi memanfaatkan Face Detection untuk menemukan wajah dalam foto dan Facial Expression Classification untuk mengklasifikasikan ekspresi wajah yang terlihat.

Hasil analisis AI ditampilkan sebagai informasi tambahan yang membantu fotografer meninjau kumpulan foto dalam jumlah besar. Fotografer tetap memiliki kendali penuh untuk menentukan foto yang ingin dipertahankan atau ditolak.

Aplikasi ini tidak ditujukan sebagai pengganti software editing foto seperti Adobe Lightroom atau Photoshop. Fokus utamanya adalah membantu proses peninjauan dan seleksi awal sebelum foto memasuki tahap editing.

### **1.2 Product Vision**

Menyediakan alat bantu kurasi foto berbasis AI yang membantu fotografer meninjau kumpulan foto secara lebih terstruktur melalui informasi deteksi wajah dan klasifikasi ekspresi.

### **1.3 Tujuan Produk**

1. Membantu fotografer mengidentifikasi ekspresi wajah dalam kumpulan foto secara otomatis.  
2. Menyediakan informasi ekspresi sebagai pertimbangan tambahan saat melakukan seleksi foto.  
3. Mengelola proses upload dan analisis banyak foto melalui sistem queue processing.  
4. Memudahkan fotografer mengelola hasil seleksi dan mengekspor foto terpilih.  
5. Mengevaluasi penerapan model Computer Vision pada alur kerja kurasi foto.

---

## **2\. Business Understanding**

### **2.1 Latar Belakang Permasalahan**

Fotografer event, wisuda, pernikahan, dan dokumentasi kegiatan dapat menghasilkan ratusan hingga ribuan foto dalam satu sesi pemotretan.

Sebelum memasuki tahap editing, fotografer perlu melakukan proses *photo culling*, yaitu meninjau dan memilih foto yang akan dipertahankan.

Dalam proses tersebut, fotografer dapat mempertimbangkan berbagai aspek, seperti:

* Ketajaman dan kualitas teknis foto.  
* Komposisi dan framing.  
* Posisi serta visibilitas subjek.  
* Ekspresi wajah.  
* Momen dan konteks pengambilan foto.

Peninjauan kumpulan foto dalam jumlah besar berpotensi membutuhkan waktu dan perhatian yang cukup banyak.

Salah satu informasi yang dapat membantu proses tersebut adalah klasifikasi ekspresi wajah. Dengan bantuan Computer Vision, sistem dapat mendeteksi wajah dan memberikan label ekspresi yang terlihat pada setiap wajah.

### **2.2 Problem Statement**

Bagaimana mengembangkan aplikasi berbasis web yang dapat membantu fotografer melakukan proses awal kurasi foto dengan menyediakan informasi deteksi wajah dan klasifikasi ekspresi secara otomatis, sehingga fotografer memiliki informasi tambahan ketika meninjau dan menentukan foto yang akan dipertahankan?

### **2.3 Business Objectives**

1. Mengembangkan sistem analisis foto berbasis Computer Vision.  
2. Mengurangi kebutuhan pemeriksaan ekspresi wajah secara manual satu per satu.  
3. Menyediakan antarmuka untuk mengelola kumpulan foto dan hasil analisis.  
4. Mengukur manfaat penggunaan AI terhadap proses kurasi foto.  
5. Menghasilkan aplikasi yang dapat diakses melalui web tanpa memerlukan instalasi software khusus.

### **2.4 Target Users**

**Primary Users:**

* Fotografer event.  
* Fotografer pernikahan.  
* Fotografer wisuda.  
* Fotografer dokumentasi.  
* Studio fotografi.

**Secondary Users:**

* Fotografer individu yang mengelola kumpulan foto dalam jumlah besar.  
* Pengelola tim dokumentasi.

### **2.5 Value Proposition**

Smart Photo Curation Assistant memberikan informasi ekspresi wajah secara otomatis untuk membantu fotografer melakukan peninjauan awal kumpulan foto.

Nilai utama produk bukan menggantikan keputusan fotografer, melainkan memberikan informasi tambahan yang dapat digunakan dalam proses seleksi.

### **2.6 Business Assumptions**

Beberapa asumsi yang perlu divalidasi:

1. Fotografer sering mengelola kumpulan foto dalam jumlah besar.  
2. Proses peninjauan foto merupakan salah satu tahapan yang memerlukan waktu.  
3. Informasi ekspresi wajah dapat membantu fotografer dalam menentukan foto yang akan dipertahankan.  
4. Fotografer bersedia menggunakan alat bantu AI selama keputusan akhir tetap berada di tangan mereka.

Asumsi tersebut belum dianggap sebagai fakta yang telah terbukti. Validasi dilakukan melalui wawancara, observasi, dan pengujian aplikasi bersama calon pengguna.

---

## **3\. Product Scope**

### **3.1 In Scope**

Fitur yang termasuk dalam pengembangan:

* Autentikasi pengguna.  
* Pengelolaan project atau sesi pemotretan.  
* Upload banyak foto.  
* Penyimpanan foto menggunakan object storage.  
* Pemrosesan foto menggunakan queue.  
* Face Detection.  
* Facial Expression Classification.  
* Penyimpanan hasil analisis.  
* Galeri foto.  
* Filter berdasarkan ekspresi wajah.  
* Pengelolaan status seleksi foto.  
* Export foto terpilih dalam format ZIP.  
* Dashboard ringkasan project dan pemrosesan.

### **3.2 Out of Scope**

Fitur yang tidak termasuk dalam ruang lingkup:

* Photo editing seperti exposure, color grading, dan retouching.  
* Penggantian background.  
* Face recognition atau identifikasi identitas seseorang.  
* Penilaian kualitas foto secara keseluruhan.  
* Penentuan otomatis foto terbaik.  
* Penghapusan foto secara otomatis berdasarkan prediksi AI.  
* Analisis emosi, kepribadian, atau kondisi psikologis seseorang.  
* Aplikasi mobile native.

---

## **4\. User Workflow**

### **4.1 Main Workflow**

1. Pengguna melakukan registrasi atau login.  
2. Pengguna membuat project atau sesi pemotretan.  
3. Pengguna memilih dan mengunggah banyak foto sekaligus menggunakan mekanisme batch presigned URL.  
4. Sistem menyimpan foto asli langsung ke Cloudflare R2.  
5. Sistem mengonfirmasi batch upload dan menyimpan metadata foto ke database.  
6. Sistem membuat processing job untuk setiap foto dan memasukkannya ke queue.  
7. Background worker mengambil job, membuat thumbnail WebP, dan menjalankan pipeline Computer Vision.  
8. Sistem menyimpan lokasi thumbnail WebP, hasil deteksi wajah, dan klasifikasi ekspresi.  
9. Pengguna membuka galeri (dengan tampilan grid thumbnail WebP yang ringan) untuk melihat hasil analisis.  
10. Pengguna melakukan filter dan meninjau foto.  
11. Pengguna menentukan status setiap foto.  
12. Pengguna mengekspor foto asli yang berstatus Keep dalam bentuk ZIP.

### **4.2 Photo Processing Workflow**

Setiap foto diproses secara independen melalui queue processing dalam satu siklus unduh di memori (RAM) worker.

Urutan pemrosesan:

1. Worker mengambil job dari Redis.  
2. Worker mengunduh foto asli satu kali dari Cloudflare R2 ke memori (RAM).  
3. Worker membuat thumbnail berformat WebP dari gambar di memori dan mengunggahnya ke Cloudflare R2 (`thumbnails/{photo_id}.webp`).  
4. Sistem melakukan preprocessing gambar dari memori yang sama.  
5. Face Detection mendeteksi satu atau beberapa wajah.  
6. Sistem menghasilkan bounding box setiap wajah.  
7. Setiap wajah dipotong berdasarkan bounding box di memori.  
8. Hasil crop diproses oleh Facial Expression Classification Model.  
9. Sistem menghasilkan label ekspresi dan confidence score.  
10. Lokasi thumbnail (`thumbnail_key`) dan hasil analisis disimpan ke database.  
11. Status pemrosesan foto diperbarui menjadi Completed.

Apabila foto tidak memiliki wajah yang terdeteksi, foto tetap disimpan dan status pemrosesan tetap dapat diselesaikan dengan hasil nol wajah.

Apabila terjadi kegagalan, sistem menyimpan status Failed dan menyediakan mekanisme retry.

### **4.3 Important Processing Rules**

* Foto asli tidak diubah oleh proses inference.  
* Model tidak dijalankan ulang setiap kali galeri dibuka.  
* Hasil prediksi disimpan di database.  
* Reprocessing hanya dilakukan ketika pengguna meminta pemrosesan ulang atau model mengalami pembaruan.  
* Kegagalan satu foto tidak boleh menghentikan seluruh proses dalam satu project.  
* AI tidak boleh mengubah status Keep atau Reject secara otomatis.

---

## **5\. Functional Requirements**

### **FR-01 Authentication**

Sistem harus menyediakan:

* Registrasi pengguna.  
* Login dan logout.  
* Pengelolaan sesi autentikasi.  
* Pembatasan akses terhadap project dan foto milik pengguna.

### **FR-02 Project Management**

Pengguna dapat:

* Membuat project.  
* Melihat daftar project.  
* Mengubah nama project.  
* Menghapus project.  
* Melihat ringkasan jumlah foto dan status pemrosesan.

### **FR-03 Photo Upload**

Sistem harus mendukung:

* Multiple photo upload dengan permintaan presigned URL dan konfirmasi secara batch.  
* Validasi format file.  
* Validasi ukuran file.  
* Upload progress.  
* Penyimpanan foto asli langsung ke Cloudflare R2.  
* Pencatatan metadata foto.

Format awal yang didukung:

* JPG / JPEG  
* PNG  
* WebP

### **FR-04 Queue Processing**

Sistem harus:

* Membuat job untuk setiap foto yang telah dikonfirmasi.  
* Memasukkan job ke Redis melalui Celery.  
* Memproses foto menggunakan background worker (pembuatan thumbnail WebP, Face Detection, dan Facial Expression Classification dalam satu proses).  
* Menyediakan status queued, processing, completed, dan failed.  
* Mendukung retry untuk pekerjaan yang gagal.  
* Menyimpan lokasi thumbnail WebP dan hasil pemrosesan.

### **FR-05 Face Detection**

Sistem harus dapat:

* Mendeteksi wajah pada foto.  
* Menghasilkan bounding box setiap wajah.  
* Mendukung lebih dari satu wajah dalam satu foto.  
* Menghitung jumlah wajah yang terdeteksi.  
* Menyimpan hasil deteksi ke database.

### **FR-06 Facial Expression Classification**

Sistem harus dapat mengklasifikasikan ekspresi wajah ke dalam tujuh kategori:

1. Angry  
2. Disgust  
3. Fear  
4. Happy  
5. Sad  
6. Surprise  
7. Neutral

Sistem menyimpan:

* Label prediksi.  
* Confidence score.  
* Relasi terhadap wajah dan foto.  
* Versi model yang digunakan.

### **FR-07 Photo Gallery**

Pengguna dapat:

* Melihat foto dalam bentuk grid menggunakan thumbnail WebP agar pemuatan halaman cepat.  
* Melihat detail foto dalam resolusi asli.  
* Melihat bounding box wajah.  
* Melihat label ekspresi.  
* Melihat confidence score.  
* Melihat jumlah wajah.  
* Melihat status pemrosesan.

### **FR-08 Photo Filtering**

Pengguna dapat melakukan filter berdasarkan:

* Label ekspresi.  
* Status seleksi.  
* Status pemrosesan.  
* Project.

Filter ekspresi bekerja menggunakan hasil prediksi yang sudah tersimpan di database, bukan menjalankan ulang model.

### **FR-09 Photo Curation**

Setiap foto memiliki status seleksi:

| Status | Keterangan |
| ----- | ----- |
| Pending | Belum ditinjau |
| Keep | Dipertahankan |
| Reject | Ditolak |

Pengguna dapat mengubah status seleksi kapan saja.

### **FR-10 Export**

Sistem menyediakan:

* Export foto dengan status Keep.  
* Pembuatan file ZIP.  
* Background processing untuk proses export dalam jumlah besar.  
* Informasi status export.  
* Link unduhan yang aman dan memiliki masa berlaku.

File yang diekspor adalah foto asli, bukan hasil crop wajah.

---

## **6\. Machine Learning Requirements**

### **6.1 Machine Learning Pipeline**

Proyek menggunakan dua tugas Computer Vision yang berbeda.

**A. Face Detection**

Bertugas menemukan lokasi wajah pada foto dan menghasilkan bounding box.

**B. Facial Expression Classification**

Bertugas mengklasifikasikan ekspresi wajah berdasarkan hasil crop dari Face Detection.

Kedua komponen tersebut diintegrasikan menjadi satu pipeline inference.

### **6.2 Dataset**

Dataset utama untuk eksperimen klasifikasi ekspresi:

**FER2013**

Karakteristik dataset:

* Sekitar 35.887 gambar wajah.  
* Resolusi 48 × 48 piksel.  
* Grayscale.  
* Terdiri dari tujuh kelas ekspresi.  
* Memiliki distribusi kelas yang tidak seimbang.

FER2013 digunakan untuk melatih dan mengevaluasi model klasifikasi ekspresi.

**Catatan:** FER2013 merupakan dataset wajah yang telah dipotong, bukan dataset Face Detection dengan anotasi bounding box.

Karena itu, FER2013 tidak dapat digunakan sendirian untuk melatih YOLO Face sebagai pendeteksi wajah.

### **6.3 Model Experiments**

#### **Experiment A: Face Detection Comparison**

Model yang dibandingkan:

1. YOLO Face.  
2. RetinaFace.  
3. MediaPipe Face Detection.

Model dapat menggunakan pretrained weights yang sesuai untuk tugas deteksi wajah.

Eksperimen dilakukan dengan menggunakan dataset atau kumpulan foto pengujian yang memiliki anotasi bounding box wajah.

FER2013 tidak digunakan sebagai satu-satunya dataset evaluasi Face Detection.

Metrik evaluasi:

* Precision.  
* Recall.  
* mAP@50.  
* mAP@50:95 jika sesuai dengan implementasi detector.  
* Inference time.  
* Model size.

#### **Experiment B: Facial Expression Classification**

Model yang dibandingkan:

1. HOG \+ SVM.  
2. MLP.  
3. Custom CNN.  
4. MobileNetV2.

Eksperimen dilakukan menggunakan FER2013 dengan pembagian data training, validation, dan testing yang konsisten.

Metrik evaluasi:

* Accuracy.  
* Precision.  
* Recall.  
* Macro F1-score.  
* Confusion Matrix.  
* Inference time.  
* Model size.

Macro F1-score menjadi salah satu metrik utama karena distribusi kelas pada FER2013 tidak seimbang.

### **6.4 Model Selection**

Model terbaik tidak hanya ditentukan oleh accuracy.

Pemilihan model mempertimbangkan:

* Kinerja klasifikasi.  
* Kinerja pada setiap kelas.  
* Kecepatan inference.  
* Ukuran model.  
* Kebutuhan memori.  
* Kemudahan deployment pada CPU.

### **6.5 Training and Deployment Strategy**

Training model dilakukan secara terpisah dari aplikasi production.

**Training environment:**

* Laptop lokal.  
* Google Colab jika resource lokal tidak mencukupi.  
* Kaggle Notebook sebagai alternatif eksperimen.

Tahapan:

1. Data preprocessing.  
2. Data splitting.  
3. Model training.  
4. Hyperparameter tuning.  
5. Model evaluation.  
6. Model selection.  
7. Model export.

Model final yang sudah dipilih kemudian disimpan sebagai model artifact.

Format deployment dapat berupa ONNX atau format lain yang sesuai dengan model terpilih.

**Inference environment:**

* Model final dimasukkan ke dalam container worker.  
* Worker berjalan di Vercel Daemons.  
* Inference menggunakan CPU.  
* Tidak ada proses training model di Vercel.

Setiap model artifact harus memiliki metadata:

* Nama model.  
* Versi model.  
* Arsitektur.  
* Label mapping.  
* Preprocessing configuration.  
* Metrik evaluasi.  
* Tanggal training.

### **6.6 Domain Gap Considerations**

FER2013 memiliki karakteristik gambar yang berbeda dari foto event sebenarnya.

Perbedaan dapat meliputi:

* Resolusi.  
* Pencahayaan.  
* Sudut wajah.  
* Jarak kamera.  
* Jumlah wajah.  
* Kondisi lingkungan.  
* Occlusion.

Oleh karena itu, model perlu diuji menggunakan kumpulan foto representatif dari kondisi penggunaan sebenarnya dengan izin yang sesuai.

Hasil FER2013 tidak boleh langsung dianggap mencerminkan performa model pada foto event.

### **6.7 Ethical and Model Limitations**

Model hanya mengklasifikasikan ekspresi wajah yang terlihat.

Label seperti Happy, Sad, atau Angry tidak boleh ditafsirkan sebagai kondisi emosional, kepuasan, kepribadian, atau keadaan psikologis seseorang.

Prediksi AI merupakan informasi tambahan, bukan keputusan final dalam proses seleksi foto.

---

## **7\. System Architecture**

### **7.1 Architecture Overview**

Aplikasi menggunakan arsitektur frontend dan backend terpisah dengan background processing.

Target deployment menggunakan layanan cloud tanpa mengelola VPS sendiri.

Komponen utama:

| Komponen | Teknologi | Fungsi |
| ----- | ----- | ----- |
| Frontend | Next.js, TypeScript | User interface |
| Styling | Tailwind CSS | Interface styling |
| Backend | FastAPI | REST API dan business logic |
| Task Queue | Celery | Background task management |
| Message Broker | Redis | Queue communication |
| Database | TiDB Cloud | PostgreSQL-compatible database |
| Object Storage | Cloudflare R2 | Penyimpanan foto |
| Container | Docker | Packaging aplikasi |
| Frontend Hosting | Vercel | Hosting frontend |
| API Hosting | Vercel Functions | Backend container |
| Worker Hosting | Vercel Daemons | Celery worker |

### **7.2 Deployment Architecture**

**Vercel**

Digunakan untuk:

* Next.js frontend.  
* FastAPI melalui Vercel Functions (dikonfigurasi lewat `pyproject.toml` di root repository backend tanpa dependensi ML berat agar ukuran bundle kecil).  
* Celery Worker melalui Vercel Daemons (dikonfigurasi lewat properti `daemons` di `vercel.json` dengan build context mandiri pada folder `apps/worker/Dockerfile`).

**Upstash Redis**

Digunakan sebagai message broker Celery.

**TiDB Cloud**

Digunakan untuk menyimpan data aplikasi dengan PostgreSQL-compatible interface.

**Cloudflare R2**

Digunakan untuk menyimpan foto asli, thumbnail WebP, dan file ZIP hasil ekspor.

**Docker**

Digunakan untuk mengemas Celery Worker pada Vercel Daemons serta menjalankan keseluruhan backend (`api`, `worker`, dan `redis`) pada local development melalui Docker Compose.

Tidak diperlukan VPS khusus dalam rancangan deployment ini.

### **7.3 Deployment Constraints**

Arsitektur deployment masih perlu divalidasi melalui pengujian teknis.

Hal-hal yang harus diperhatikan:

* Vercel Daemons masih berstatus beta dan menggunakan sistem kuota *Active CPU* (5 jam/bulan pada Hobby) serta *Provisioned Memory* (420 GB-jam/bulan pada Hobby).  
* Concurrency dan penggunaan RAM worker perlu dibatasi (target 512 MB sampai 1 GB dengan `--concurrency=1`), serta jumlah instance daemon dapat di-scale ke `0` saat tidak digunakan agar kuota memori tidak cepat habis.  
* Properti `root` pada konfigurasi Vercel Daemons (`apps/worker/`) menjadi Docker build context, sehingga kode dan dependensi worker di dalam `apps/worker/` harus bersifat mandiri (*self-contained*).  
* Worker harus mampu menjalankan model menggunakan CPU.  
* Ukuran container image perlu dikontrol.  
* Koneksi Redis harus kompatibel dengan kebutuhan Celery.  
* Kompatibilitas TiDB dengan SQLAlchemy, driver PostgreSQL, dan Alembic perlu diuji.  
* Background processing harus mampu menangani retry dan kegagalan worker.  
* Foto tidak boleh bergantung pada filesystem sementara container.

Jika terdapat batasan layanan yang menghambat deployment, komponen terkait perlu dievaluasi tanpa mengubah alur bisnis dan kontrak API utama.

---

## **8\. Upload Architecture**

### **8.1 Direct Upload with Presigned URL**

Upload menggunakan pendekatan direct-to-object-storage secara batch untuk meminimalkan jumlah HTTP request saat mengunggah ratusan foto.

Alur:

1. Frontend mengirimkan daftar metadata file (nama file, tipe MIME, ukuran) dalam satu batch request ke FastAPI untuk meminta presigned URL.  
2. FastAPI memvalidasi permintaan, mencatat metadata awal foto dengan status `uploading`, dan mengembalikan daftar presigned PUT URL untuk Cloudflare R2.  
3. Frontend menerima daftar URL dan mengunggah foto-foto asli langsung ke R2 secara paralel/bertahap.  
4. Frontend mengirim konfirmasi batch upload ke backend untuk foto-foto yang telah selesai diunggah.  
5. Backend memverifikasi keberadaan file di R2, memperbarui status foto menjadi `queued`, dan membuat Celery job untuk setiap foto.

Keuntungan:

* File tidak perlu melewati backend.  
* Mengurangi penggunaan bandwidth API.  
* Lebih sesuai untuk multiple photo upload.  
* Memisahkan proses upload dari proses inference.

Validasi tetap dilakukan pada backend, termasuk pemeriksaan metadata file, ukuran, tipe file, dan kepemilikan object.

---

## **9\. Queue Processing Architecture**

### **9.1 Queue Mechanism**

Sistem menggunakan Celery dengan Redis sebagai message broker.

Setiap foto menghasilkan satu processing job.

Worker mengambil job secara asynchronous sehingga pengguna tidak perlu menunggu proses inference selesai dalam satu HTTP request.

### **9.2 Job Status**

| Status | Deskripsi |
| ----- | ----- |
| Queued | Menunggu diproses |
| Processing | Sedang diproses |
| Completed | Berhasil diproses |
| Failed | Gagal diproses |

### **9.3 Retry and Reliability**

Sistem perlu mendukung:

* Retry untuk kegagalan sementara.  
* Batas maksimal retry.  
* Pencatatan error.  
* Pencegahan pemrosesan ganda.  
* Pemulihan status job yang terhenti.  
* Idempotent task processing.

Worker dapat menggunakan mini-batch inference untuk meningkatkan efisiensi pemrosesan, tetapi setiap foto tetap memiliki status dan hasil yang dapat dilacak secara individual.

### **9.4 Processing Status Communication**

Frontend menggunakan polling REST API untuk memeriksa perkembangan pemrosesan.

WebSocket atau Server-Sent Events belum menjadi kebutuhan MVP.

---

## **10\. Database Design**

### **10.1 Main Entities**

Entitas utama:

**Users**

Menyimpan informasi akun pengguna.

**Projects**

Menyimpan project atau sesi pemotretan.

**Photos**

Menyimpan metadata foto dan object key pada Cloudflare R2.

**Faces**

Menyimpan informasi wajah yang ditemukan dalam foto, termasuk bounding box.

**Predictions**

Menyimpan hasil klasifikasi ekspresi, confidence score, dan versi model.

**Processing Jobs**

Menyimpan status pekerjaan pemrosesan foto.

**Export Jobs**

Menyimpan status pekerjaan export ZIP.

### **10.2 Entity Relationships**

* Satu User dapat memiliki banyak Project.  
* Satu Project dapat memiliki banyak Photo.  
* Satu Photo dapat memiliki banyak Face.  
* Satu Face dapat memiliki satu atau lebih Prediction berdasarkan riwayat pemrosesan.  
* Satu Photo memiliki riwayat Processing Job.  
* Satu Project dapat memiliki banyak Export Job.

### **10.3 Photo Data**

Data foto minimal meliputi:

* ID.  
* Project ID.  
* Original filename.  
* Object key (foto asli).  
* Thumbnail key (thumbnail WebP).  
* MIME type.  
* File size.  
* Image width.  
* Image height.  
* Processing status.  
* Curation status.  
* Upload timestamp.

### **10.4 Face Data**

Data wajah minimal meliputi:

* ID.  
* Photo ID.  
* Bounding box coordinates.  
* Detection confidence.  
* Detector model version.

### **10.5 Prediction Data**

Data prediksi minimal meliputi:

* ID.  
* Face ID.  
* Predicted expression.  
* Confidence score.  
* Class probabilities jika diperlukan.  
* Classifier model version.  
* Created timestamp.

---

## **11\. API Requirements**

API menggunakan REST architecture dengan prefix `/api/v1`.

Endpoint utama:

| Method | Endpoint | Fungsi |
| ----- | ----- | ----- |
| POST | `/api/v1/auth/register` | Registrasi |
| POST | `/api/v1/auth/login` | Login |
| GET | `/api/v1/auth/me` | Informasi akun pengguna aktif |
| GET | `/api/v1/projects` | Daftar project |
| POST | `/api/v1/projects` | Membuat project |
| GET | `/api/v1/projects/{id}` | Detail project |
| PATCH | `/api/v1/projects/{id}` | Memperbarui project |
| DELETE | `/api/v1/projects/{id}` | Menghapus project |
| POST | `/api/v1/projects/{id}/photos/upload-urls` | Meminta batch presigned upload URL |
| POST | `/api/v1/projects/{id}/photos/confirm-uploads` | Konfirmasi batch upload foto |
| GET | `/api/v1/photos` | Daftar foto lintas project (dengan filter opsional `project_id`, ekspresi, status) |
| GET | `/api/v1/projects/{id}/photos` | Daftar foto pada satu project |
| GET | `/api/v1/photos/{id}` | Detail foto |
| GET | `/api/v1/photos/{id}/processing` | Status pemrosesan |
| PATCH | `/api/v1/photos/{id}/curation` | Memperbarui status seleksi |
| POST | `/api/v1/photos/{id}/reprocess` | Meminta pemrosesan ulang |
| GET | `/api/v1/exports` | Daftar riwayat export job (dengan filter opsional `project_id`) |
| POST | `/api/v1/projects/{id}/exports` | Membuat export job |
| GET | `/api/v1/exports/{id}` | Status export |
| GET | `/api/v1/exports/{id}/download` | Mengambil link unduhan |

API harus menerapkan validasi request, autentikasi, otorisasi, dan response format yang konsisten.

---

## **12\. Frontend Requirements**

### **12.1 Navigation Architecture & Screen Flow**

Aplikasi menggunakan dua kelompok layout utama:

1. **Auth Layout (Public):** Digunakan untuk halaman `/login` dan `/register` tanpa sidebar.
2. **App Shell (Authenticated):** Menggunakan **Sidebar permanen** dengan 5 menu navigasi utama top-level (**Dashboard**, **Projects**, **Gallery**, **Exports**, **Settings**) serta **Topbar** yang menampilkan *breadcrumb* untuk halaman turunan dan informasi ringkas akun.

**Aturan Navigasi & Redirect:**

* Akses ke `/` otomatis mengarahkan pengguna terautentikasi ke `/dashboard`, dan pengguna yang belum login ke `/login`.
* Semua halaman di dalam App Shell dilindungi *auth guard*; akses tanpa sesi valid diarahkan ke `/login`.
* Pengguna yang sudah login tidak dapat membuka `/login` atau `/register` dan akan diarahkan ke `/dashboard`.
* Aksi *Logout* dari halaman **Settings** (atau menu akun di sidebar) menghapus sesi autentikasi dan mengarahkan ke `/login`.
* Perpindahan dari **Project Detail** atau setelah **Upload** menuju **Gallery** atau **Exports** membawa konteks project melalui query parameter (`?projectId={id}`) sehingga filter project otomatis terpilih.

```mermaid
flowchart TD
    ROOT["/ (Entry)"] -->|Belum login| LOGIN["/login"]
    ROOT -->|Sudah login| DASH["/dashboard"]
    LOGIN <--> REG["/register"]
    LOGIN -->|Sukses| DASH
    REG -->|Sukses| DASH

    subgraph SIDEBAR["Sidebar Navigasi Utama (Top-Level)"]
        DASH["/dashboard - Dashboard"]
        PROJ["/projects - Projects"]
        GAL["/gallery - Gallery"]
        EXP["/exports - Exports"]
        SET["/settings - Settings"]
    end

    PROJ --> PROJ_DETAIL["/projects/[id] - Project Detail"]
    DASH -->|Klik project terbaru| PROJ_DETAIL
    PROJ_DETAIL -->|Upload foto| UPLOAD["/projects/[id]/upload - Upload Photos"]
    UPLOAD -->|Setelah konfirmasi batch| GAL
    PROJ_DETAIL -->|Lihat galeri (?projectId)| GAL
    PROJ_DETAIL -->|Buat/lihat export (?projectId)| EXP
    GAL -->|Klik foto| PHOTO_DETAIL["/gallery/[photoId] - Photo Detail"]
    PHOTO_DETAIL -->|Kembali| GAL
    SET -->|Logout| LOGIN
```

### **12.2 Main Pages**

| Halaman | Route | Akses | Fungsi |
| ----- | ----- | ----- | ----- |
| **Login** | `/login` | Public | Autentikasi pengguna dengan email dan password. |
| **Register** | `/register` | Public | Pendaftaran akun pengguna baru. |
| **Dashboard** | `/dashboard` | Auth | Menampilkan ringkasan project, jumlah foto, progres pemrosesan, dan akses cepat ke project terbaru. |
| **Projects** | `/projects` | Auth | Menampilkan dan mengelola daftar project (buat, ubah nama/deskripsi, hapus). |
| **Project Detail** | `/projects/[id]` | Auth | Menampilkan ringkasan satu project (jumlah foto per status pemrosesan & seleksi) serta tombol aksi ke Upload, Gallery, dan Exports. |
| **Upload Photos** | `/projects/[id]/upload` | Auth | Menyediakan multiple photo upload ke project terkait dengan validasi file dan progress indicator. |
| **Photo Gallery** | `/gallery` | Auth | Menampilkan grid foto lintas project atau per project (`?projectId=`), hasil analisis AI, filter, dan aksi cepat status seleksi. |
| **Photo Detail** | `/gallery/[photoId]` | Auth | Menampilkan foto resolusi asli, overlay bounding box wajah, detail prediksi setiap wajah, kontrol kurasi, tombol reprocess, dan navigasi Prev/Next. |
| **Exports** | `/exports` | Auth | Menampilkan daftar riwayat export job (dapat difilter per project), tombol pembuatan export ZIP baru, status pemrosesan, dan unduhan ZIP. |
| **Settings** | `/settings` | Auth | Menampilkan informasi dasar akun aktif dan tombol Logout (pengaturan lanjutan seperti ubah password dijadwalkan pasca-MVP). |

### **12.3 Gallery Features**

Galeri harus menyediakan:

* Grid layout dengan thumbnail WebP untuk pemuatan cepat.  
* Pagination atau infinite scrolling.  
* Filter project (sinkron dengan query `?projectId=`).  
* Filter ekspresi.  
* Filter status seleksi.  
* Filter status pemrosesan.  
* Filter keberadaan wajah (foto dengan wajah atau tanpa wajah).  
* Tampilan bounding box.  
* Informasi jumlah wajah.  
* Label prediksi dan confidence score.

Frontend hanya menampilkan hasil yang telah disimpan backend. Frontend tidak menjalankan model ML.

---

## **13\. Non-Functional Requirements**

### **13.1 Performance**

* Upload foto harus mendukung multiple files.  
* Upload dilakukan langsung ke object storage.  
* API tidak boleh menunggu proses inference selesai.  
* Galeri menggunakan pagination atau mekanisme pemuatan bertahap.  
* Worker harus memproses foto secara asynchronous.  
* Model inference harus diuji dari sisi latency dan throughput.

### **13.2 Scalability**

* Setiap foto diproses secara independen.  
* Jumlah worker dapat dikonfigurasi sesuai resource deployment.  
* Sistem mendukung penambahan worker jika platform memungkinkan.  
* Object storage digunakan untuk menghindari penyimpanan file besar dalam database.

### **13.3 Reliability**

* Kegagalan satu job tidak menghentikan seluruh queue.  
* Job mendukung retry.  
* Hasil pemrosesan tersimpan secara persisten.  
* Status job harus dapat dilacak.  
* Operasi task harus idempotent.

### **13.4 Security**

* Autentikasi pengguna.  
* Otorisasi berdasarkan kepemilikan project.  
* Validasi file upload.  
* Presigned URL dengan masa berlaku.  
* Pembatasan akses object storage.  
* Environment variables untuk secret.  
* HTTPS untuk komunikasi API.  
* Penghapusan file mengikuti kebijakan penghapusan project.

### **13.5 Privacy**

Foto pengguna merupakan data yang harus dilindungi.

Sistem tidak melakukan identifikasi identitas wajah dan tidak menggunakan hasil ekspresi untuk menyimpulkan kondisi psikologis seseorang.

Penggunaan dataset atau foto eksternal untuk evaluasi harus memperhatikan izin dan ketentuan privasi yang berlaku.

---

## **14\. Risks and Mitigation**

| Risiko | Mitigasi |
| ----- | ----- |
| Domain gap FER2013 dengan foto event | Pengujian menggunakan foto representatif |
| Ketidakseimbangan kelas | Macro F1, class weighting, dan augmentation |
| Deteksi wajah kurang akurat | Membandingkan beberapa face detector |
| Inference CPU lambat | Optimasi model dan ONNX Runtime |
| Worker kehabisan RAM | Membatasi concurrency dan ukuran batch |
| Vercel Daemons memiliki batas resource | Benchmark sebelum deployment final |
| Redis tidak kompatibel dengan kebutuhan Celery | Menguji koneksi TCP dan perintah broker |
| TiDB memiliki perbedaan dari PostgreSQL | Menguji migration dan query |
| Upload foto gagal | Validasi dan retry upload |
| Job gagal atau terhenti | Retry, idempotency, dan monitoring |
| Prediksi tidak sesuai kondisi nyata | Menampilkan confidence dan mempertahankan keputusan manual |

---

## **15\. Evaluation and Success Metrics**

### **15.1 Machine Learning Evaluation**

Evaluasi model dilakukan terpisah untuk Face Detection dan Facial Expression Classification.

**Face Detection:**

* Precision.  
* Recall.  
* mAP.  
* Inference time.  
* Model size.

**Expression Classification:**

* Accuracy.  
* Precision.  
* Recall.  
* Macro F1-score.  
* Confusion Matrix.  
* Inference time.  
* Model size.

### **15.2 Application Evaluation**

Aplikasi dievaluasi melalui:

1. Functional testing.  
2. Integration testing.  
3. Performance testing.  
4. Usability testing.  
5. User acceptance testing.

### **15.3 Business Evaluation**

Manfaat aplikasi diuji dengan membandingkan proses seleksi foto secara manual dan proses seleksi dengan bantuan informasi AI.

Parameter pengujian:

* Waktu seleksi.  
* Jumlah foto yang ditinjau.  
* Jumlah foto yang dipertahankan.  
* Kegunaan informasi ekspresi.  
* Kemudahan penggunaan aplikasi.  
* Tingkat kepercayaan pengguna terhadap hasil prediksi.

Pengujian dilakukan dengan kumpulan foto dan kondisi yang sebanding.

Keberhasilan tidak hanya diukur dari performa model, tetapi juga dari apakah informasi yang diberikan benar-benar membantu fotografer dalam proses kurasi.

---

## **16\. Development Roadmap**

### **Phase 1 \- Business Understanding and Requirements**

* Menetapkan permasalahan.  
* Menentukan target pengguna.  
* Menentukan ruang lingkup aplikasi.  
* Melakukan validasi kebutuhan pengguna.

### **Phase 2 \- Data Understanding and Model Experiments**

* Memahami dataset FER2013.  
* Data exploration.  
* Preprocessing.  
* Training model klasifikasi.  
* Membandingkan model.  
* Mengevaluasi Face Detection.  
* Menentukan model terbaik.  
* Menyiapkan model artifact.

### **Phase 3 \- System Design**

* Merancang database.  
* Merancang API contract.  
* Merancang arsitektur frontend dan backend.  
* Menyiapkan Docker development environment.  
* Merancang queue processing.

### **Phase 4 \- Backend Development**

* Authentication.  
* Project management.  
* Photo upload.  
* Cloudflare R2 integration.  
* Celery dan Redis integration.  
* ML inference integration.  
* Prediction storage.  
* Export processing.

### **Phase 5 \- Frontend Development**

* Dashboard.  
* Project management.  
* Upload interface.  
* Photo gallery.  
* Filtering.  
* Photo curation.  
* Export interface.

### **Phase 6 \- Integration and Deployment**

* Integrasi frontend dan backend.  
* Integrasi database dan object storage.  
* Deploy frontend ke Vercel.  
* Deploy FastAPI container.  
* Deploy Celery Worker melalui Vercel Daemons.  
* Integrasi Redis.  
* Pengujian resource CPU dan RAM.  
* Pengujian keseluruhan alur aplikasi.

### **Phase 7 \- Testing and Evaluation**

* Functional testing.  
* Performance testing.  
* Usability testing.  
* User evaluation.  
* Analisis hasil.  
* Dokumentasi dan laporan proyek.

---

## **17\. Final Technology Stack**

| Layer | Technology |
| ----- | ----- |
| Frontend Framework | Next.js |
| Programming Language | TypeScript |
| Styling | Tailwind CSS |
| Backend Framework | FastAPI |
| Backend Language | Python |
| Machine Learning | PyTorch, Scikit-learn |
| Face Detection | YOLO Face / RetinaFace / MediaPipe |
| Expression Classification | HOG \+ SVM / MLP / Custom CNN / MobileNetV2 |
| Model Runtime | ONNX Runtime jika sesuai |
| Task Queue | Celery |
| Message Broker | Redis |
| Database | TiDB Cloud PostgreSQL-compatible |
| Object Storage | Cloudflare R2 |
| Containerization | Docker |
| Frontend Hosting | Vercel |
| Backend Hosting | Vercel Functions |
| Worker Hosting | Vercel Daemons |
| Development Environment | Docker Compose |

---

## **18\. Final Product Decisions**

Keputusan utama yang menjadi dasar implementasi:

1. Produk dikembangkan sebagai web application.  
2. Fokus produk adalah AI-assisted photo culling.  
3. Model AI memberikan informasi tambahan, bukan keputusan seleksi otomatis.  
4. Face Detection dan Expression Classification merupakan dua eksperimen terpisah.  
5. Queue processing menggunakan Celery dan Redis.  
6. Foto asli disimpan di Cloudflare R2.  
7. Upload menggunakan presigned URL dan direct upload ke R2.  
8. Metadata dan hasil prediksi disimpan di TiDB Cloud.  
9. Frontend menggunakan Next.js dan di-host di Vercel.  
10. Backend menggunakan FastAPI.  
11. Celery Worker direncanakan berjalan melalui Vercel Daemons.  
12. Training dan evaluasi model dilakukan secara lokal, Google Colab, atau Kaggle.  
13. Hanya model final hasil eksperimen yang di-deploy untuk inference.  
14. Inference production menggunakan CPU.  
15. Deployment dirancang tanpa VPS.  
16. Docker digunakan untuk menjaga konsistensi environment development dan deployment.  
17. Status pemrosesan ditampilkan melalui polling API.  
18. Hasil export berupa foto asli yang berstatus Keep.

**Catatan final deployment:** Vercel Daemons, TiDB PostgreSQL compatibility, dan Redis broker compatibility harus melewati pengujian teknis sebelum aplikasi dinyatakan siap production. Ketersediaan free tier, kuota, dan batas resource mengikuti ketentuan provider yang berlaku pada saat deployment.

---

**End of PRD \- Version 1.1**

