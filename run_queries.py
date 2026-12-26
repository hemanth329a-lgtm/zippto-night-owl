"""Run sql/questions.sql and write the answer table."""
import re, sqlite3, pandas as pd
con = sqlite3.connect("zippto.db")
blocks = re.split(r"\n\s*\n", open("sql/questions.sql").read().strip())
md = ["# Answer table\n"]
for b in blocks:
    title = b.splitlines()[0].lstrip("- ")
    res = pd.read_sql(b, con)
    print(title); print(res.to_string(index=False))
    md.append(f"## {title}\n\n**Answer**\n\n```\n{res.to_string(index=False)}\n```\n\n**Query**\n\n```sql\n{b}\n```\n")
open("outputs/answers.md", "w").write("\n".join(md))
