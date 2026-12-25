@echo off
set "PATH=%~dp0..\.node;C:\Users\user\.local_node\node-v20.18.0-win-x64;%PATH%"
cd /d "%~dp0..\frontend"
npm run dev
