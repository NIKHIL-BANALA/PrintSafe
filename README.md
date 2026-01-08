# 🖨️ PrintSafe: End-to-End Secure Document Logistics Ecosystem

![System Status](https://img.shields.io/badge/System-Operational-success?style=for-the-badge)
![Architecture](https://img.shields.io/badge/Architecture-Microservices%20%20-blueviolet?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

> **"The Uber for Printing"** — A decentralized, privacy-first infrastructure that bridges the gap between user mobile devices and offline physical print hardware.

---

## 📖 Executive Summary

**PrintSafe** is a distributed system designed to solve the "Last Mile" problem in document printing. It eliminates the need for USB drives, Bluetooth pairing, or email transfers at print shops.

The ecosystem consists of three decoupled micro-components:
1.  **📱 Client App:** A user-facing mobile gateway for Anonymous,secure file upload and payment.
2.  **🖥️ Local Orchestrator (Admin):** An intelligent, multithreaded desktop kiosk that manages hardware interrupts and GDI rendering.
3.  **🛡️ Cleanup API:** A privacy-enforcement service that ensures GDPR compliance by wiping data immediately after service fulfillment.

---

## 🏗️ High-Level Architecture

The system utilizes a **Producer-Consumer** pattern with a centralized cloud broker (NeonDB) and distributed local consumers (Print Shops).

### **Data Flow Lifecycle**

1.  **Mobile Upload (Producer):** The user Anonymously uploads files, chooses the configuration and make payment for the print job via the **Client App**. The app encrypts the file, processes the UPI payment(intent links), and pushes a job request to the cloud database (NeonDB).
2.  **Cloud Broker:** The database acts as a queue, holding the job state (`queued`) and file reference.
3.  **Local Fetch (Consumer):** The **Admin Orchestrator** (running on the shop floor) polls the cloud. Upon detecting a new job, it securely downloads the file to local memory.
4.  **Hardware Execution:** The Orchestrator routes the job to the correct printer (Color vs B/W) and uses low-level **Win32 APIs** to inject print commands.
5.  **Privacy Wipe:** Upon physical print confirmation, the Admin triggers the **Cleanup API**, which permanently deletes the user's data from the cloud. ---

## 🧩 System Components

### 1. 📱 The Mobile Client (User Frontend)
The entry point for the ecosystem. Users select documents, configure print settings (Color/Duplex), and complete payments via UPI. It generates a unique `User Token` that binds the physical file to the transaction.

* **Stack:** HTML, CSS, JS, TailwindCSS
* **Key Features:** File Encapsulation,File Print Configuration, Payment Integration(Intent Links)
* **🔗 Repository:** [Link to Client Side Repository](#) *(https://printsafe-client.onrender.com/)*

### 2. 🖥️ The Admin Orchestrator (Local Hardware Node)
The core engineering marvel of the system. This Python-based desktop application runs on the shop floor, acting as a bridge between the cloud and legacy print hardware via the **Win32 API**.

* **Stack:** Python 3.10, Flask, PyWin32, Multithreading.
* **Key Logic:**
    * **Hardware Abstraction:** Dynamically injects `DEVMODE` settings (forcing B/W or Duplex) at the driver level using `win32gui.CreateDC`.
    * **Format Normalization:** Automates MS Word (COM) to convert `.docx` to PDF, then rasterizes PDFs to high-res images to ensure WYSIWYG printing.
    * **Intelligent Routing:** A custom `PrinterAssigner` thread balances loads across multiple printers based on their capabilities (e.g., routing color jobs only to color printers).
    * **🔗 Repository:** [Current Repository](./)

### 3. 🛡️ The Cleanup API (Privacy Guard)
A specialized microservice triggered strictly by the Admin Orchestrator upon job completion.

* **Stack:** Python / Node.js (Serverless)
* **Role:** Listens for the "Job Completed" signal and physically deletes the user's file from the Cloud Storage and Database records.
* **Security:** Ensures that no user data remains on the server longer than necessary.
* **🔗 Repository:** [Link to Cleanup API Repository](#) *((https://printsafe-cleanupapi.onrender.com/))*

---

## ⚡ Technical Deep Dive: The "Admin" Intelligence

The Admin Orchestrator is the most complex component, handling the physical translation of bits to atoms.

### ⚙️ The Rendering Pipeline
Most print scripts fail because they rely on global default settings. PrintSafe creates a **Device Context (DC)** for *each individual job*:

1.  **Fetch:** The `JobFetcher` thread pulls the `Batch` object from the cloud. 2.  **Analyze:** The system checks `batch.color` and `batch.duplex` flags. 3.  **Override:**
    ```python
    # Dynamic Driver Injection
    devmode.Color = 2 if job.color else 1  # Force Driver to Color/Mono
    devmode.Duplex = 2 if job.duplex else 1 # Force Driver to Duplex/Simplex
    win32gui.CreateDC("WINSPOOL", printer_name, devmode)
    ```
4.  **Rasterize:** Uses `PyMuPDF` to render pages at **300 DPI**, scaling them mathematically to fit the printer's `HORZRES` and `VERTRES` (Hardware Resolution). ### 🔄 Concurrency Model
The system uses `threading.RLock` to manage shared state between three asynchronous daemons:
* **Fetcher Thread:** I/O bound (Network polling).
* **Assigner Thread:** CPU bound (Logic & constraint matching).
* **Printer Thread:** I/O bound (Hardware spooling).
* **Persistence:** The `JobQueue` is serialized to disk (`pickle`) to survive power failures—critical for unstable shop environments. ---

## 🛠️ Technology Stack Overview

| Area | Technology | Purpose |
| :--- | :--- | :--- |
| **Backend (Cloud)** | NeonDB (PostgreSQL) | Centralized job broker & state management |
| **Local Runtime** | Python 3.10 | Core Orchestrator logic |
| **OS Integration** | Win32 API (pywin32) | Direct Hardware/Spooler control |
| **Web Server** | Flask + Jinja2 | Local Admin Dashboard UI |
| **Imaging** | PyMuPDF (Fitz) + Pillow | PDF Rendering & Image Manipulation |
| **Automation** | COM (ActiveX) | MS Word Headless Conversion |

---

## 🚀 Deployment & Setup

### Prerequisites
* **OS:** Windows 10/11 (Required for GDI Access).
* **Software:** Microsoft Word (for `.docx` support), Ghostscript (optional).
* **Env:** Python 3.10+.

### Quick Start (Admin Node)
1.  **Clone the Repo:**
    ```bash
    git clone [https://github.com/YourUsername/PrintSafe-Admin.git](https://github.com/YourUsername/PrintSafe-Admin.git)
    ```
2.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
3.  **Configure Environment:**
    Create a `.env` file with your `NEON_URI`.
4.  **Run:**
    ```bash
    python app.py
    ```
    *Dashboard available at `http://localhost:5000`*

---

## 🛡️ Security & Compliance

* **Ephemeral Storage:** Local files are deleted immediately after spooling (`_delete_local_user_folder`).
* **Cloud Sanitization:** The `Cleanup API` is invoked via `requests.post` to purge cloud data post-print.
* **Credential Hashing:** Admin passwords are securely hashed using `werkzeug.security`. ---

## 🔮 Roadmap
* **v2.0:** Real-time WebSockets instead of Polling.
* **v2.1:** Linux/CUPS support via IPP (Internet Printing Protocol).
* **v3.0:** AI-based page analysis for automatic color detection and billing.

---

*PrintSafe is an engineering solution to a logistics problem, built with performance, security, and reliability at its core.*
