# CLEAR-O — Complete System Architecture & Business Process Analysis

> **CLEAR-O** = **C**CTV-based **L**aw **E**nforcement and **A**utomated **R**ecognition — **O**ffense Detection  
> An **E-TLE (Electronic Traffic Law Enforcement)** system built for **Universitas Presiden**

---

## 1. What is CLEAR-O?

CLEAR-O is an **AI-powered traffic violation monitoring system** that uses CCTV footage and computer vision to **automatically detect illegal parking**, read license plates, and manage traffic violations through a web dashboard. It's designed for Indonesian government agencies (Dishub/Polri) to enforce traffic laws electronically.

> [!IMPORTANT]
> The system has **two layers**: a **PHP web application** (the dashboard) and **Python AI scripts** (the detection engine). They communicate through the MySQL database and file system.

---

## 2. High-Level Architecture

```mermaid
graph TB
    subgraph "🎥 Input Sources"
        CCTV["CCTV Camera Footage"]
        Upload["Manual Video Upload"]
    end

    subgraph "🤖 AI Detection Layer (Python)"
        D1["detect.py<br/>Roboflow Cloud API"]
        D2["cascade_detect.py<br/>YOLOv8 + EasyOCR (Offline)"]
    end

    subgraph "🗄️ Database (MySQL)"
        DB["clear_o Database"]
        T1["users"]
        T2["pelanggaran"]
        T3["cctv"]
        T4["zona_larangan"]
        T5["settings"]
        DB --> T1 & T2 & T3 & T4 & T5
    end

    subgraph "🌐 Web Application (PHP/XAMPP)"
        Login["login.php"]
        PD["Petugas Dashboard"]
        WD["Warga Dashboard"]
        API["AJAX Upload Handler"]
    end

    CCTV --> D1 & D2
    Upload --> API
    API -->|"shell_exec()"| D2
    D1 -->|"INSERT violations"| DB
    D2 -->|"INSERT violations"| DB
    DB --> PD & WD
    Login --> PD & WD
```

---

## 3. Project Structure — File Tree

```
CLEAR-O-roboflow/
│
├── 📄 index.php                  # Router: redirects to petugas/ or warga/ based on role
├── 📄 login.php                  # Authentication page (role-based: petugas/warga)
├── 📄 logout.php                 # Session destroy + redirect
├── 📄 db.php                     # PDO MySQL connection (clear_o database)
├── 📄 detect.py                  # AI Script #1: Roboflow Cloud API detection
├── 📄 clear_o (1).sql            # Database schema + seed data
│
├── 📂 ai/                        # AI Detection Pipeline (Offline)
│   ├── 📄 cascade_detect.py      # AI Script #2: YOLOv8 + EasyOCR (offline mode)
│   ├── 📄 yolov8n.pt             # YOLOv8 nano pretrained weights (~6MB)
│   ├── 📂 snapshots/             # AI-captured violation screenshots
│   ├── 📂 videos/                # Uploaded video clips for processing
│   └── 📂 ai/                    # (nested, possibly unused)
│
├── 📂 assets/                    # Frontend assets
│   ├── 📄 style.css              # Global CSS stylesheet (22KB)
│   ├── 📄 darkmode.js            # Dark mode toggle with localStorage
│   └── 🖼️ logo.png               # CLEAR-O branding logo
│
├── 📂 includes/                  # Shared PHP components
│   ├── 📄 auth.php               # Auth middleware (requireLogin/requirePetugas/requireWarga)
│   └── 📄 chat-widget.php        # AI Chat assistant widget (keyword-based responses)
│
├── 📂 petugas/                   # Officer (Petugas) portal — 10 files
│   ├── 📄 sidebar.php            # Navigation sidebar
│   ├── 📄 dashboard.php          # Main dashboard + AI upload + stats + fake CCTV
│   ├── 📄 pelanggaran.php        # Violations list with search/filter
│   ├── 📄 detail-pelanggaran.php # Single violation detail + status management
│   ├── 📄 tambah-pelanggaran.php # Manual violation entry form
│   ├── 📄 cctv-live.php          # CCTV camera grid + expand modal
│   ├── 📄 peta.php               # Leaflet.js map of CCTV locations
│   ├── 📄 laporan.php            # Reports with charts + PDF/Excel export
│   ├── 📄 export-excel.php       # Excel download endpoint
│   └── 📄 pengaturan.php         # System settings (CCTV, users, zones, fines)
│
├── 📂 warga/                     # Citizen (Warga) portal — 4 files
│   ├── 📄 sidebar.php            # Simplified navigation
│   ├── 📄 dashboard.php          # Personal violation summary + alerts
│   ├── 📄 laporan.php            # Personal violation history + pay fine modal
│   └── 📄 pengaturan.php         # Profile settings (name, phone, KTP, plate, password)
│
└── 📂 uploads/                   # Evidence photos storage
    └── 🖼️ pelanggaran_*.jpg/png  # Captured violation images
```

