import os
import time
import threading
import requests
from Beans import Job, Batch
from db.dbconn import get_conn
import psycopg2.extras
from JobQueue import JobQueue
FETCH_INTERVAL = 10  # seconds

class JobFetcherThread(threading.Thread):
    def __init__(self, shop_id, job_queue, local_storage_path="local_storage"):
        super().__init__(daemon=True)
        self.job_queue = job_queue
        self.shop_id = shop_id
        self.local_storage_path = local_storage_path
        self._stop_event = threading.Event()

    def run(self):
        print("JobFetcherThread started.")
        while not self._stop_event.is_set():
            print(self.job_queue)
            try:
                self.fetch_and_queue_jobs()
            except Exception as e:
                print(f"[Fetcher] Unexpected error in fetch loop: {e}")
            self._stop_event.wait(FETCH_INTERVAL)  # interruptible sleep

    def download_file(self, filename, file_url, user_token, base_dir="local_storage"):
        try:
            user_folder = os.path.join(base_dir, user_token)
            os.makedirs(user_folder, exist_ok=True)
            local_path = os.path.join(user_folder, filename)

            # Skip download if file already exists
            if os.path.exists(local_path):
                return local_path

            response = requests.get(file_url, timeout=10)
            response.raise_for_status()

            with open(local_path, "wb") as f:
                f.write(response.content)

            return local_path

        except Exception as e:
            print(f"[Fetcher] File download failed for {file_url}: {e}")
            return None  # signify failure

    def fetch_and_queue_jobs(self):
        try:
            with get_conn() as conn:
                cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
                cur.execute("""
                    SELECT j.*
                    FROM jobs j
                    JOIN job_status s
                    ON j.shop_id = s.shop_id AND j.user_token = s.user_token
                    WHERE j.shop_id = %s AND s.status = 'queued'
                """, (self.shop_id,))
                rows = cur.fetchall()

        except Exception as e:
            print(f"[Fetcher] Database fetch failed: {e}")
            return  # skip this cycle safely

        if not rows:
            return  # nothing new

        batches = {}
        batch_config = {}
        for row in rows:
            try:
                user_token = row["user_token"]
                if user_token not in batches:
                    batches[user_token] = []
                    batch_config[user_token] = [False,False]

                file_url = row['file_url']
                filename = os.path.basename(file_url)

                # Download file
                path = self.download_file(filename, row["file_url"], user_token)
                if not path:
                    print(f"[Fetcher] Skipping job {filename} due to failed download.")
                    continue  # skip this job

                job = Job(
                    name=row["public_id"],
                    location=path,
                    color=row["color"],
                    duplex=row["duplex"],
                    copies=row["copies"],
                )
                if job.color:
                    batch_config[user_token][0] = True
                if job.duplex:
                    batch_config[user_token][1] = True
                batches[user_token].append(job)

            except Exception as e:
                print(f"[Fetcher] Error while preparing job {row.get('public_id', 'unknown')}: {e}")
                continue  # move to next row

        # Queue each batch safely
        for key, job_list in batches.items():
            if not job_list:
                continue  # skip empty batches

            try:
                batch_obj = Batch(key)
                batch_obj.jobList = job_list
                batch_obj.color = batch_config[key][0]
                batch_obj.duplex = batch_config[key][1]
                self.job_queue.append(batch_obj)
                batch_obj.status = 1
                self.mark_job_as_processing(key)
                print(f"[Fetcher] Queued batch for user {key} ({len(job_list)} jobs).")

            except Exception as e:
                print(f"[Fetcher] Failed to queue batch for {key}: {e}")
                continue  # keep rest unaffected

    def mark_job_as_processing(self, user_token):
        try:
            with get_conn() as conn:
                cur = conn.cursor()
                cur.execute(
                    "UPDATE job_status SET status = 'processing' WHERE user_token = %s AND shop_id = %s",
                    (user_token, self.shop_id),
                )
                conn.commit()
        except Exception as e:
            print(f"[Fetcher] Failed to update status for {user_token}: {e}")
    def stop(self):
        self._stop_event.set()


if __name__ == "__main__":
    import time
    job_queue = JobQueue()
    fetcher = JobFetcherThread(shop_id="NK123", job_queue=job_queue)
    fetcher.start()
    while True:
        print(f"Queue size: {len(job_queue)}")
        for b in job_queue:
            print(f"{b.user_token} -> {len(b.jobList)} jobs")
        time.sleep(5)
