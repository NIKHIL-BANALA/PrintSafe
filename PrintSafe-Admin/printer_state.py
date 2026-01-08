import threading

from utils import get_connected_printers
from Beans import PrinterObject

class PrinterState:
    def __init__(self):
        self._lock = threading.RLock()
        self.printers_list = []
        self.initialize()
    #Initialize objects for all the printers connected

    def initialize(self):
        with self._lock:
            connected = get_connected_printers()
            prev = [i.name for i in self.printers_list]
            for printer in connected:
                if not printer['name'] in prev:
                    printer_obj = PrinterObject(name = printer['name'],color = printer['color'],duplex = printer['duplex'])
                    self.printers_list.append(printer_obj)
    def get_active_printers(self):
        with self._lock:
            result = []
            for printer in self.printers_list:
                if printer.is_active:
                    result.append(printer)
            return result
    
    def __iter__(self):
        with self._lock:
            return iter(self.printers_list.copy())




    # ---------- Write operations (atomic) ----------





    def clear(self):
        with self._lock:
            self._active_printers.clear()
            self._save()


    def __repr__(self):
        res = ""
        with self._lock:
            for i in self.printers_list:
                res+=repr(i)
                res+="\n"
        return res
