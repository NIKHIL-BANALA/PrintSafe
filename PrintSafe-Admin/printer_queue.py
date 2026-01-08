import threading, pickle, os

class PrinterQueue:
    def __init__(self, printer_name, base_dir="printerqueue_store"):
        self.printer_name = printer_name
        self._lock = threading.RLock()
        self._queue = []

        os.makedirs(base_dir, exist_ok=True)
        self.path = os.path.join(base_dir, f"{printer_name}.pkl")

        if os.path.exists(self.path):
            self._load()

    # -------- persistence --------
    def _save(self):
        with open(self.path, "wb") as f:
            pickle.dump(self._queue, f)

    def _load(self):
        with open(self.path, "rb") as f:
            self._queue = pickle.load(f)

    # -------- mutations --------
    def push_batch(self, batch):
        with self._lock:
            self._queue.append(batch)
            self._save()

    def pop_batch(self):
        with self._lock:
            if not self._queue:
                return None
            b = self._queue.pop(0)
            self._save()
            return b

    # -------- reads --------
    def peek(self):
        with self._lock:
            return self._queue[0] if self._queue else None

    def __len__(self):
        with self._lock:
            return len(self._queue)

    def list_batches(self):
        with self._lock:
            return list(self._queue)

    def __repr__(self):
        with self._lock:
            return f"PrinterQueue({self.printer_name}, size={len(self._queue)})"
