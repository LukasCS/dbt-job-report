select
    week_start, role_family, seniority,
    count(salary_mid_usd)                                           as with_salary,
    quantile_cont(salary_mid_usd, 0.25)                             as p25_usd,
    median(salary_mid_usd)                                          as median_usd,
    quantile_cont(salary_mid_usd, 0.75)                             as p75_usd
from {{ ref('postings') }}
where salary_mid_usd is not null
group by all