---

## 4. Database Schema (5 Tables)

```mermaid
erDiagram
    users {
        int id PK
        varchar username UK
        varchar password
        enum role "petugas | warga | admin"
        varchar nama
        varchar email
        varchar nomor_hp
        varchar nomor_ktp
        varchar nomor_plat
        timestamp created_at
    }

    pelanggaran {
        int id PK
        varchar kode UK "TRF-YYYY-XXXX"
        varchar nomor_plat
        varchar lokasi
        varchar jenis
        enum status "belum_diproses | dikonfirmasi | disanksi | selesai"
        varchar foto
        datetime waktu
        int cctv_id FK
        int user_id FK
        decimal denda
        text deskripsi
    }

    cctv {
        int id PK
        varchar kode UK "CCTV-01"
        varchar nama
        varchar lokasi
        varchar alamat
        enum status "aktif | offline"
        varchar thumbnail
        varchar stream_url
        decimal lat
        decimal lng
    }

    zona_larangan {
        int id PK
        varchar nama "Jl. Sudirman (0-500m)"
        varchar waktu "24 jam / 06:00-22:00"
        timestamp created_at
    }

    settings {
        varchar k PK "denda_dasar, denda_berulang, etc."
        text v
    }

    users ||--o{ pelanggaran : "user_id"
    cctv ||--o{ pelanggaran : "cctv_id"
```

### Key Settings Values:
| Key | Default | Description |
|-----|---------|-------------|
| `denda_dasar` | Rp 250.000 | Base fine for illegal parking |
| `denda_berulang` | Rp 500.000 | Additional fine for repeat offenders |
| `durasi_min` | 30 seconds | Minimum stop duration to trigger violation |
| `grace_period` | 10 seconds | Grace period before detection |

---

## 5. Two AI Detection Pipelines

The system provides **two separate detection strategies**:

### Pipeline A: `detect.py` — Roboflow Cloud (Online)

```mermaid
flowchart LR
    V["🎬 Video File"] --> F["Extract Frames<br/>every 2 seconds"]
    F --> B64["Convert to Base64"]
    B64 --> RF["☁️ Roboflow Workflow API<br/>Vehicle Detection + ALPR"]
    RF --> CHK{"Vehicle stationary<br/>>= 10 seconds?"}
    CHK -->|Yes| SAVE["📸 Save Evidence Photo"]
    SAVE --> DB["💾 INSERT into MySQL"]
    CHK -->|No| SKIP["Skip"]
```

| Feature | Detail |
|---------|--------|
| **API** | Roboflow Serverless `inference_sdk` |
| **Model** | Custom Roboflow Workflow (vehicle detection + tracking + ALPR) |
| **DB Library** | `mysql.connector` |
| **Grid Tracking** | Position-based (50px grid), not true tracking |
| **Plate Reading** | Roboflow OCR (`plate_ocr_text` from workflow) |
| **Internet Required** | ✅ Yes |

### Pipeline B: `ai/cascade_detect.py` — Offline Cascade (YOLOv8 + EasyOCR)

```mermaid
flowchart LR
    V["🎬 Video File"] --> S["Sample 1 frame/sec"]
    S --> Y["🔍 YOLOv8 nano<br/>Vehicle Detection<br/>car/motorcycle/bus/truck"]
    Y --> T["📍 Centroid Tracker<br/>Match vehicles across frames"]
    T --> CHK{"Same position<br/>>= 10 seconds?"}
    CHK -->|Yes| OCR["📝 EasyOCR<br/>Read License Plate"]
    OCR --> SNAP["📸 Save Snapshot"]
    SNAP --> DB["💾 INSERT into MySQL"]
    CHK -->|No| NEXT["Continue tracking"]
```

| Feature | Detail |
|---------|--------|
| **Vehicle Detection** | YOLOv8 nano (COCO classes 2,3,5,7) |
| **Plate Reading** | EasyOCR (English + Indonesian) |
| **Tracking** | Custom `CentroidTracker` class (max distance 120px) |
| **DB Library** | `pymysql` |
| **Confidence Threshold** | ≥ 0.45 |
| **Internet Required** | ❌ No (fully offline) |
| **Output** | JSON + DB insert |

### Comparison Table

| Aspect | `detect.py` (Roboflow) | `cascade_detect.py` (YOLOv8) |
|--------|------------------------|-------------------------------|
| Mode | ☁️ Online | 💻 Offline |
| Vehicle Detection | Roboflow Cloud | YOLOv8 nano (local) |
| License Plate Reading | Roboflow OCR | EasyOCR (local) |
| Vehicle Tracking | Grid-based position | Centroid tracker |
| DB Connector | mysql.connector | pymysql |
| Parking Threshold | 10 seconds | 10 seconds |
| Check Interval | 2 seconds | 1 second |
| Integration | CLI only | CLI + PHP AJAX integration |

