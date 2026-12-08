@echo off
REM Copy jumpinto-scraped reading tests into the uploader folder and upload them
REM to the local ScoreMate server (must be running at http://127.0.0.1:5000).
REM
REM Usage:  scripts\upload_jumpinto_books.bat            (books 16-21)
REM         scripts\upload_jumpinto_books.bat 15 14      (only the given books)

setlocal
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8

set BOOKS=%*
if "%BOOKS%"=="" set BOOKS=16 17 18 19 20 21

for %%b in (%BOOKS%) do (
    copy /Y scripts\jumpinto_scraper\output\scraped\cambridge-ielts-%%b-academic-reading-test-*.json scripts\engnovate_scraper\output\scraped\ >nul
)

for %%b in (%BOOKS%) do (
    for %%t in (1 2 3 4) do (
        .venv\Scripts\python scripts\engnovate_scraper\2_upload.py --slug cambridge-ielts-%%b-academic-reading-test-%%t
    )
)

echo.
echo Done uploading books: %BOOKS%
pause
