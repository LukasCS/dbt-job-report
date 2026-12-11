-- Raw job postings as they were landed: every line of every JSON Lines file in data/raw
-- (or the folder in JOBREPORT_RAW). The file name is the day the file was loaded.
-- Nothing is cleaned here. A view, so each dbt run reads the files as they are now.
{{ config(materialized='view', schema='raw') }}

select *
from read_json(
    '{{ env_var("JOBREPORT_RAW", "data/raw") }}/*.jsonl',
    format = 'newline_delimited',
    filename = true,
    columns = {
        source: 'VARCHAR', source_id: 'VARCHAR', title: 'VARCHAR', company: 'VARCHAR',
        country: 'VARCHAR', city: 'VARCHAR', remote: 'VARCHAR', seniority: 'VARCHAR',
        salary: 'STRUCT(min DOUBLE, max DOUBLE, currency VARCHAR, period VARCHAR)',
        tags: 'VARCHAR[]', description_html: 'VARCHAR', published_at: 'VARCHAR', url: 'VARCHAR'
    }
)
