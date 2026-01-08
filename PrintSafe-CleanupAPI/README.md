# PrintSafe | Cleanup Microservice API

[![Service Status](https://img.shields.io/badge/Status-Active-success?style=for-the-badge&logo=rss)](https://printsafe-cleanup.onrender.com/)
[![Backend - Flask](https://img.shields.io/badge/Framework-Flask-000000?style=for-the-badge&logo=flask)](https://flask.palletsprojects.com/)
[![Cloud - Cloudinary](https://img.shields.io/badge/Storage-Cloudinary_API-3448C5?style=for-the-badge&logo=cloudinary)](https://cloudinary.com/)
[![Database - PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL-336791?style=for-the-badge&logo=postgresql)](https://www.postgresql.org/)

## 📖 Overview

The **PrintSafe Cleanup API** is a specialized backend microservice designed to handle the lifecycle management of transient print data. It ensures strict data privacy and storage optimization by programmatically removing temporary user files and database records after a print job is completed or abandoned.

This service operates independently from the main client application, ensuring that resource-intensive cleanup operations do not impact the performance of the user-facing interface.

---

## 🚀 Core Functionality

### 1. Cloud Resource Management (Cloudinary)
* **Automated Deletion:** Connects to the Cloudinary Admin API to locate specific user folders (`config_uploads/{shop_id}/{user_token}`).
* **Deep Clean:** Recursively removes all assets within the target folder, including:
    * **Derived Images:** Optimized thumbnails generated for the UI.
    * **Raw Files:** Original documents (DOCX, PDF, PPTX) uploaded by the user.
* **Folder Pruning:** Deletes the empty directory structure to maintain a clean cloud storage bucket.

### 2. Database Sanitization (PostgreSQL)
* **Transactional Integrity:** Uses `psycopg2` with context managers to ensure atomic database operations.
* **Job Removal:** Hard deletes entries from the `jobs` table matching the specific `shop_id` and `user_token`.
* **State Consistency:** Prevents "zombie" jobs (orphaned records) from cluttering the shop dashboard.

---

## 🔌 API Reference

### `POST /api/cleanup_batch`

Triggers the full cleanup sequence for a specific user session.

**Request Headers:**
`Content-Type: application/json`

**Request Body:**
```json
{
  "shop_id": "SHOP12345",
  "user_token": "a1b2-c3d4-e5f6-g7h8"
}
