@echo off
setlocal

REM Usage:
REM   run_local_all.bat
REM   run_local_all.bat --port 19090
REM   run_local_all.bat --no-visualizer

py run_local_all.py %*
