-- One row per raw row, with every field parsed and cleaned. Nothing is dropped here;
-- rows that cannot be used are set aside in rejected_postings.
with src as (
    select
        cast(regexp_extract(filename, '(\d{4}-\d{2}-\d{2})\.jsonl$', 1) as date)              as run_date,
        coalesce(source, 'unknown')                                                         as source,
        source || ':' || source_id                                                          as posting_id,
        nullif(trim(regexp_replace(regexp_replace(title,
            '[^\p{L}\p{N}\s()./#+&,-]', '', 'g'), '\s+', ' ', 'g')), '')                   as title,
        nullif(trim(company), '')                                                           as company,
        lower(trim(country))                                                                as country_raw,
        nullif(trim(city), '')                                                              as city,
        lower(trim(remote))                                                                 as remote_raw,
        lower(trim(seniority))                                                              as seniority_raw,
        salary.min                                                                          as salary_a,
        salary.max                                                                          as salary_b,
        upper(salary.currency)                                                              as salary_currency,
        coalesce(lower(salary.period), 'month')                                             as salary_period,
        coalesce(tags, [])                                                                  as tags,
        trim(regexp_replace(regexp_replace(coalesce(description_html, ''),
            '<[^>]+>', ' ', 'g'), '\s+', ' ', 'g'))                                          as description,
        try_cast(published_at as timestamptz)                                               as published_at,
        try_cast(substr(published_at, 1, 10) as date)                                       as published_date,
        url
    from {{ ref('raw_postings') }}
),

with_seniority_word as (
    select *,
        coalesce(seniority_raw, regexp_extract(lower(title),
            '\b(semi senior|semi-senior|tech lead|junior|jr|trainee|ssr|pleno|mid|senior|sr|sênior|lead|staff|principal)\b', 1))
            as seniority_word
    from src
),

with_fx as (
    select s.*,
        fx.units_per_usd,
        case when s.salary_period = 'year' then 12 else 1 end                              as months
    from with_seniority_word s
    left join {{ ref('fx_rates') }} fx on fx.currency = s.salary_currency
)

select
    s.posting_id,
    s.source,
    s.run_date,
    s.title,
    s.company,
    ca.country_code,
    s.country_raw,
    s.city,
    coalesce(ra.remote, 'unknown')                                                          as remote,
    coalesce(sa.seniority, 'unknown')                                                       as seniority,
    (select arg_min(rp.role_family, rp.priority)
       from {{ ref('role_patterns') }} rp where regexp_matches(s.title, rp.pattern))       as role_family,
    least(s.salary_a, s.salary_b) / s.units_per_usd / s.months                             as salary_min_usd,
    greatest(s.salary_a, s.salary_b) / s.units_per_usd / s.months                          as salary_max_usd,
    s.salary_a > s.salary_b                                                                 as salary_was_swapped,
    s.salary_a is not null and s.units_per_usd is null                                      as salary_unknown_currency,
    s.salary_currency,
    s.salary_period,
    s.tags,
    s.description,
    s.published_at,
    s.published_date,
    s.url
from with_fx s
left join {{ ref('country_aliases') }}   ca on ca.alias = s.country_raw
left join {{ ref('remote_aliases') }}    ra on ra.alias = s.remote_raw
left join {{ ref('seniority_aliases') }} sa on sa.alias = s.seniority_word
