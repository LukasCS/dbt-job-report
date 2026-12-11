select
    p.week_start, p.country_code, c.country_name,
    count(*)                                                        as postings,
    count(*) filter (where p.remote = 'remote')                     as remote_postings,
    median(p.salary_mid_usd)                                        as median_salary_usd
from {{ ref('postings') }} p
join {{ ref('countries') }} c using (country_code)
group by all
