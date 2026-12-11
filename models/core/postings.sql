-- One row per distinct job, with salary in US dollars per month. A salary outside the
-- plausible range is left out (salary_dropped = true) but the posting is kept.
with kept as (
    select *,
        salary_min_usd is not null
          and (salary_min_usd < {{ var('salary_floor_usd') }} or salary_max_usd > {{ var('salary_ceiling_usd') }}) as implausible
    from {{ ref('int_postings_ranked') }}
    where id_seen = 1
      and (previous_date is null or published_date - previous_date > {{ var('repost_window_days') }})
)

select
    posting_id, source, run_date, published_at, published_date,
    cast(date_trunc('week', published_date) as date)                          as week_start,
    title, company, country_code, city, remote, seniority,
    coalesce(role_family, 'other')                                            as role_family,
    case when implausible then null else round(salary_min_usd, 0) end         as salary_min_usd,
    case when implausible then null else round(salary_max_usd, 0) end         as salary_max_usd,
    case when implausible then null else round((salary_min_usd + salary_max_usd) / 2, 0) end as salary_mid_usd,
    salary_currency, salary_period,
    coalesce(salary_was_swapped, false)                                       as salary_was_swapped,
    coalesce(implausible or salary_unknown_currency, false)                   as salary_dropped,
    tags, description, url
from kept
