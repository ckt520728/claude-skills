@echo off
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js is not installed. Please install the LTS version from https://nodejs.org/
  pause
  exit /b 1
)
if not exist node_modules (
  call npm ci
  if errorlevel 1 goto failed
)
if not exist .next\BUILD_ID (
  call npm run build
  if errorlevel 1 goto failed
)
echo.
echo Open http://localhost:3000 in Chrome. Close this window to stop.
echo.
call npm start
pause
exit /b 0
:failed
echo.
echo Something went wrong. Please send a screenshot of this window.
pause
exit /b 1
