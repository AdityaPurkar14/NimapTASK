# Place for utility helpers or secondary processing if needed
import os

def create_directory_if_not_exists(dir_path: str):
    """
    Utility function to create directory.
    """
    if not os.path.exists(dir_path):
        os.makedirs(dir_path, exist_ok=True)