> [!NOTE]
> `cascade_detect.py` is the **primary pipeline** used in the web app. The dashboard's "Quick Detect" feature calls it via `shell_exec()` in PHP.

---

## 6. Business Process & Workflow

### 6.1 Overall E-TLE Enforcement Flow

```mermaid
flowchart TD
    START(("🏁 Start")) --> INPUT{"Input Source"}
    
    INPUT -->|"CCTV Feed"| AI["🤖 AI Detection Pipeline"]
    INPUT -->|"Manual Entry"| MANUAL["👮 Officer Manual Form"]
    INPUT -->|"Video Upload"| UPLOAD["📤 Dashboard Upload"]
    
    UPLOAD --> AI
    AI --> DETECT{"Vehicle parked<br/>> 10 seconds?"}
    DETECT -->|"No"| SKIP["✅ No Violation"]
    DETECT -->|"Yes"| PLATE["📝 Read License Plate"]
    
    PLATE --> EVIDENCE["📸 Capture Evidence Photo"]
    EVIDENCE --> DBSAVE["💾 Save to Database<br/>status: belum_diproses"]
    MANUAL --> DBSAVE
    
    DBSAVE --> MATCH{"Plate matches<br/>registered user?"}
    MATCH -->|"Yes"| LINK["🔗 Link to user_id<br/>→ Appears in Warga dashboard"]
    MATCH -->|"No"| UNLINKED["⚠️ Unlinked violation<br/>plate recorded only"]
    
    LINK --> PROCESS["👮 Officer Reviews"]
    UNLINKED --> PROCESS
    
    PROCESS --> STATUS1["✅ Dikonfirmasi"]
    STATUS1 --> STATUS2["⚖️ Disanksi"]
    STATUS2 --> STATUS3["✅ Selesai"]
    
    STATUS3 --> END(("🏁 End"))
```

### 6.2 Violation Status Lifecycle

```mermaid
stateDiagram-v2
    [*] --> belum_diproses : AI Detection / Manual Entry
    belum_diproses --> dikonfirmasi : Officer confirms
    dikonfirmasi --> disanksi : Sanction applied
    disanksi --> selesai : Fine paid / resolved
    selesai --> [*]
    
    note right of belum_diproses : Initial state
    note right of dikonfirmasi : Verified by officer
    note right of disanksi : Fine imposed
    note right of selesai : Case closed
```

### 6.3 User Authentication Flow

```mermaid
flowchart LR
    LOGIN["login.php"] --> AUTH{"Credentials valid?"}
    AUTH -->|"No"| ERROR["❌ Error message"]
    AUTH -->|"Yes"| ROLE{"User role?"}
    ROLE -->|"petugas"| PD["petugas/dashboard.php"]
    ROLE -->|"warga"| WD["warga/dashboard.php"]
    
    PD --> FULL["Full access:<br/>Dashboard, CCTV, Map,<br/>Violations, Reports,<br/>Settings, AI Upload"]
    
    WD --> LIMITED["Limited access:<br/>Dashboard, Reports,<br/>Profile Settings"]
```

---

## 7. Role-Based Features Matrix

| Feature | Petugas (Officer) | Warga (Citizen) |
|---------|:-:|:-:|
| Dashboard with statistics | ✅ Full system stats | ✅ Personal stats only |
| View violations | ✅ All violations | ✅ Own violations only |
| Add violations manually | ✅ | ❌ |
| Change violation status | ✅ | ❌ |
| Delete violations | ✅ | ❌ |
| CCTV Live monitoring | ✅ | ❌ |
| CCTV Map (Leaflet.js) | ✅ | ❌ |
| Reports & Charts | ✅ System-wide | ✅ Personal only |
| Export PDF/Excel | ✅ | ❌ |
| Upload video for AI | ✅ | ❌ |
| Manage CCTV cameras | ✅ | ❌ |
| Manage users | ✅ | ❌ |
| Manage no-parking zones | ✅ | ❌ |
| Configure fine amounts | ✅ | ❌ |
| Edit personal profile | ✅ (via settings) | ✅ |
| Pay fine (mock) | ❌ | ✅ |
| AI Chat assistant | ✅ | ✅ |
| Dark mode | ✅ | ✅ |

---

## 8. Key Workflow: AI Video Upload → Violation Record

This is the most important automated workflow. Here's step-by-step:

````carousel
### Step 1: Upload Video
The officer drags & drops a video clip (MP4/AVI/MOV) into the dashboard's **AI ANPR — Quick Detect** panel.

