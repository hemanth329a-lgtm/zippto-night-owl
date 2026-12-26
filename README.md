# Zippto Night Owl

Is night delivery (00:00-04:00 IST) worth it? Answer: not as it runs today. See `outputs/report.pdf` (CFO memo on page 1).

## Run
    pip install -r requirements.txt matplotlib reportlab
    python clean.py path/to/unzipped/data
    python run_queries.py
    python analysis.py
    python report.py

## Dashboard
    pip install -r dashboard/requirements.txt
    streamlit run dashboard/app.py

To publish: share.streamlit.io > Create app > pick this repo > main file `dashboard/app.py`.

## Layout
- `clean.py` cleaning, to SQLite
- `sql/questions.sql` the 12 queries; `outputs/answers.md` the answer table
- `analysis.py` margin, experiment, bonus
- `dashboard/` Streamlit app and cleaned order extract

Raw data files are not included.
