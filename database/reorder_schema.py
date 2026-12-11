
import re
from pathlib import Path

source = Path("database/assignment_schema.sql")
destination = Path("database/reordered_schema.sql")

sql = source.read_text(encoding="utf-8")

# Extract complete CREATE TABLE statements
pattern = r"(?ms)^CREATE TABLE\s+.*?^\) ENGINE=.*?;"
matches = re.findall(pattern, sql)

tables = {}

for statement in matches:
    match = re.search(r"CREATE TABLE `([^`]+)`", statement)
    if match:
        tables[match.group(1)] = statement

# Required dependency order
order = [
    "courses",
    "users",
    "classes",
    "subjects",
    "students",
    "teachers",
    "enrollments",
    "teacher_subjects",
    "assignments",
    "submissions",
    "evaluations",
    "notifications",
    "submission_history"
]

missing = [name for name in order if name not in tables]

if missing:
    raise ValueError(f"Missing tables: {missing}")

if len(tables) != 13:
    raise ValueError(f"Expected 13 tables, found {len(tables)}")

output = "\n\n".join(tables[name] for name in order)

destination.write_text(output + "\n", encoding="utf-8")

print("Schema reordered successfully!")
print("Total tables:", len(tables))
print("Output:", destination)
