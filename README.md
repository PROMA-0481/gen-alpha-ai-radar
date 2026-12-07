# Gen Alpha AI Radar

A small system that collects papers and news about how GenAI affects
children born after 2018, and shows which themes are growing.

## What it does
1. Collects data from OpenAlex, Crossref and Google News (RSS).
2. Merges the data and removes duplicates.
3. Sorts each item into 8 themes using keywords.
4. Compares the share of each theme in the last 6 months with the 6 months before.
   The last 2 months are left out because new papers are indexed late.
5. Gives each theme a status: strengthening trend, weak signal,
   candidate or no signal.
6. Checks the result against news headlines.
7. Shows everything in a Streamlit dashboard.

## Files
- Gen_Alpha_AI_Radar_notebook_v2.ipynb : full analysis, step by step
- update_data.py : collects new data and updates the files
- run_update.bat : runs update_data.py (used by Windows Task Scheduler)
- app.py : the dashboard
- requirements.txt : Python packages needed
- data_collection/ : data files and run_history.csv

## How to run
Open a terminal in this folder, then:

    pip install -r requirements.txt
    python update_data.py        (get the latest data)
    streamlit run app.py         (open the dashboard)

The notebook must also be opened from this folder, because it uses
relative paths such as data_collection/...

## Automatic update
Windows Task Scheduler runs run_update.bat every day at 09:00
(task name: GenAlphaRadar). Each run is saved in data_collection/run_history.csv.
run_update.bat uses C:\Python312\python.exe. If your Python is in another
place, change that path in the file.

## Limits
- A manual check of 50 papers found 46% relevant, so the themes are rough.
- News numbers are small and uneven.
- Results change a little from one run to the next.
- This system shows weak signals, not proof.
