# 🖨️ PrintSafe Admin Portal (Local Orchestrator)

![Status](https://img.shields.io/badge/Status-Production%20Ready-success?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-Windows%20%20-blue?style=for-the-badge)
![Stack](https://img.shields.io/badge/Tech-Python%20%7C%20Flask%20%7C%20Win32%20API%20%7C%20PostgreSQL-orange?style=for-the-badge)

### Intelligent Cloud-to-Local Print Management System

**PrintSafe Admin** is a robust, multithreaded desktop application designed to bridge the gap between cloud-based user requests and physical local hardware. It functions as a specialized print server kiosk that securely fetches documents from a remote database, processes them locally, and routes them to specific printers based on hardware capabilities (Color/Duplex) and real-time availability.

> **Note:** This repository contains the source code for the local orchestrator, compiled into a standalone `.exe` for deployment on shop-floor Windows machines.

---

## 🏗️ System Architecture

The application utilizes a **Producer–Consumer** architecture orchestrated by a central **Flask** server running in a background thread to manage hardware interrupts and GDI rendering.

### Data Flow Lifecycle

1. **☁️ Cloud Polling (Producer)**  
   The **Job Fetcher Thread** polls the remote NeonDB (PostgreSQL) every 10 seconds to identify `queued` jobs. It securely downloads files and groups them into atomic **Batch** objects.

2. **🔄 Queue Management**  
   Batches are pushed into a thread-safe, persistent **GlobalJobQueue**.  
   This queue is backed by disk persistence (`pickle`) to survive application restarts or power failures.

3. **🧠 Intelligent Assignment**  
   The **Printer Assigner** acts as the router. It continuously monitors the global queue and assigns batches to specific printers based on:
   - **Capability Constraints:** Ensuring color jobs are only routed to color-capable hardware.
   - **Load Balancing:** Distributing work to idle printers to prevent bottlenecks.

4. **🖨️ Hardware Execution (Consumer)**  
   Dedicated **Printer Threads** take ownership of assigned batches.  
   They render the documents into GDI-compatible bitmaps and inject them directly into the Windows Spooler.

---

## 🚀 Key Technical Highlights

### 1. Low-Level Windows Hardware Control (Win32 API)

Unlike standard Python printing scripts, this system interacts directly with the **Windows GDI (Graphics Device Interface)**.

- **Dynamic Driver Override**  
  Utilizes `win32gui.CreateDC` to inject a modified `DEVMODE` structure at runtime.  
  This allows the software to enforce **Black & White** or **Duplex** settings on a per-job basis, strictly overriding global driver defaults.

- **Spooler Snapshotting**  
  Implements logic to capture the Windows Job ID by snapshotting the spooler state before and after injection (`EnumJobs`), enabling precise status tracking back to the database.

### 2. Format-Agnostic Rendering Pipeline

Ensures *What You See Is What You Get (WYSIWYG)* by normalizing all inputs before they reach the hardware.

- **DOCX Automation**  
  Uses **COM (Component Object Model)** automation (`pythoncom`) to interface with an installed MS Word instance for native `.docx` → `.pdf` conversion.

- **Pixel-Perfect Rasterization**  
  Converts PDFs to high-resolution images (`PyMuPDF`) before spooling.  
  This bypasses driver interpretation errors, ensuring fonts, margins, and layouts print exactly as intended.

### 3. Robust Concurrency

- **Thread Safety**  
  Implements `threading.RLock` across shared resources (`JobQueue`, `PrinterState`) to prevent race conditions during high-volume fetching and assigning.

- **Graceful Shutdown**  
  All background threads (Fetcher, Assigner) operate with `daemon=True` and interruptible sleep intervals, ensuring the application closes cleanly without hanging processes.

---

## 🛠️ Technology Stack

- **Core Logic:** Python 3.10+, Multithreading  
- **GUI / Dashboard:** Flask, Jinja2 (Local Admin Dashboard)  
- **Database:** PostgreSQL (NeonDB) via `psycopg2`  
- **Hardware Interface:** `pywin32` (`win32print`, `win32ui`, `win32gui`, `win32con`)  
- **Image Processing:** `Pillow` (PIL), `PyMuPDF` (Fitz)  
- **Automation:** `docx2pdf`, `pythoncom` (MS Word COM Interface)

---

## ⚡ Engineering Deep Dive: The Rendering Engine

The core of the system is the `PrinterThread` class, which handles the complex translation of digital files to physical paper:

1. **Detection**  
   Identifies whether the file is a PDF, image, or DOCX.

2. **Normalization**
   - If DOCX: Initializes a COM thread to convert it to PDF.
   - Then: Renders PDF pages to `PIL` images at **300 DPI**.

3. **DC Creation**  
   Opens a handle to the printer and modifies the `DevMode.Color` and `DevMode.Duplex` bits based on the user's payment validation.

4. **Bit-Blt Rendering**  
   Uses GDI to draw the image onto the printer's canvas, automatically scaling it to the hardware’s physical resolution (`GetDeviceCaps`).

---



## 💿 Installation & Usage

### Prerequisites
* Windows 10/11 OS (Required for Win32 API).
* Microsoft Word (Required for `.docx` conversion via COM).

### Option 1: Running from Source
1.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
2.  **Environment Setup:**
    Create a `.env` file containing your `NEON_URI` database string.
3.  **Run:**
    ```bash
    python app.py
    ```

### Option 2: Running the Executable
Simply run `PrintSafe_Admin.exe` as Administrator. This launches the local server and opens the dashboard at `http://localhost:5000`.

---

## 🛡️ Security & Compliance
* **Credential Management:** Uses `werkzeug.security` for hash verification. * **Cleanup API:** Triggers a remote cleanup routine post-print to ensure GDPR/Privacy compliance by wiping user data from the cloud. * **Local Cleanup:** Automatically deletes local temp files immediately after successful spooling. ---

*This project was developed to solve the "Last Mile" problem in document logistics—securely moving a file from a user's phone to a physical sheet of paper without manual file handling.*
