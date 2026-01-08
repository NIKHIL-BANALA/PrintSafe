import threading
import time
import os
import win32print
import win32ui
import win32gui
import win32con
import pythoncom  # Required for COM threading (Word conversion)
import fitz       # PyMuPDF
import shutil
from PIL import Image, ImageWin
from docx2pdf import convert
from utils import get_shop_id
from db.dbconn import get_conn
import requests

class PrinterThread(threading.Thread):
    def __init__(self, printer_name, printer_queue, poll_interval=1.0):
        super().__init__(daemon=True)
        self.printer_name = printer_name
        self.printer_queue = printer_queue
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self.SHOP_ID = get_shop_id()
        self.CLEANUP_API_URL = os.getenv('CLEANUP_API_URL')


    def call_cleanupAPI(self,user_token):
        try:
            resp = requests.post(
                self.CLEANUP_API_URL,
                json={
                    "shop_id": self.SHOP_ID,
                    "user_token": user_token
                },
                timeout=5
            )

            if resp.status_code != 200:
                print(f"[CleanupAPI] Failed {resp.status_code}: {resp.text}")
            else:
                print(f"[CleanupAPI] Success for {user_token}")

        except Exception as e:
            print(f"[CleanupAPI] Exception: {e}")


    def _delete_local_user_folder(self, user_token):
        base_path = os.path.join("local_storage", user_token)
        try:
            if os.path.exists(base_path):
                shutil.rmtree(base_path)
                print(f"[{self.printer_name}] Local files deleted for {user_token}")
        except Exception as e:
            print(f"[{self.printer_name}] Local cleanup failed: {e}")

    def _update_job_status(self,user_token,status):
        try:
            with get_conn() as conn:
                cur = conn.cursor()
                cur.execute("""UPDATE job_status SET status = %s WHERE shop_id = %s AND user_token = %s""",(status,self.SHOP_ID,user_token,))
                conn.commit()
        except Exception as e:
            print("Failed to update status")
            print(e)
        
    

    def run(self):
        print(f"[{self.printer_name}] Thread ready and waiting for jobs...")
        while not self._stop_event.is_set():
            # 1. Peek at the next batch (don't remove it yet)
            batch = self.printer_queue.peek()
            
            if batch:
                print(f"[{self.printer_name}] Starting Batch for User: {batch.user_token}")
                
                active_batch_ids = []

                # 2. Process every job in the batch
                for job in batch.jobList:
                    print(f"   -> Spooling: {job.name}")
                    # Call our updated function that returns the ID
                    job_id = self._render_and_spool(job)
                    if job_id:
                        active_batch_ids.append(job_id)
                    else:
                        print(f"   -> Failed to spool {job.name}")
                # 3. Wait for Physical Completion
                if active_batch_ids:
                    print(f"[{self.printer_name}] All jobs spooled. Waiting for printer to finish...")
                    self._update_job_status(user_token=batch.user_token,status='printing')
                    self._wait_for_batch_completion(active_batch_ids)
                    self._update_job_status(user_token=batch.user_token,status='completed')
                else:
                    self._update_job_status(user_token=batch.user_token,status='failed')
                    print(f"[{self.printer_name}] Batch failed or empty.")

                # 4. Done! Remove batch from queue so next one can enter
                print(f"[{self.printer_name}] Batch Complete. Removing from queue.")
                self.printer_queue.pop_batch()
                # 5. Deleting local Folder
                self._delete_local_user_folder(batch.user_token)

                #6. -----------CleanUP API---------------------
                self.call_cleanupAPI(batch.user_token)
                
                #-----------------------------
            # Sleep briefly to prevent CPU hogging while waiting for new batches
            time.sleep(self.poll_interval)

    def stop(self):
        self._stop_event.set()

    # ---------------------------------------------------------
    # 1. HIGH-LEVEL: DETECT TYPE -> RENDER -> TRIGGER PRINT
    # ---------------------------------------------------------
    def _render_and_spool(self, job):
        """
        Orchestrator: 
        1. Checks file type.
        2. Converts DOCX -> PDF (if needed).
        3. Renders PDF/Images -> List of PIL Images (RAM).
        4. Calls _send_to_printer() with job-specific config.
        Returns: The Job ID (int) if successful, None otherwise.
        """
        try:
            images = []
            file_path = job.location
            ext = os.path.splitext(file_path)[1].lower()
            temp_pdf_path = None

            # --- A. HANDLE DOCX (Relies on MS Word Installed) ---
            if ext in [".docx", ".doc"]:
                print(f"[{self.printer_name}] Converting DOCX to PDF: {file_path}")
                temp_pdf_path = file_path.replace(ext, ".pdf")
                
                # CRITICAL: Initialize COM for this thread to talk to Word
                pythoncom.CoInitialize() 
                try:
                    convert(file_path, temp_pdf_path)
                    file_path = temp_pdf_path
                    ext = ".pdf"
                except Exception as e:
                    print(f"[{self.printer_name}] Word conversion failed: {e}")
                    return False
                finally:
                    # No explicit CoUninitialize needed usually if thread dies, 
                    # but good practice if logic was complex.
                    pass

            # --- B. RENDER PDF TO IMAGES (PyMuPDF) ---
            if ext == ".pdf":
                try:
                    doc = fitz.open(file_path)
                    # 300 DPI Rendering (Standard PDF is 72 DPI, so 300/72 ≈ 4.16)
                    zoom = 4.16 
                    mat = fitz.Matrix(zoom, zoom)

                    for page in doc:
                        pix = page.get_pixmap(matrix=mat)
                        # Convert PyMuPDF Pixmap to PIL Image
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        images.append(img)
                    doc.close()
                except Exception as e:
                    print(f"[{self.printer_name}] PDF Rendering failed: {e}")
                    return False

            # --- C. HANDLE RAW IMAGES ---
            elif ext in [".jpg", ".jpeg", ".png", ".bmp"]:
                images = [Image.open(file_path)]

            else:
                print(f"[{self.printer_name}] Unsupported format: {ext}")
                return False

            if not images:
                return False
            # --- B. CAPTURE SPOOLER STATE (The Snapshot) ---
            # We look at what jobs exist BEFORE we hit print
            ids_before = self._get_current_job_ids()

            # --- D. SEND TO PHYSICAL PRINTER ---
            success = self._send_to_printer(images, job.name, job.copies, job.color, job.duplex)
            
            # --- D. FIND THE NEW JOB ID ---
            job_id = None
            if success:
                # We look at what jobs exist AFTER we hit print
                # Give Windows 0.1s to register the new job in the spooler
                time.sleep(0.1) 
                ids_after = self._get_current_job_ids()
                
                # The new ID is whatever is in 'after' but wasn't in 'before'
                new_jobs = list(set(ids_after) - set(ids_before))
                
                if new_jobs:
                    job_id = new_jobs[0] # Take the new ID
                    print(f"[{self.printer_name}] Assigned Job ID: {job_id}")
                else:
                    print(f"[{self.printer_name}] Warning: Job ID not detected (Printed too fast?)")
            
            # Cleanup
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                try: os.remove(temp_pdf_path)
                except: pass
                #print(f"      [Debug] PDF saved at: {temp_pdf_path}")

            return job_id

        except Exception as e:
            print(f"[{self.printer_name}] Render Error: {e}")
            return None

        except Exception as e:
            print(f"[{self.printer_name}] Critical Render Error: {e}")
            return False

    # ---------------------------------------------------------
    # 2. LOW-LEVEL: DIRECT SPOOLING (GDI)
    # ---------------------------------------------------------
    def _send_to_printer(self, images, job_name, copies, color, duplex):
        """
        FIXED: Uses win32gui.CreateDC to apply settings during initialization,
        bypassing the missing 'ResetDC' method.
        """
        hprinter = win32print.OpenPrinter(self.printer_name)
        try:
            # 1. Fetch Default Driver Settings
            printer_info = win32print.GetPrinter(hprinter, 2)
            devmode = printer_info['pDevMode']

            # 2. Apply JOB-SPECIFIC Config
            devmode.Copies = copies
            devmode.Color = 2 if color else 1         # 2 = Color, 1 = Monochrome
            devmode.Duplex = 2 if duplex else 1       # 2 = Vertical Flip, 1 = Simplex

            # -------------------------------------------------------------
            # THE FIX: Create DC using win32gui with the devmode applied immediately
            # -------------------------------------------------------------
            # "WINSPOOL" is the standard driver for printers on Windows
            hDC_handle = win32gui.CreateDC("WINSPOOL", self.printer_name, devmode)
            
            # Wrap the raw handle into a Python win32ui object
            hDC = win32ui.CreateDCFromHandle(hDC_handle)
            
            # Note: We do NOT need hDC.ResetDC() anymore because 
            # the DC was born with the correct settings!

            # 3. Start Printing
            hDC.StartDoc(job_name)

            for i, img in enumerate(images):
                hDC.StartPage()

                # --- Scaling Logic (Fit to Paper) ---
                horz_res = hDC.GetDeviceCaps(win32con.HORZRES)
                vert_res = hDC.GetDeviceCaps(win32con.VERTRES)
                img_w, img_h = img.size

                # Calculate best fit scale
                ratio = min(horz_res / img_w, vert_res / img_h)
                new_w = int(img_w * ratio)
                new_h = int(img_h * ratio)

                # Center on page
                x_off = (horz_res - new_w) // 2
                y_off = (vert_res - new_h) // 2

                # Optional: Downscale high-res images to match print size 
                if ratio < 1.0:
                    img = img.resize((new_w, new_h), Image.Resampling.BOX)

                # Write Bits to Printer
                dib = ImageWin.Dib(img)
                dib.draw(hDC.GetHandleOutput(), (x_off, y_off, x_off + new_w, y_off + new_h))

                hDC.EndPage()
                print(f"[{self.printer_name}] Spooled Page {i+1}")

            hDC.EndDoc()
            hDC.DeleteDC()
            return True

        except Exception as e:
            print(f"[{self.printer_name}] Spooling Error: {e}")
            return False
        finally:
            win32print.ClosePrinter(hprinter)

    # ---------------------------------------------------------
    # 3. UTILS: SPOOLER MONITORING
    # ---------------------------------------------------------
    def _get_current_job_ids(self):
        """Returns list of Job IDs currently active in the Windows Spooler."""
        try:
            hPrinter = win32print.OpenPrinter(self.printer_name)
            try:
                jobs = win32print.EnumJobs(hPrinter, 0, -1, 1)
                return [j['JobId'] for j in jobs]
            finally:
                win32print.ClosePrinter(hPrinter)
        except:
            return []

    def _wait_for_batch_completion(self, job_ids):
        """
        Blocks the thread until ALL job_ids in the list have disappeared 
        from the spooler (indicating they are physically printed or cancelled).
        """
        print(f"[{self.printer_name}] Waiting for {len(job_ids)} jobs to finish...")
        while True:
            current_ids = self._get_current_job_ids()
            
            # Find which of our specific batch jobs are still remaining
            remaining = [jid for jid in job_ids if jid in current_ids]
            
            if not remaining:
                print(f"[{self.printer_name}] Batch completed successfully.")
                return
            
            # Poll every second
            time.sleep(1)


