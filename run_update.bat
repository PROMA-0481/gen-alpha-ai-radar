@echo off
cd /d "%~dp0"
"C:\Python312\python.exe" update_data.py >> update_log.txt 2>&1
