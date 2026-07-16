class Logger:
    def __init__(self):
        self.gui_callback = None
    
    def set_gui_callback(self, callback):
        self.gui_callback = callback
    
    def log(self, message, level="INFO"):
        if self.gui_callback:
            self.gui_callback(message, level)
        else:
            print(f"[{level}] {message}")
