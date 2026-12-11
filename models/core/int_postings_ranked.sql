-- Usable rows, with what is needed to tell a new job from a repost:
--   id_seen        1 the first day an id was loaded, 2 the next day it appears, and so on
--   previous_date  for an id's first appearance, the publication date of the latest earlier
--                  posting with the same company, title and country (null if none)
with valid as (
    select s.*
    from {{ ref('stg_postings') }} s
    where s.posting_id is not null and s.title is not null and s.company is not null
      and s.country_code is not null and s.published_date is not null
),

ordered as (
    select *,
        row_number() over (partition by posting_id order by run_date)                as id_seen,
        lower(company) || '|' || lower(title) || '|' || country_code                as job_key
    from valid
),

first_seen as (
    select *,
        lag(published_date) over (partition by job_key order by published_at, posting_id) as previous_date
    from ordered
    where id_seen = 1
)

select * from first_seen
union all
select *, null as previous_date from ordered where id_seen > 1
