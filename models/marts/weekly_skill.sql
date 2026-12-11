select
    p.week_start, s.skill, s.category,
    count(*)                                                        as postings,
    round(count(*) / any_value(o.postings), 4)                      as share
from {{ ref('posting_skills') }} s
join {{ ref('postings') }} p using (posting_id)
join {{ ref('weekly_overview') }} o using (week_start)
group by p.week_start, s.skill, s.category