```
📄 petugas/dashboard.php (line 299-307)
<form id="ai-form" enctype="multipart/form-data">
    <input type="file" name="video_klip" accept="video/mp4,...">
    <button type="submit">🚀 Jalankan CASCADE AI</button>
</form>
```
<!-- slide -->
### Step 2: PHP Receives & Triggers AI
The form submits via **AJAX** to `dashboard.php` itself. PHP saves the video to `ai/videos/` and calls `cascade_detect.py` via `shell_exec()`.

```php
// dashboard.php (line 46-48)
$script = __DIR__ . '/../ai/cascade_detect.py';
$cmd = 'python ' . escapeshellarg($script) . ' ' . escapeshellarg($dest);
$output = shell_exec($cmd);
```
<!-- slide -->
### Step 3: AI Pipeline Processes
`cascade_detect.py` runs the **5-step cascade pipeline**:
1. **Video** → Open video, extract frames (1/second)
2. **Detect** → YOLOv8 finds vehicles in each frame
3. **Track** → CentroidTracker follows vehicles across frames
4. **Timer** → If vehicle stays > 10 seconds → illegal parking
5. **ANPR** → EasyOCR reads the license plate
<!-- slide -->
### Step 4: Database Insert
For each violation found, the script inserts a record:

```python
# cascade_detect.py (line 162-176)
INSERT INTO pelanggaran
    (kode, nomor_plat, lokasi, jenis, status, foto, waktu, denda, deskripsi)
VALUES (%s, %s, %s, %s, 'belum_diproses', %s, %s, 250000, %s)
```
<!-- slide -->
### Step 5: JSON Output → Dashboard Updates
The script outputs `[JSON_OUTPUT]` which PHP parses and returns to the frontend:

```javascript
// dashboard.php JS (line 374-380)
const v = data.data.violations;
v.forEach(x => {
    html += `<div class="viol-item">
        <span class="plat-bdg">${x.nomor_plat}</span>
        <span>${x.elapsed_sec}s</span>
        <span>Rp250.000</span>
    </div>`;
});
setTimeout(() => location.reload(), 2500);
```
````

---

## 9. Technology Stack Summary

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Backend** | PHP 8.2 + XAMPP | Web server, routing, business logic |
| **Database** | MariaDB 10.4 (MySQL) | Data persistence |
| **Frontend** | Vanilla HTML/CSS/JS | User interface |
| **Charts** | Chart.js | Dashboard visualizations |
| **Maps** | Leaflet.js + OpenStreetMap | CCTV location mapping |
| **AI (Online)** | Roboflow `inference_sdk` | Cloud-based vehicle detection |
| **AI (Offline)** | YOLOv8 (ultralytics) | Local vehicle detection |
| **OCR** | EasyOCR | License plate reading |
| **Computer Vision** | OpenCV (cv2) | Frame extraction, image processing |
| **Fonts** | Syne, Space Mono (Google) | Typography |
| **Auth** | PHP Sessions + bcrypt | User authentication |

---

## 10. How to Run the System

### Prerequisites
1. **XAMPP** with Apache + MySQL running
2. **Python 3.11** with packages: `ultralytics`, `easyocr`, `pymysql`, `opencv-python`
3. Import `clear_o (1).sql` into MySQL

### Steps
```bash
# 1. Start XAMPP (Apache + MySQL)
# 2. Import database
mysql -u root clear_o < "clear_o (1).sql"

# 3. Access the web app
# http://localhost/CLEAR-O-roboflow/

# 4. Login credentials:
#    Petugas: username=petugas, password=(see bcrypt hash)
#    Warga:   username=warga,   password=(see bcrypt hash)

# 5. Run AI detection (standalone)
py -3.11 detect.py video.mp4                    # Online (Roboflow)
py -3.11 ai/cascade_detect.py video.mp4         # Offline (YOLOv8)

# 6. Or upload via dashboard's "Quick Detect" panel
```

---

## 11. Summary

CLEAR-O is a **complete E-TLE (Electronic Traffic Law Enforcement) system** that:

1. **Detects** illegally parked vehicles using AI (either cloud-based Roboflow or local YOLOv8)
2. **Reads license plates** automatically using ANPR (either Roboflow OCR or EasyOCR)
3. **Records violations** in a MySQL database with evidence photos
4. **Links violations** to registered citizens for notification
5. **Manages** the entire violation lifecycle: detection → confirmation → sanction → resolution
6. **Provides dashboards** for officers (full system management) and citizens (view personal violations)
7. **Exports reports** in PDF and Excel formats
8. **Visualizes data** with charts (Chart.js) and maps (Leaflet.js)

The system bridges **AI computer vision** with a **traditional PHP web app** through the shared MySQL database, creating an end-to-end traffic enforcement solution.
