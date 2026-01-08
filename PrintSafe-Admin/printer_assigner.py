import threading
import time


class Printer_Assigner(threading.Thread):
    def __init__(self, jobqueue, printer_state, interval=5):
        super().__init__(daemon=True)
        self.jobqueue = jobqueue          # JobQueue (thread-safe)
        self.printer_state = printer_state          # list[PrinterObject]
        self.interval = interval
        self._stop_event = threading.Event()

    def run(self):
        print("[ASSIGNER THREAD STARTED]")
        while not self._stop_event.is_set():
            print(self.jobqueue)
            print(self.printer_state)
            self.assign_once()
            self._stop_event.wait(self.interval)  # interruptible sleep


    def assign_once(self):
       # snapshot for FIFO scan

        for batch in self.jobqueue:
            printer = None

            # find a FREE suitable printer
            for p in self.printer_state:
                if not p.is_active:
                    continue
                if batch.color and not p.color:
                    continue
                if batch.duplex and not p.duplex:
                    continue
                if len(p.queue) > 0:
                    continue  # busy → skip

                printer = p
                break

            # no free printer → skip this batch, move to next
            if not printer:
                continue

            # allocate batch
            self.jobqueue.remove(batch)
            printer.queue.push_batch(batch)

            print(f"[ASSIGN] Batch {batch.user_token} → {printer.name}")
    def stop(self):
        self._stop_event.set()




