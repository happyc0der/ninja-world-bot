"""Minimize or restore the Ninja World client window: win.py min|restore"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys

from window import client_window, user32

user32.ShowWindow(client_window(), {"min": 6, "restore": 9}[sys.argv[1]])
