import threading
import pickle
import os

class JobQueue:
    def __init__(self, iterable=None, path="jobqueue.pkl"):
        self._lock = threading.RLock()
        self.path = path
        self._list = []

        if os.path.exists(self.path):
            self._load()
        elif iterable:
            self._list = list(iterable)
            self._save()

    # ---------- Persistence ----------
    def _save(self):
        with open(self.path, "wb") as f:
            pickle.dump(self._list, f)

    def _load(self):
        with open(self.path, "rb") as f:
            self._list = pickle.load(f)

    # ---------- Mutations (ALL atomic) ----------

    def peek(self):
        with self._lock:
            return self._list[0] if self._list else None

    def append(self, item):
        with self._lock:
            self._list.append(item)
            self._save()

    def extend(self, items):
        with self._lock:
            self._list.extend(items)
            self._save()

    def insert(self, index, item):
        with self._lock:
            self._list.insert(index, item)
            self._save()

    def remove(self, item):
        with self._lock:
            self._list.remove(item)
            self._save()

    def pop(self, index=0):
        with self._lock:
            val = self._list.pop(index)
            self._save()
            return val

    def clear(self):
        with self._lock:
            self._list.clear()
            self._save()

    # ---------- Read operations ----------
    def __getitem__(self, index):
        with self._lock:
            return self._list[index]

    def __len__(self):
        with self._lock:
            return len(self._list)

    def __contains__(self, item):
        with self._lock:
            return item in self._list

    def to_list(self):
        with self._lock:
            return list(self._list)

    def __iter__(self):
        with self._lock:
            return iter(self._list.copy())

    def __repr__(self):
        with self._lock:
            batches = [repr(batch) for batch in self._list]
            return f"JobQueue(batches = {batches})"
