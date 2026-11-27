@echo off
:: Asks for admin once, then runs setup_lhm.ps1
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -NoExit -File \"%~dp0setup_lhm.ps1\"'"
