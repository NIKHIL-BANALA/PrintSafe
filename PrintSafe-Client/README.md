# PrintSafe-Client | Secure Anonymous Cloud File Upload for Printing

[![Live Demo](https://img.shields.io/badge/Live-Demo-brightgreen?style=for-the-badge&logo=render)](https://printsafe-client.onrender.com/)
[![Tech Stack - Flask](https://img.shields.io/badge/Backend-Flask-000000?style=for-the-badge&logo=flask)](https://flask.palletsprojects.com/)
[![Tech Stack - Python](https://img.shields.io/badge/Language-Python-3776AB?style=for-the-badge&logo=python)](https://www.python.org/)
[![Database - PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL-336791?style=for-the-badge&logo=postgresql)](https://www.postgresql.org/)
[![Frontend - Tailwind](https://img.shields.io/badge/Frontend-Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css)](https://tailwindcss.com/)

## 📖 Overview

**PrintSafe** is a full-stack web application designed to streamline the interaction between print shops and customers while prioritizing privacy and speed. It eliminates the need for customers to log in, exchange emails, or use flash drives.

Instead, the system utilizes a **Shop ID** architecture. Customers enter a unique 5-character code to upload files directly to a specific shop's queue, configure print settings (Color/B&W, Duplex), and pay via UPI before the job is finalized.

---

## 🚀 Key Features

### 👤 For Customers (Client-Side)
* **Anonymous Access:** No account creation required. Access is granted via a valid Shop ID.
* **Smart File Handling:** Supports PDF, DOCX, PPTX, XLSX, and Images.
* **Client-Side Page Calculation:** Utilizes `pdf.js`, `mammoth.js`, and `xlsx` libraries to calculate page counts and estimated costs *before* the file reaches the server, reducing server load.
* **Dynamic Configuration:** Real-time UI updates for print settings (Simplex/Duplex, Grayscale/Color, Copies).
* **Seamless Payments:** Integrated UPI Intent links for direct mobile payments without third-party gateway overhead.
* **Real-Time Status:** Live job tracking (Queued → Printing → Ready).


---

## 🛠️ Technical Architecture

### Tech Stack
* **Backend:** Python 3.10+, Flask (Microframework)
* **Database:** PostgreSQL (Relational Data Model for Shops, Jobs, and Pricing)
* **Cloud Storage:** Cloudinary API (Asset Management & Transformation)
* **Frontend:** HTML5, Vanilla JavaScript, Tailwind CSS (Utility-first styling)
* **Deployment:** Render (Web Service)

### System Workflow
1.  **Session Management:** Uses `uuid4` to generate ephemeral `user_token` sessions, ensuring data isolation between users without requiring authentication.
2.  **File Upload Pipeline:**
    * Files are uploaded directly to Cloudinary with metadata context (page counts).
    * The backend validates the `Shop ID` and `Printer Capabilities` before accepting uploads.
3.  **Cost Calculation:**
    * Frontend estimates cost for UX.
    * Backend re-verifies cost based on DB pricing rules (`print_price` table) during the checkout phase to prevent tampering.
4.  **Transaction Security:** Database transactions (`conn.commit()` / `conn.rollback()`) ensure that print jobs are only queued if the payment metadata is successfully recorded.

---

## 📂 Project Structure

```bash
├── app.py                 # Main application entry point, route logic, and DB transactions
├── db/
│   └── dbconn.py          # Database connection pooling (PostgreSQL)
├── templates/             # Jinja2 Templates
│   ├── Home.html          # Landing page (Role selection)
│   ├── upload.html        # File upload interface with drag-and-drop
│   ├── config.html        # Print configuration (Color/Duplex/Copies)
│   ├── Payment.html       # Bill summary and UPI payment generation
│   └── job_status.html    # Polling page for job progress
└── static/                # CSS/JS assets (Tailwind config)
