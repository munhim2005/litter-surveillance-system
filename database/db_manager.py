"""
db_manager.py
Centralized, thread-safe manager for the fines database.
"""
import pandas as pd
import threading
import os
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class FinesDatabaseManager:
    def __init__(self, directory="FineDatabase", filename="fines.xlsx"):
        self.directory = directory
        self.excel_path = os.path.join(directory, filename)
        self.lock = threading.RLock()
        
        # In-memory tracking for cooldowns (so we don't spam fines)
        self.last_updated = {}
        self.cooldown_minutes = 2
        
        self._ensure_db_exists()

    def _ensure_db_exists(self):
        with self.lock:
            os.makedirs(self.directory, exist_ok=True)
            if not os.path.exists(self.excel_path):
                df = pd.DataFrame(columns=["Reg_No", "Date", "Offense", "Fine", "Clip"])
                df.to_excel(self.excel_path, index=False)
                logger.info("Created new fines database.")

    def read_fines(self):
        """Returns a copy of the database as a pandas DataFrame."""
        with self.lock:
            try:
                return pd.read_excel(self.excel_path)
            except FileNotFoundError:
                return pd.DataFrame(columns=["Reg_No", "Date", "Offense", "Fine", "Clip"])

    def delete_fine(self, index):
        """Deletes a fine by its row index."""
        with self.lock:
            df = self.read_fines()
            if 0 <= index < len(df):
                df = df.drop(index=index).reset_index(drop=True)
                df.to_excel(self.excel_path, index=False)
                return True
            return False

    def add_fine(self, name, offense, current_time, clip_filename, fine_amount=200):
        """Adds a fine to the database if the person isn't on cooldown."""
        cooldown_key = f"{name}_{offense}"
        
        # Cooldown check
        if cooldown_key in self.last_updated:
            if current_time - self.last_updated[cooldown_key] <= timedelta(minutes=self.cooldown_minutes):
                return False # On cooldown, do not issue fine

        # Add new record safely
        new_record = pd.DataFrame([{
            "Reg_No":  name,
            "Date":    current_time,
            "Offense": offense,
            "Fine":    fine_amount,
            "Clip":    clip_filename,
        }])

        with self.lock:
            df = self.read_fines()
            df = pd.concat([df, new_record], ignore_index=True)
            df.to_excel(self.excel_path, index=False)
            self.last_updated[cooldown_key] = current_time
            
        return True

db = FinesDatabaseManager()