'''import threading
import time
import os
import win32print
import win32ui
import win32gui
import win32con
import pythoncom  # Required for COM threading (Word conversion)
import fitz       # PyMuPDF
import shutil
from PIL import Image, ImageWin
from docx2pdf import convert
from utils import get_shop_id
from db.dbconn import get_conn
import requests

class PrinterThread(threading.Thread):
    def __init__(self, printer_name, printer_queue, poll_interval=1.0):
        super().__init__(daemon=True)
        self.printer_name = printer_name
        self.printer_queue = printer_queue
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self.SHOP_ID = get_shop_id()
        self.CLEANUP_API_URL = "https://printsafe-cleanupapi.onrender.com/api/cleanup_batch"


    def call_cleanupAPI(self,user_token):
        try:
            resp = requests.post(
                self.CLEANUP_API_URL,
                json={
                    "shop_id": self.SHOP_ID,
                    "user_token": user_token
                },
                timeout=5
            )

            if resp.status_code != 200:
                print(f"[CleanupAPI] Failed {resp.status_code}: {resp.text}")
            else:
                print(f"[CleanupAPI] Success for {user_token}")

        except Exception as e:
            print(f"[CleanupAPI] Exception: {e}")


    def _delete_local_user_folder(self, user_token):
        base_path = os.path.join("local_storage", user_token)
        try:
            if os.path.exists(base_path):
                shutil.rmtree(base_path)
                print(f"[{self.printer_name}] Local files deleted for {user_token}")
        except Exception as e:
            print(f"[{self.printer_name}] Local cleanup failed: {e}")

    def _update_job_status(self,user_token,status):
        try:
            with get_conn() as conn:
                cur = conn.cursor()
                cur.execute("""UPDATE job_status SET status = %s WHERE shop_id = %s AND user_token = %s""",(status,self.SHOP_ID,user_token,))
                conn.commit()
        except Exception as e:
            print("Failed to update status")
            print(e)
        
    

    def run(self):
        print(f"[{self.printer_name}] Thread ready and waiting for jobs...")
        while not self._stop_event.is_set():
            # 1. Peek at the next batch (don't remove it yet)
            batch = self.printer_queue.peek()
            
            if batch:
                print(f"[{self.printer_name}] Starting Batch for User: {batch.user_token}")
                
                active_batch_ids = []

                # 2. Process every job in the batch
                for job in batch.jobList:
                    print(f"   -> Spooling: {job.name}")
                    # Call our updated function that returns the ID
                    job_id = self._render_and_spool(job)
                    if job_id:
                        active_batch_ids.append(job_id)
                    else:
                        print(f"   -> Failed to spool {job.name}")
                # 3. Wait for Physical Completion
                if active_batch_ids:
                    print(f"[{self.printer_name}] All jobs spooled. Waiting for printer to finish...")
                    self._update_job_status(user_token=batch.user_token,status='printing')
                    self._wait_for_batch_completion(active_batch_ids)
                    self._update_job_status(user_token=batch.user_token,status='completed')
                else:
                    self._update_job_status(user_token=batch.user_token,status='failed')
                    print(f"[{self.printer_name}] Batch failed or empty.")

                # 4. Done! Remove batch from queue so next one can enter
                print(f"[{self.printer_name}] Batch Complete. Removing from queue.")
                self.printer_queue.pop_batch()
                # 5. Deleting local Folder
                self._delete_local_user_folder(batch.user_token)

                #6. -----------CleanUP API---------------------
                self.call_cleanupAPI(batch.user_token)
                
                #-----------------------------
            # Sleep briefly to prevent CPU hogging while waiting for new batches
            time.sleep(self.poll_interval)

    def stop(self):
        self._stop_event.set()

    # ---------------------------------------------------------
    # 1. HIGH-LEVEL: DETECT TYPE -> RENDER -> TRIGGER PRINT
    # ---------------------------------------------------------
    def _render_and_spool(self, job):
        """
        Orchestrator: 
        1. Checks file type.
        2. Converts DOCX -> PDF (if needed).
        3. Renders PDF/Images -> List of PIL Images (RAM).
        4. Calls _send_to_printer() with job-specific config.
        Returns: The Job ID (int) if successful, None otherwise.
        """
        try:
            images = []
            file_path = job.location
            ext = os.path.splitext(file_path)[1].lower()
            temp_pdf_path = None

            # --- A. HANDLE DOCX (Relies on MS Word Installed) ---
            if ext in [".docx", ".doc"]:
                print(f"[{self.printer_name}] Converting DOCX to PDF: {file_path}")
                temp_pdf_path = file_path.replace(ext, ".pdf")
                
                # CRITICAL: Initialize COM for this thread to talk to Word
                pythoncom.CoInitialize() 
                try:
                    convert(file_path, temp_pdf_path)
                    file_path = temp_pdf_path
                    ext = ".pdf"
                except Exception as e:
                    print(f"[{self.printer_name}] Word conversion failed: {e}")
                    return False
                finally:
                    # No explicit CoUninitialize needed usually if thread dies, 
                    # but good practice if logic was complex.
                    pass

            # --- B. RENDER PDF TO IMAGES (PyMuPDF) ---
            if ext == ".pdf":
                try:
                    doc = fitz.open(file_path)
                    # 300 DPI Rendering (Standard PDF is 72 DPI, so 300/72 ≈ 4.16)
                    zoom = 4.16 
                    mat = fitz.Matrix(zoom, zoom)

                    for page in doc:
                        pix = page.get_pixmap(matrix=mat)
                        # Convert PyMuPDF Pixmap to PIL Image
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        images.append(img)
                    doc.close()
                except Exception as e:
                    print(f"[{self.printer_name}] PDF Rendering failed: {e}")
                    return False

            # --- C. HANDLE RAW IMAGES ---
            elif ext in [".jpg", ".jpeg", ".png", ".bmp"]:
                images = [Image.open(file_path)]

            else:
                print(f"[{self.printer_name}] Unsupported format: {ext}")
                return False

            if not images:
                return False
            # --- B. CAPTURE SPOOLER STATE (The Snapshot) ---
            # We look at what jobs exist BEFORE we hit print
            ids_before = self._get_current_job_ids()

            # --- D. SEND TO PHYSICAL PRINTER ---
            success = self._send_to_printer(images, job.name, job.copies, job.color, job.duplex)
            
            # --- D. FIND THE NEW JOB ID ---
            job_id = None
            if success:
                # We look at what jobs exist AFTER we hit print
                # Give Windows 0.1s to register the new job in the spooler
                time.sleep(0.1) 
                ids_after = self._get_current_job_ids()
                
                # The new ID is whatever is in 'after' but wasn't in 'before'
                new_jobs = list(set(ids_after) - set(ids_before))
                
                if new_jobs:
                    job_id = new_jobs[0] # Take the new ID
                    print(f"[{self.printer_name}] Assigned Job ID: {job_id}")
                else:
                    print(f"[{self.printer_name}] Warning: Job ID not detected (Printed too fast?)")
            
            # Cleanup
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                try: os.remove(temp_pdf_path)
                except: pass
                #print(f"      [Debug] PDF saved at: {temp_pdf_path}")

            return job_id

        except Exception as e:
            print(f"[{self.printer_name}] Render Error: {e}")
            return None

        except Exception as e:
            print(f"[{self.printer_name}] Critical Render Error: {e}")
            return False

    # ---------------------------------------------------------
    # 2. LOW-LEVEL: DIRECT SPOOLING (GDI)
    # ---------------------------------------------------------
    def _send_to_printer(self, images, job_name, copies, color, duplex):
        """
        FIXED: Uses win32gui.CreateDC to apply settings during initialization,
        bypassing the missing 'ResetDC' method.
        """
        hprinter = win32print.OpenPrinter(self.printer_name)
        try:
            # 1. Fetch Default Driver Settings
            printer_info = win32print.GetPrinter(hprinter, 2)
            devmode = printer_info['pDevMode']

            # 2. Apply JOB-SPECIFIC Config
            devmode.Copies = copies
            devmode.Color = 2 if color else 1         # 2 = Color, 1 = Monochrome
            devmode.Duplex = 2 if duplex else 1       # 2 = Vertical Flip, 1 = Simplex

            # -------------------------------------------------------------
            # THE FIX: Create DC using win32gui with the devmode applied immediately
            # -------------------------------------------------------------
            # "WINSPOOL" is the standard driver for printers on Windows
            hDC_handle = win32gui.CreateDC("WINSPOOL", self.printer_name, devmode)
            
            # Wrap the raw handle into a Python win32ui object
            hDC = win32ui.CreateDCFromHandle(hDC_handle)
            
            # Note: We do NOT need hDC.ResetDC() anymore because 
            # the DC was born with the correct settings!

            # 3. Start Printing
            hDC.StartDoc(job_name)

            for i, img in enumerate(images):
                hDC.StartPage()

                # --- Scaling Logic (Fit to Paper) ---
                horz_res = hDC.GetDeviceCaps(win32con.HORZRES)
                vert_res = hDC.GetDeviceCaps(win32con.VERTRES)
                img_w, img_h = img.size

                # Calculate best fit scale
                ratio = min(horz_res / img_w, vert_res / img_h)
                new_w = int(img_w * ratio)
                new_h = int(img_h * ratio)

                # Center on page
                x_off = (horz_res - new_w) // 2
                y_off = (vert_res - new_h) // 2

                # Optional: Downscale high-res images to match print size 
                if ratio < 1.0:
                    img = img.resize((new_w, new_h), Image.Resampling.BOX)

                # Write Bits to Printer
                dib = ImageWin.Dib(img)
                dib.draw(hDC.GetHandleOutput(), (x_off, y_off, x_off + new_w, y_off + new_h))

                hDC.EndPage()
                print(f"[{self.printer_name}] Spooled Page {i+1}")

            hDC.EndDoc()
            hDC.DeleteDC()
            return True

        except Exception as e:
            print(f"[{self.printer_name}] Spooling Error: {e}")
            return False
        finally:
            win32print.ClosePrinter(hprinter)

    # ---------------------------------------------------------
    # 3. UTILS: SPOOLER MONITORING
    # ---------------------------------------------------------
    def _get_current_job_ids(self):
        """Returns list of Job IDs currently active in the Windows Spooler."""
        try:
            hPrinter = win32print.OpenPrinter(self.printer_name)
            try:
                jobs = win32print.EnumJobs(hPrinter, 0, -1, 1)
                return [j['JobId'] for j in jobs]
            finally:
                win32print.ClosePrinter(hPrinter)
        except:
            return []

    def _wait_for_batch_completion(self, job_ids):
        """
        Blocks the thread until ALL job_ids in the list have disappeared 
        from the spooler (indicating they are physically printed or cancelled).
        """
        print(f"[{self.printer_name}] Waiting for {len(job_ids)} jobs to finish...")
        while True:
            current_ids = self._get_current_job_ids()
            
            # Find which of our specific batch jobs are still remaining
            remaining = [jid for jid in job_ids if jid in current_ids]
            
            if not remaining:
                print(f"[{self.printer_name}] Batch completed successfully.")
                return
            
            # Poll every second
            time.sleep(1)'''