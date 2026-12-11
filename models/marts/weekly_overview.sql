select
    week_start,
    count(*)                                                        as postings,
    count(distinct company)                                         as companies,
    count(salary_mid_usd)                                           as with_salary,
    round(avg(case when remote = 'remote' then 1 else 0 end), 4)    as remote_share,
    median(salary_mid_usd)                                          as median_salary_usd
from {{ ref('postings') }}
group by week_start
