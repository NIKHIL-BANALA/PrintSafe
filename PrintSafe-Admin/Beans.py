from printer_queue import PrinterQueue
from new_printer_thread import PrinterThread


class Batch:
    #collection of all files of a single User

    def __init__(self,user_token,color = False,duplex = False):
        self.user_token = user_token
        self.jobList = []
        self.color = color
        self.duplex = duplex
        self.status = 0
    def __str__(self):
        return f"{self.id},{self.status}"
    def __repr__(self):
        return(f"{self.user_token}, color = {self.color}, duplex = {self.duplex}, jobs = {len(self.jobList)}")

class Job:
    #Sinlge File
    def __init__(self,name,location,copies = 1,color = False,duplex = False):
        self.name = name
        self.location = location
        self.copies = copies
        self.color = color
        self.duplex = duplex
        self.status = 0 #not taken any action
    def __str__(self):
        return (f"Print Job: '{self.name}'\n"
                f"  Location: {self.location}\n"
                f"  Details: {self.copies} copies, {self.color}, {self.duplex}\n"
                f"  Status: {self.status}")




class PrinterObject:
    """
    Represents a single printer device and its runtime components.
    """
    def __init__(self, name, color=False, duplex=False):
        self.name = name
        self.color = color
        self.duplex = duplex
        # Each printer has its own job queue
        self.queue = PrinterQueue(self.name)
        # Status flags 
        self.printer_thread = None
        self.is_active = False
        
    def set_active(self):
        self.printer_thread = PrinterThread(self.name,self.queue)
        self.printer_thread.start()
        self.is_active = True
    def set_inactive(self):
        self.printer_thread.stop()
        self.printer_thread = None
        self.is_active = False


    def __repr__(self):
        return (f"<Printer name={self.name!r}, "
                f"color={self.color}, "
                f"duplex={self.duplex}, "
                f"active={self.is_active}>")
